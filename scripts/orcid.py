#!/usr/bin/env python3
"""Read what researchers have made public about themselves on ORCID.

A record is used only when two things agree: the name on it is the name on our page, and at least half of
that person's papers here belong to it (the paper carries the ORCID, or the record lists the paper). A common
name is therefore never given somebody else's biography.

The result, site/orcid.json, is published with the website and never committed: when somebody hides or
removes something on ORCID, no old copy should stay behind in the history of the repository. Email
addresses are never read.

    python3 scripts/build_site.py      # first, for site/papers.json
    python3 scripts/orcid.py           # ask ORCID again (monthly)
    python3 scripts/orcid.py --reuse   # take the file that is on the website now
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from author_identity import author_ids, explicit_orcid, orcid  # noqa: E402
from build_site import BIB_DIR, SITE, SITE_URL  # noqa: E402
from people import key  # noqa: E402

OUT = SITE / "orcid.json"
CLAIMS = SITE.parent / "results" / "orcids.json"     # {"author page name": "ORCID"}, added by hand on request
API = "https://pub.orcid.org/v3.0/"
HEADERS = {"Accept": "application/json", "User-Agent": f"AwesomeBanglaNLP ({SITE_URL})"}
GROUPS = {"jobs": ("employments", "employment"), "study": ("educations", "education"), "quals": ("qualifications", "qualification"),
          "awards": ("distinctions", "distinction"), "invited": ("invited-positions", "invited-position"),
          "member": ("memberships", "membership"), "service": ("services", "service")}


def dig(o, *path):
    for p in path:
        o = o.get(p) if isinstance(o, dict) else None
    return o


def text(s, most: int = 300) -> str:
    s = " ".join(re.sub(r"<[^>]+>", " ", str(s or "")).split())
    return s if len(s) <= most else s[:most - 1].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"


def link(s) -> str:
    s = str(s or "").strip()
    if re.match(r"www\.", s, re.I):
        s = "https://" + s
    return s if re.fullmatch(r"https?://[^\s<>\"']+\.[^\s<>\"']+", s, re.I) and len(s) < 400 else ""


def year(d) -> int:
    y = str(dig(d, "year", "value") or "")
    return int(y) if re.fullmatch(r"(19|20)\d\d", y) else 0


def norm(title) -> str:
    return re.sub(r"[\W_]+", "", str(title or "").casefold())


def positions(record: dict, group: str, kind: str) -> list[dict]:
    rows = []
    for g in dig(record, "activities-summary", group, "affiliation-group") or []:
        s = next((x[kind + "-summary"] for x in g.get("summaries") or [] if x.get(kind + "-summary")), None)
        org = text(dig(s, "organization", "name"), 160)
        if not org:
            continue
        row = {"role": text(s.get("role-title"), 160), "dept": text(s.get("department-name"), 160), "org": org,
               "city": text(dig(s, "organization", "address", "city"), 60), "country": text(dig(s, "organization", "address", "country"), 2),
               "from": year(s.get("start-date")), "to": year(s.get("end-date")), "url": link(dig(s, "url", "value"))}
        rows.append({k: v for k, v in row.items() if v})
    # Current first, then newest.
    return sorted(rows, key=lambda r: ("to" in r, -r.get("to", 0), -r.get("from", 0)))[:12]


def dois(ids) -> set[str]:
    return {str(dig(x, "external-id-normalized", "value") or x.get("external-id-value") or "").lower().split("doi.org/")[-1]
            for x in dig(ids, "external-id") or [] if x.get("external-id-type") == "doi"} - {""}


def works(record: dict) -> list[dict]:
    out = []
    for g in dig(record, "activities-summary", "works", "group") or []:
        s = next(iter(g.get("work-summary") or []), None)
        title = text(dig(s, "title", "title", "value"), 300)
        if title:
            d = dois(g.get("external-ids")) | dois(s.get("external-ids"))
            out.append({"t": title, "y": year(s.get("publication-date")), "v": text(dig(s, "journal-title", "value"), 120),
                        "u": "https://doi.org/" + min(d) if d else link(dig(s, "url", "value")), "_d": d})
    return out


def names_of(record: dict) -> list[str]:
    n = dig(record, "person", "name") or {}
    given, family = dig(n, "given-names", "value") or "", dig(n, "family-name", "value") or ""
    out = [dig(n, "credit-name", "value"), f"{given} {family}", f"{family} {given}"]
    out += [x.get("content") for x in dig(record, "person", "other-names", "other-name") or []]
    return [text(x, 120) for x in dict.fromkeys(out) if x and x.strip()]


def loose(name: str) -> tuple[str, ...]:
    """The words of a name without titles; initials and word order are left as they are."""
    return tuple(w for w in key(name).split() if w not in ("md", "mohammad", "mohammed", "muhammad", "dr", "prof", "professor", "engr"))


def same_name(ours: str, theirs: list[str]) -> bool:
    a = loose(ours)
    return bool(a) and any(sorted(a) == sorted(loose(t)) for t in theirs)


def summary(record: dict, ours: set[str]) -> dict:
    """The public parts worth showing. `ours` holds the DOIs and titles already in this list."""
    p = record.get("person") or {}
    W = works(record)
    rest = [w for w in W if not (w["_d"] & ours or norm(w["t"]) in ours)]
    rest.sort(key=lambda w: -w["y"])
    grants = []
    for g in dig(record, "activities-summary", "fundings", "group") or []:
        s = next(iter(g.get("funding-summary") or []), None)
        if title := text(dig(s, "title", "title", "value"), 240):
            grants.append({k: v for k, v in {"t": title, "org": text(dig(s, "organization", "name"), 160), "from": year(s.get("start-date")),
                                             "to": year(s.get("end-date")), "url": link(dig(s, "url", "value"))}.items() if v})
    out = {
        "name": next(iter(names_of(record)), ""),
        "also": [n for n in (text(x.get("content"), 120) for x in dig(p, "other-names", "other-name") or []) if n][:8],
        "bio": text(dig(p, "biography", "content"), 3000),
        "keywords": list(dict.fromkeys(k for x in dig(p, "keywords", "keyword") or [] for k in (text(t, 60) for t in re.split(r"[;,|]", x.get("content") or "")) if k))[:15],
        "links": [[text(x.get("url-name"), 80) or re.sub(r"^https?://(www\.)?|/.*$", "", u), u]
                  for x in dig(p, "researcher-urls", "researcher-url") or [] if (u := link(dig(x, "url", "value")))][:12],
        "ids": [[text(x.get("external-id-type"), 60), text(x.get("external-id-value"), 60), u]
                for x in dig(p, "external-identifiers", "external-identifier") or [] if (u := link(dig(x, "external-id-url", "value")))][:8],
        **{k: positions(record, *g) for k, g in GROUPS.items()},
        "grants": sorted(grants, key=lambda g: -g.get("from", 0))[:12],
        "reviews": sum(len(g.get("peer-review-group") or []) for g in dig(record, "activities-summary", "peer-reviews", "group") or []),
        "works": len(W),
        "other": [{k: v for k, v in w.items() if v and k != "_d"} for w in rest[:8]],
    }
    return {k: v for k, v in out.items() if v}


def candidates(data: dict, metadata: dict) -> dict[str, dict]:
    """{author page: ORCID, its name and its papers}"""
    claims = json.loads(CLAIMS.read_text(encoding="utf-8")) if CLAIMS.exists() else {}
    papers = defaultdict(list)
    for p in data["papers"]:
        for a in author_ids(p):
            papers[a].append(p)
    out = {}
    for a, prof in data["meta"].get("author_profiles", {}).items():
        by_hand = orcid(claims.get(a))
        o = by_hand or (orcid(prof.get("orcid")) if not prof.get("conflict") else None)
        if o and papers[a]:
            out[a] = {"orcid": o, "name": prof["name"], "papers": papers[a], "by_hand": bool(by_hand)}
    return out


def belongs(c: dict, record: dict, metadata: dict) -> bool:
    if not same_name(c["name"], names_of(record)):
        return False
    if c["by_hand"]:
        return True
    W = works(record)
    known = {d for w in W for d in w["_d"]} | {norm(w["t"]) for w in W}
    sure = 0
    for p in c["papers"]:
        rows = metadata.get(p["k"], {}).get("authorships") or []
        sure += (p.get("doi") or "").lower() in known or norm(p["t"]) in known or any(explicit_orcid(r) == c["orcid"] for r in rows)
    return sure * 2 >= len(c["papers"])


def fetch(session, o: str):
    """The record, None if ORCID says there is nothing to show. Raises when ORCID cannot be reached."""
    for attempt in range(4):
        try:
            r = session.get(f"{API}{o}/record", headers=HEADERS, timeout=40)
        except requests.RequestException:
            time.sleep(2 * 2 ** attempt)
            continue
        if r.status_code in (404, 409, 410):        # gone, locked or deactivated
            return None
        if r.ok:
            time.sleep(0.12)
            return r.json()
        time.sleep(min(60, 3 * 2 ** attempt))
    raise RuntimeError(f"ORCID did not answer for {o}")


def live() -> dict:
    r = requests.get(SITE_URL + "orcid.json", timeout=60)
    if r.status_code == 404:
        return {}
    r.raise_for_status()
    return r.json()["people"]


def write(people: dict) -> None:
    lines = ",\n".join(f"{json.dumps(k)}:{json.dumps(v, ensure_ascii=False, separators=(',', ':'))}" for k, v in sorted(people.items()))
    OUT.write_text('{"source":"Public records from orcid.org, shown with the ORCID of each person","people":{\n' + lines + "\n}}\n", encoding="utf-8")


def current_cache(current: dict) -> dict:
    """Keep published profiles only when the current page still has that ORCID."""
    cached = live()
    if not isinstance(cached, dict):
        raise ValueError("invalid ORCID profile cache")
    return {a: record for a, record in cached.items()
            if a in current and isinstance(record, dict) and record.get("orcid") == current[a]["orcid"]}


def restore_cache() -> None:
    """On refresh failure, never restore profiles without a current association."""
    try:
        data = json.loads((SITE / "papers.json").read_text(encoding="utf-8"))
        write(current_cache(candidates(data, {})))
    except (OSError, RuntimeError, ValueError, KeyError, TypeError):
        write({})


def add_claims(people: dict, data: dict, current: dict) -> int:
    """Read the claimed records that the website does not show yet, so nobody waits for the monthly update."""
    ours = {norm(p["t"]) for p in data["papers"]} | {p["doi"].lower() for p in data["papers"] if p.get("doi")}
    new = 0
    for a, c in current.items():
        if not c["by_hand"] or people.get(a, {}).get("orcid") == c["orcid"]:
            continue
        try:
            record = fetch(requests.Session(), c["orcid"])
        except (RuntimeError, ValueError) as e:
            print(f"::warning::{a}: {e}")
            continue
        if record and belongs(c, record, {}):
            people[a] = {"orcid": c["orcid"], **summary(record, ours)}
            new += 1
        else:
            print(f"::warning::{a}: the ORCID record is not public or has another name")
    return new


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--reuse", action="store_true", help="use the file that is on the website now")
    reuse = ap.parse_args().reuse
    data = json.loads((SITE / "papers.json").read_text(encoding="utf-8"))
    C = candidates(data, {})
    if reuse:
        old = current_cache(C)
        new = add_claims(old, data, C)
        write(old)
        print(f"kept {len(old) - new} ORCID profiles from the website, read {new} newly claimed")
        return 0
    metadata = json.loads((BIB_DIR / "openalex.json").read_text(encoding="utf-8"))["papers"]
    ours = {norm(p["t"]) for p in data["papers"]} | {p["doi"].lower() for p in data["papers"] if p.get("doi")}
    session, people, failed, not_same = requests.Session(), {}, 0, 0
    try:
        old = current_cache(C)
    except (requests.RequestException, ValueError, KeyError):
        old = {}
    print(f"{len(C)} people have an ORCID")
    for i, (a, c) in enumerate(C.items(), 1):
        try:
            record = fetch(session, c["orcid"])
        except (RuntimeError, ValueError) as e:
            failed += 1
            if failed == 8 and not people:
                raise RuntimeError(str(e)) from e
            if old.get(a, {}).get("orcid") == c["orcid"]:
                people[a] = old[a]
            continue
        if record is None:
            continue
        if belongs(c, record, metadata):
            people[a] = {"orcid": c["orcid"], **summary(record, ours)}
        else:
            not_same += 1
        if i % 200 == 0:
            print(f"  {i} read")
    write(people)
    have = lambda k: sum(k in v for v in people.values())
    print(f"{len(people)} profiles shown: {have('bio')} with a biography, {have('jobs')} with a position, {have('study')} with education, "
          f"{have('links')} with links, {have('awards')} with awards. {not_same} left out because name or papers did not agree, {failed} not reached.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as e:
        print(f"::warning::ORCID profiles were not updated: {e}")
        restore_cache()
