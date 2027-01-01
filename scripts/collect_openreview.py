#!/usr/bin/env python3
"""Find Bangla papers anywhere on OpenReview and return them as BibTeX entries.

OpenReview's search index covers its own venues (ICLR, NeurIPS, ICML, TMLR,
workshops...) and records it imports from DBLP: arXiv preprints, journals and
other conferences. This module searches all of it (both API versions) and keeps
a paper only when:

  * its title or abstract names the language: Bangla, Bengali, Sylheti,
    Chittagonian or বাংলা ("Bangladesh" alone is not enough here, since it
    mostly brings in agriculture, climate and health papers);
  * it is published: rejected, withdrawn and under-review submissions are
    left out, arXiv preprints stay;
  * it is not a duplicate of a paper already taken, from the ACL Anthology or
    from OpenReview, by exact title or by first author plus a near-identical
    title. The ACL Anthology copy wins, then a published venue, then arXiv.

    python3 scripts/collect_openreview.py --probe    # print what would be added
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from process import get_field, plain  # noqa: E402

APIS = [("v2", "https://api2.openreview.net"), ("v1", "https://api.openreview.net")]
TERMS = ["Bangla", "Bengali", "Sylheti", "Chittagonian", "বাংলা"]
LANGUAGE = re.compile(r"\b(bangla(?!desh)\w*|bengali\w*|sylheti\w*|chittagonian\w*)\b|বাংলা", re.IGNORECASE)
PAGE = 1000
MAX_PAGES = 10
FUZZY = 0.8  # share of title words two versions of one paper must have in common

NOT_PUBLISHED = re.compile(
    r"submitted to|withdrawn|desk.?reject|rejected|under review|submission|preprint|^\s*$",
    re.IGNORECASE)
NOT_PUBLISHED_ID = re.compile(r"(Withdrawn|Rejected|Desk_Rejected)_Submission|/Submission$")
YEAR = re.compile(r"\b(19[5-9]\d|20\d\d)\b")


# ------------------------------------------------------------------ matching

def norm_title(t: str) -> str:
    """Exact-match key: letters and digits only, lower case."""
    return re.sub(r"[\W_]+", "", plain(t).lower())


def title_words(t: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", plain(t).lower()) if len(w) > 2}


def surname(name: str) -> str:
    """Last name from 'Last, First' (BibTeX) or 'First Last' (OpenReview)."""
    name = plain(name).strip()
    last = name.split(",")[0] if "," in name else (name.split() or [""])[-1]
    return re.sub(r"[^a-z]", "", last.lower())


class Seen:
    """Papers already taken, for exact and fuzzy duplicate checks."""

    def __init__(self):
        self.exact: set[str] = set()
        self.by_author: dict[str, list[set[str]]] = defaultdict(list)

    def add(self, title: str, first_author: str) -> None:
        self.exact.add(norm_title(title))
        self.by_author[surname(first_author)].append(title_words(title))

    def has(self, title: str, first_author: str) -> bool:
        if norm_title(title) in self.exact:
            return True
        words = title_words(title)
        if len(words) < 4:
            return False
        for other in self.by_author.get(surname(first_author), []):
            if len(words & other) / max(len(words | other), 1) >= FUZZY:
                return True
        return False


# ------------------------------------------------------------------ fetching

def _val(x):
    return x.get("value") if isinstance(x, dict) else x


def search(base: str, term: str, session: requests.Session) -> list[dict]:
    notes = []
    for page in range(MAX_PAGES):
        params = {"term": term, "content": "all", "group": "all", "source": "forum",
                  "limit": PAGE, "offset": page * PAGE}
        for attempt in range(7):
            r = session.get(f"{base}/notes/search", params=params, timeout=60)
            if r.status_code == 429 or r.status_code >= 500:
                wait = r.headers.get("Retry-After")
                time.sleep(float(wait) if wait and wait.isdigit() else min(90, 5 * 2 ** attempt))
                continue
            break
        r.raise_for_status()
        batch = r.json().get("notes", [])
        notes.extend(batch)
        if len(batch) < PAGE:
            break
        time.sleep(3)
    return notes


def to_record(note: dict, api: str) -> dict | None:
    c = note.get("content") or {}
    nid = note.get("forum") or note.get("id")
    if note.get("id") and note.get("forum") and note["id"] != note["forum"]:
        return None  # a reply, not a paper
    title = " ".join((_val(c.get("title")) or "").split())
    if not title:
        return None
    venue = " ".join((_val(c.get("venue")) or "").split())
    bib = _val(c.get("_bibtex")) or ""
    # Imported records carry their import date, so the venue or BibTeX year comes first.
    year = None
    for source in (venue, get_field(bib, "year") if bib else ""):
        m = YEAR.search(source or "")
        if m:
            year = int(m.group(1))
            break
    if year is None:
        ts = note.get("pdate") or note.get("odate") or note.get("cdate") or note.get("tcdate")
        year = time.gmtime(ts / 1000).tm_year if ts else None
    html = _val(c.get("html")) or ""
    pdf = _val(c.get("pdf")) or ""
    if pdf.startswith("/"):
        pdf = f"https://openreview.net{pdf}"
    return {
        "id": nid, "api": api, "title": title,
        "abstract": " ".join((_val(c.get("abstract")) or "").split()),
        "authors": [a for a in (_val(c.get("authors")) or []) if isinstance(a, str)],
        "venue": venue,
        "venueid": (_val(c.get("venueid")) or "").strip(),
        "year": year,
        "html": html if html.startswith("http") else "",
        "pdf": pdf if pdf.startswith("http") else "",
    }


def published(rec: dict) -> bool:
    if NOT_PUBLISHED_ID.search(rec["venueid"] or ""):
        return False
    return not NOT_PUBLISHED.search(rec["venue"])


def about_bangla(rec: dict) -> bool:
    return bool(LANGUAGE.search(plain(rec["title"])) or LANGUAGE.search(plain(rec["abstract"])))


def rank(rec: dict) -> tuple:
    """Which copy of a paper to keep: a published venue beats arXiv and bare Crossref records."""
    v = rec["venue"]
    tier = 2 if v.startswith("CoRR") or v.lower() == "arxiv" else 1 if v == "Crossref" else 3
    return (tier, bool(rec["abstract"]), rec["year"] or 0)


def fetch_all(log=print) -> tuple[list[dict], Counter, bool]:
    """Every forum note matching a search term, one record per id.

    The last value is False if any search failed, so callers can keep last
    month's OpenReview papers instead of dropping them."""
    session = requests.Session()
    session.headers["User-Agent"] = "Awesome-Bangla-NLP-Papers (github.com/sakhadib/Awesome-Bangla-NLP-Papers)"
    seen: dict[str, dict] = {}
    hits = Counter()
    complete = True
    for api, base in APIS:
        for term in TERMS:
            try:
                notes = search(base, term, session)
            except requests.RequestException as e:
                log(f"  ! OpenReview {api} search for {term!r} failed: {e}")
                complete = False
                continue
            hits[f"{api}:{term}"] = len(notes)
            for n in notes:
                rec = to_record(n, api)
                # API v2 holds the newer copy of venues that were migrated.
                if rec and (rec["id"] not in seen or seen[rec["id"]]["api"] == "v1"):
                    seen[rec["id"]] = rec
            time.sleep(3)
    return list(seen.values()), hits, complete


