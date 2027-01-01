#!/usr/bin/env python3
"""Extract Bangla-relevant papers from the ACL Anthology BibTeX dump.

Reads raw/anthology+abstracts.bib.gz (or downloads a fresh copy with
--download), adds Bangla papers found on OpenReview (collect_openreview.py,
skip with --no-openreview), keeps every paper whose title, abstract or venue mentions Bangla /
Bengali / Bangladesh(i) / Sylheti / Chittagonian / বাংলা, and writes the
original BibTeX entries (abstracts included) to:

    bibtex/papers.bib            the full current list, overwritten each run
    bibtex/new/<YYYY-MM>.bib     only the papers first seen this month
    bibtex/meta.json             when the list was last refreshed

Only new papers add to the repository's size each month.

Usage (from repo root):
    python scripts/process.py              # use existing raw dump
    python scripts/process.py --download   # fetch latest dump first
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "raw" / "anthology+abstracts.bib.gz"
OUT_DIR = ROOT / "bibtex"
URL = "https://aclanthology.org/anthology+abstracts.bib.gz"

# Deterministic relevance rule. Bare "Bengal" is left out on purpose, so
# "Bay of Bengal" / "West Bengal" papers are not matched.
PATTERN = re.compile(
    r"\b(bangla\w*|bengali\w*|bangladesh\w*|sylheti\w*|chittagonian\w*)\b"
    r"|বাংলা",
    re.IGNORECASE,
)

# Volume-level entries are not papers.
SKIP_TYPES = {"proceedings"}


def download(dest: Path) -> None:
    import requests

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"Downloading {URL} ...")
    with requests.get(URL, stream=True, timeout=60) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0))
        done = 0
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 20):
                f.write(chunk)
                done += len(chunk)
                if total:
                    print(f"\r  {done / 1e6:.1f} / {total / 1e6:.1f} MB", end="")
    print()
    tmp.replace(dest)


def iter_entries(path: Path):
    """Yield each BibTeX entry as raw text. Entries start with '@' at column 0."""
    buf: list[str] = []
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            if line.startswith("@") and buf:
                yield "".join(buf)
                buf = []
            buf.append(line)
    if buf:
        yield "".join(buf)


def get_field(entry: str, name: str) -> str:
    """Return the value of a quoted or braced field, handling nested braces."""
    m = re.search(rf"^\s*{name}\s*=\s*([\"{{])", entry, re.IGNORECASE | re.MULTILINE)
    if not m:
        return ""
    opener = m.group(1)
    i = m.end()
    depth = 0
    start = i
    while i < len(entry):
        c = entry[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            if depth == 0 and opener == "{":
                return entry[start:i]
            depth -= 1
        elif c == '"' and opener == '"' and depth == 0:
            return entry[start:i]
        i += 1
    return entry[start:]


def plain(text: str) -> str:
    """Strip LaTeX casing braces and accent commands so '{B}angla' matches."""
    text = re.sub(r"\\[a-zA-Z]+\s*", " ", text)
    text = re.sub(r"\\.", "", text)
    return text.replace("{", "").replace("}", "")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--download", action="store_true", help="fetch the latest dump first")
    ap.add_argument("--input", type=Path, default=RAW, help="path to the .bib.gz dump")
    ap.add_argument("--no-openreview", action="store_true",
                    help="skip the OpenReview search and keep last month's OpenReview papers")
    ap.add_argument("--month", default=dt.date.today().strftime("%Y-%m"),
                    help="month the new papers are filed under, default current YYYY-MM")
    args = ap.parse_args()

    if args.download:
        download(args.input)
    if not args.input.exists():
        print(f"Dump not found: {args.input}\nRun again with --download.", file=sys.stderr)
        return 1

    OUT_DIR.mkdir(exist_ok=True)
    out_path = OUT_DIR / "papers.bib"
    known = set()
    if out_path.exists():
        known = set(re.findall(r"^@\w+\s*\{\s*([^,\s]+)\s*,", out_path.read_text(encoding="utf-8"), re.M))
    for old in (OUT_DIR / "new").glob("*.bib"):
        known |= set(re.findall(r"^@\w+\s*\{\s*([^,\s]+)\s*,", old.read_text(encoding="utf-8"), re.M))

    previous = out_path.read_text(encoding="utf-8") if out_path.exists() else ""

    total = no_abstract = 0
    acl_entries: list[str] = []
    for entry in iter_entries(args.input):
        m = re.match(r"@(\w+)\s*\{", entry)
        if not m or m.group(1).lower() in SKIP_TYPES:
            continue
        total += 1
        title = plain(get_field(entry, "title"))
        abstract = plain(get_field(entry, "abstract"))
        # booktitle catches papers in Bangla venues (e.g. the BLP workshop)
        # that never name the language in their own title or abstract.
        venue = plain(get_field(entry, "booktitle"))
        if PATTERN.search(title) or PATTERN.search(abstract) or PATTERN.search(venue):
            acl_entries.append(entry.rstrip())
            if not abstract:
                no_abstract += 1
    print(f"ACL Anthology: scanned {total:,} papers, kept {len(acl_entries):,} "
          f"({no_abstract:,} without abstract).")

    or_entries: list[str] = []
    if not args.no_openreview:
        from collect_openreview import acl_index, collect, previous_keys
        acl_seen, keys = acl_index("\n\n".join(acl_entries))
        or_entries, stats = collect(acl_seen, keys, previous=previous_keys(previous))
        print("OpenReview:", ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in stats.items()))
        if not stats["complete"]:
            # A failed search must not drop papers found in earlier months.
            kept_before = [e.strip() for e in re.split(r"\n(?=@)", previous) if "openreview = {" in e]
            if len(kept_before) > len(or_entries):
                print(f"  OpenReview search was incomplete; keeping last month's {len(kept_before)} papers.")
                or_entries = kept_before
    else:
        or_entries = [e.strip() for e in re.split(r"\n(?=@)", previous) if "openreview = {" in e]

    # Papers added by hand (from "Add a paper" issues) that neither source has yet.
    extra = OUT_DIR / "extra_papers.bib"
    have = {re.sub(r"\W+", "", plain(get_field(e, "title")).lower()) for e in acl_entries + or_entries}
    by_hand = [e.strip() for e in re.split(r"\n(?=@)", extra.read_text(encoding="utf-8"))
               if e.strip().startswith("@") and re.sub(r"\W+", "", plain(get_field(e, "title")).lower()) not in have
               ] if extra.exists() else []

    entries = acl_entries + or_entries + by_hand
    out_path.write_text("\n\n".join(entries) + "\n", encoding="utf-8")
    kept = len(entries)
    new_entries = []
    # The Anthology sometimes renames a key; a paper with a known title is not new.
    def title_key(e: str) -> str:
        return re.sub(r"\W+", "", plain(get_field(e, "title")).lower())
    known_titles = {title_key(e) for e in re.split(r"\n(?=@)", previous) if e.strip()}
    for entry in entries:
        key = re.match(r"@\w+\s*\{\s*([^,\s]+)\s*,", entry)
        if key and key.group(1) not in known and title_key(entry) not in known_titles:
            new_entries.append(entry)

    if new_entries:
        new_dir = OUT_DIR / "new"
        new_dir.mkdir(exist_ok=True)
        month_file = new_dir / f"{args.month}.bib"
        earlier = month_file.read_text(encoding="utf-8").strip() if month_file.exists() else ""
        month_file.write_text("\n\n".join(([earlier] if earlier else []) + new_entries) + "\n", encoding="utf-8")
    (OUT_DIR / "meta.json").write_text(json.dumps(
        {"updated": args.month, "refreshed": dt.date.today().isoformat(), "papers": kept,
         "new": len(new_entries)}, indent=2) + "\n", encoding="utf-8")

    print(f"{kept:,} papers in total ({len(acl_entries):,} ACL Anthology, "
          f"{len(or_entries):,} OpenReview), {len(new_entries):,} new.")
    print(f"Wrote {out_path.relative_to(ROOT)}" +
          (f" and bibtex/new/{args.month}.bib" if new_entries else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
