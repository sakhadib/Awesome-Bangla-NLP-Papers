#!/usr/bin/env python3
"""Look every paper up in OpenAlex: full author list, citation count, references and open PDF.

Many entries reach us without authors (DBLP imports on OpenReview carry none), and no source says who
cites whom. OpenAlex (CC0) has both. A paper is matched by its known id, then by DOI, then by title;
a title match must agree on the words and be within two years.

Writes bibtex/openalex.json, keyed by BibTeX key:
    {"id": "W...", "a": [authors], "n": citations, "refs": [keys in this list], "pdf": open PDF or ""}

    python3 scripts/enrich.py               # refresh everything
    python3 scripts/enrich.py --no-search   # skip the one-by-one title search

Set OPENALEX_KEY for higher limits; it works without one. If OpenAlex cannot be reached, the old file stays.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_site import BIB_DIR, entries, get_field, latex  # noqa: E402

OUT = BIB_DIR / "openalex.json"
API = "https://api.openalex.org/works"
SELECT = "id,doi,display_name,publication_year,authorships,cited_by_count,referenced_works,locations"
session = requests.Session()


def call(**params):
    if os.environ.get("OPENALEX_KEY"):
        params["api_key"] = os.environ["OPENALEX_KEY"]
    for attempt in range(4):
        r = session.get(API, params=params, timeout=60)
        if r.status_code == 429 and "budget" in r.text.lower():
            break
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(min(60, 3 * 2 ** attempt))
            continue
        r.raise_for_status()
        time.sleep(0.12)
        return r.json()["results"]
    raise RuntimeError(f"OpenAlex keeps answering {r.status_code}: {r.text[:200]}")


def words(s: str) -> list[str]:
    s = unicodedata.normalize("NFKD", latex(s)).encode("ascii", "ignore").decode().lower()
    return re.findall(r"[a-z0-9]+", s)


def same(title: str, year: int, work: dict) -> bool:
    a, b = set(words(title)), set(words(work.get("display_name") or ""))
    if not a or not b or len(a & b) / len(a | b) < 0.85:
        return False
    return not year or abs((work.get("publication_year") or 0) - year) <= 2


def wid(url: str) -> str:
    return url.rsplit("/", 1)[-1]


def record(w: dict) -> dict:
    names = []
    for x in w.get("authorships") or []:
        n = " ".join((x.get("raw_author_name") or x["author"].get("display_name") or "").split())
        if n.count(",") == 1:
            last, first = [t.strip() for t in n.split(",")]
            n = f"{first} {last}".strip()
        if n.isupper():
            n = n.title()
        if n and n not in names:
            names.append(n)
    pdf = next((l["pdf_url"] for l in w.get("locations") or [] if l.get("is_oa") and l.get("pdf_url")), "")
    return {"id": wid(w["id"]), "a": names, "n": w.get("cited_by_count") or 0,
            "_refs": [wid(r) for r in w.get("referenced_works") or []], "pdf": pdf}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--no-search", action="store_true")
    a = ap.parse_args()
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"papers": {}, "tried": {}}
    known, tried = old["papers"], old.get("tried", {})
    month = dt.date.today().strftime("%Y-%m")
    P = {}
    for key, bib in entries(BIB_DIR / "papers.bib"):
        m = re.search(r"(10\.\d{4,9}/\S+)", get_field(bib, "doi") or get_field(bib, "url"))
        P[key] = dict(title=get_field(bib, "title"), year=int(get_field(bib, "year") or 0),
                      doi=m.group(1).rstrip("/").lower() if m else "")
    new = {}

    back = {}
    for k in P:
        if k in known:
            back.setdefault(known[k]["id"], []).append(k)
    ids = sorted(back)
    for i in range(0, len(ids), 50):
        for w in call(filter="ids.openalex:" + "|".join(ids[i:i + 50]), select=SELECT, **{"per-page": 50}):
            for k in back.get(wid(w["id"]), []):
                new[k] = record(w)
    print(f"by known id: {len(new)}")

    left = {P[k]["doi"]: k for k in P if k not in new and P[k]["doi"] and not re.search(r"[|,\s]", P[k]["doi"])}
    dois = sorted(left)
    for i in range(0, len(dois), 40):
        for w in call(filter="doi:" + "|".join(dois[i:i + 40]), select=SELECT, **{"per-page": 50}):
            k = left.get((w.get("doi") or "").lower().split("doi.org/")[-1])
            if k and same(P[k]["title"], 0, w):
                new[k] = record(w)
    print(f"after DOI: {len(new)}")

    if not a.no_search:
        # A title that found nothing is tried again after six months, not every month.
        def recent(t):
            (y, m), (Y, M) = map(int, t.split("-")), map(int, month.split("-"))
            return (Y - y) * 12 + M - m < 6
        for k in [k for k in P if k not in new and not (k in tried and recent(tried[k]))]:
            q = " ".join(words(P[k]["title"])[:22])
            try:
                found = call(filter=f"title.search:{q}", select=SELECT, **{"per-page": 10}) if q else []
            except RuntimeError as e:     # searches cost more than lookups; the free daily budget can run out
                print(f"stopped searching titles, the rest wait for next month: {str(e)[:120]}")
                break
            hit = next((w for w in found if same(P[k]["title"], P[k]["year"], w)), None)
            if hit:
                new[k] = record(hit)
            else:
                tried[k] = month
        print(f"after title search: {len(new)} of {len(P)}")

    for k in known:                       # keep what we had if OpenAlex drops a work
        if k in P and k not in new:
            new[k] = {**known[k], "_refs": None}
    if len(new) < 0.9 * len(known):
        raise RuntimeError("far fewer papers than before")
    rev = {}
    for k, r in new.items():
        rev.setdefault(r["id"], k)
    for k, r in new.items():
        refs = r.pop("_refs")
        if refs is not None:
            r["refs"] = sorted({rev[w] for w in refs if w in rev and rev[w] != k})
    tried = {k: v for k, v in sorted(tried.items()) if k in P and k not in new}
    # One paper per line, so a monthly commit only touches what changed.
    lines = ",\n".join(f"{json.dumps(k)}:{json.dumps(v, ensure_ascii=False, separators=(',', ':'))}"
                       for k, v in sorted(new.items()))
    OUT.write_text(f'{{"updated":"{dt.date.today().isoformat()}","tried":{json.dumps(tried)},'
                   f'"papers":{{\n{lines}\n}}}}\n', encoding="utf-8")
    print(f"{sum(bool(r['a']) for r in new.values())} with authors, "
          f"{sum(len(r.get('refs', [])) for r in new.values())} citations inside the list")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (requests.RequestException, RuntimeError) as e:
        print(f"::warning::OpenAlex was not reachable, keeping the old data: {e}")
        sys.exit(0)