# ------------------------------------------------------------------ BibTeX

def _esc(s: str) -> str:
    # Values are written inside braces, so stray braces would break the entry.
    return " ".join(s.replace("{", "(").replace("}", ")").split())


def _authors(names: list[str]) -> str:
    out = []
    for a in names:
        parts = a.split()
        out.append(f"{parts[-1]}, {' '.join(parts[:-1])}" if len(parts) > 1 else a)
    return " and ".join(_esc(x) for x in out)


def previous_keys(bib_text: str) -> dict[str, str]:
    """Keys given to OpenReview papers in earlier months, by OpenReview page and by title.

    Labels and citation data are stored under these keys, so a paper must keep
    its key when a new paper with the same first word and year arrives.
    """
    keys: dict[str, str] = {}
    for e in re.split(r"\n(?=@)", bib_text):
        m = re.match(r"@\w+\s*\{\s*([^,\s]+)\s*,", e)
        forum = get_field(e, "openreview") if m else ""
        if forum:
            keys.setdefault(forum, m.group(1))
            keys.setdefault(norm_title(get_field(e, "title")), m.group(1))
    return keys


def to_bibtex(rec: dict, taken: set[str], key: str = "") -> str:
    first = surname(rec["authors"][0]) if rec["authors"] else "anon"
    word = next((w for w in re.findall(r"[A-Za-z]+", rec["title"]) if len(w) > 3), "paper").lower()
    base = re.sub(r"[^a-z0-9-]", "", f"{first or 'anon'}-{rec['year'] or 'nd'}-{word}")
    if not key:
        key, i = base, 2
        while key in taken:
            key, i = f"{base}-{i}", i + 1
    taken.add(key)
    forum = f"https://openreview.net/forum?id={rec['id']}"
    is_arxiv = rec["venue"].startswith("CoRR") or rec["venue"].lower() == "arxiv"
    fields = [
        ("title", rec["title"]),
        ("author", _authors(rec["authors"]) if rec["authors"] else ""),
        # "Crossref" is where DBLP got the record, not a venue, so it is left out.
        ("journal" if is_arxiv else "booktitle",
         "arXiv" if is_arxiv else ("" if rec["venue"] == "Crossref" else rec["venue"])),
        ("year", str(rec["year"] or "")),
        # Publons closed, so its links no longer open the paper.
        ("url", forum if "publons.com" in rec["html"] else rec["html"] or forum),
        ("pdf", rec["pdf"]),
        ("openreview", forum),
        ("abstract", rec["abstract"]),
    ]
    body = ",\n".join(f"    {k} = {{{v if k == 'author' else _esc(v)}}}" for k, v in fields if v)
    return f"@{'article' if is_arxiv else 'inproceedings'}{{{key},\n{body}\n}}"


def collect(acl: Seen, taken_keys: set[str], log=print, fetched=None,
            previous: dict[str, str] | None = None) -> tuple[list[str], dict]:
    """BibTeX entries for OpenReview papers not already in the ACL list, plus counts."""
    recs, hits, complete = fetched or fetch_all(log)
    stats = {"found": len(recs), "complete": complete}
    recs = [r for r in recs if about_bangla(r)]
    stats["about_bangla"] = len(recs)
    recs = [r for r in recs if published(r)]
    stats["published"] = len(recs)

    picked, seen = [], Seen()
    dup_acl = dup_or = 0
    for r in sorted(recs, key=rank, reverse=True):
        first = r["authors"][0] if r["authors"] else ""
        if acl.has(r["title"], first):
            dup_acl += 1
        elif seen.has(r["title"], first):
            dup_or += 1
        else:
            seen.add(r["title"], first)
            picked.append(r)
    stats.update(duplicate_of_acl=dup_acl, duplicate_within_openreview=dup_or, added=len(picked))
    picked.sort(key=lambda r: (-(r["year"] or 0), r["title"].lower()))
    previous = previous or {}
    kept, used = {}, set(taken_keys)
    for r in picked:
        key = previous.get(f"https://openreview.net/forum?id={r['id']}") or previous.get(norm_title(_esc(r["title"])))
        if key and key not in used:
            kept[r["id"]] = key
            used.add(key)
    # A key that was ever in the list is never handed to another paper.
    taken_keys |= set(previous.values())
    return [to_bibtex(r, taken_keys, kept.get(r["id"], "")) for r in picked], stats


def acl_index(bib_text: str) -> tuple[Seen, set[str]]:
    seen, keys = Seen(), set()
    for e in re.split(r"\n(?=@)", bib_text):
        m = re.match(r"@\w+\s*\{\s*([^,\s]+)\s*,", e)
        if not m:
            continue
        keys.add(m.group(1))
        if "aclanthology.org" in e:
            author = get_field(e, "author") or get_field(e, "editor")
            seen.add(get_field(e, "title"), re.split(r"\s+and\s+", author.strip())[0] if author else "")
    return seen, keys


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--probe", action="store_true", help="print what would be added")
    ap.add_argument("--acl", type=Path, default=Path(__file__).resolve().parent.parent / "bibtex" / "papers.bib")
    args = ap.parse_args()

    acl, keys = acl_index(args.acl.read_text(encoding="utf-8") if args.acl.exists() else "")
    fetched = fetch_all()
    print("Search hits:", dict(fetched[1]), "complete" if fetched[2] else "INCOMPLETE")
    entries, stats = collect(acl, keys, fetched=fetched)
    print("Stats:", stats)
    print("Sources:", dict(Counter(
        "arXiv" if "journal = {arXiv}" in e else "Crossref" if "{Crossref}" in e else "venue" for e in entries)))
    for e in entries[:25]:
        print("  -", get_field(e, "year"), plain(get_field(e, "title"))[:85], "|",
              (get_field(e, "booktitle") or get_field(e, "journal"))[:35])
    return 0


if __name__ == "__main__":
    sys.exit(main())
