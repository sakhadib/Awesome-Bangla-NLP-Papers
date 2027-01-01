#!/usr/bin/env python3
"""Find Bangla datasets and models on the Hugging Face Hub.

Lists every dataset tagged with the Bangla language code and every model
tagged `bn`, adds repos whose name says Bangla, Bengali, Sylheti or
Chittagonian, then removes duplicates:

  * the same repo found by several searches is one entry;
  * quantized copies of a model (GGUF, AWQ...) fold into the model they were
    made from, or into the most downloaded copy when the original is not in
    the list;
  * repos whose model card is a byte-for-byte copy of another one fold into
    the more downloaded repo.

Code also settles two cases without a decision model: broadly multilingual
repos (labelled "one of many languages", kept only when well used) and repos
with no real card (dropped as undocumented).

Writes resources/.work/candidates.jsonl (not committed) for the classifier.

    python3 scripts/collect_hf.py            # collect
    python3 scripts/collect_hf.py --probe    # only print counts and samples

Set HF_TOKEN for higher rate limits; public listing works without it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "resources" / ".work"
# A repo tagged with more than this many languages, whose name does not say
# Bangla, is a broadly multilingual resource. Code labels it so without a model
# call, and keeps only well-used ones (Whisper, XLM-R, C4...) because the long
# tail is mostly fine-tunes for other languages that still carry every tag.
MANY_LANGUAGES = 5
MULTILINGUAL_MIN_DOWNLOADS = 1000
# Cards shorter than this cannot be judged; the repo is treated as undocumented.
MIN_CARD_CHARS = 80
NAME = re.compile(r"bangla(?!desh)|bengali|sylheti|chittagonian|banglish", re.IGNORECASE)

DATASET_FIELDS = ["author", "cardData", "description", "downloads", "likes", "lastModified",
                  "tags", "gated", "disabled", "private", "createdAt"]
MODEL_FIELDS = ["author", "cardData", "downloads", "likes", "lastModified", "tags",
                "pipeline_tag", "library_name", "gated", "disabled", "private", "createdAt"]


def _get(obj, name, default=None):
    v = getattr(obj, name, None)
    if v is None and hasattr(obj, "__dict__"):
        v = obj.__dict__.get(name)
    return default if v is None else v


def _list(fn, retries=5, **kw):
    for attempt in range(retries):
        try:
            return list(fn(**kw))
        except Exception as e:  # rate limits and transient errors
            if attempt == retries - 1:
                raise
            print(f"  retrying after {type(e).__name__}: {str(e)[:120]}")
            time.sleep(10 * (attempt + 1))
    return []


def fetch(api, log=print) -> tuple[dict[str, dict], dict[str, dict], Counter]:
    hits = Counter()
    found = {"dataset": {}, "model": {}}

    def add(kind, items, label):
        hits[f"{kind}:{label}"] = len(items)
        for it in items:
            found[kind].setdefault(it.id, it)

    add("dataset", _list(api.list_datasets, language="bn", expand=DATASET_FIELDS), "language:bn")
    add("model", _list(api.list_models, filter="bn", expand=MODEL_FIELDS), "tag:bn")
    for term in ["bangla", "bengali", "sylheti", "chittagonian", "banglish"]:
        add("dataset", _list(api.list_datasets, search=term, expand=DATASET_FIELDS), f"search:{term}")
        add("model", _list(api.list_models, search=term, expand=MODEL_FIELDS), f"search:{term}")
    return found["dataset"], found["model"], hits


def _licence(v) -> str:
    """Cards give a licence as a string or a list of strings."""
    if isinstance(v, (list, tuple)):
        return ", ".join(str(x) for x in v if x)
    return str(v) if v else ""


def to_record(kind: str, it) -> dict | None:
    if _get(it, "private") or _get(it, "disabled"):
        return None
    tags = list(_get(it, "tags", []) or [])
    card = _get(it, "card_data") or _get(it, "cardData") or {}
    if hasattr(card, "to_dict"):
        card = card.to_dict()
    last = _get(it, "last_modified") or _get(it, "lastModified")
    created = _get(it, "created_at") or _get(it, "createdAt")
    return {
        "id": it.id,
        "kind": kind,
        "author": _get(it, "author") or it.id.split("/")[0],
        "downloads": int(_get(it, "downloads", 0) or 0),
        "likes": int(_get(it, "likes", 0) or 0),
        "updated": str(last)[:10] if last else "",
        "created": str(created)[:10] if created else "",
        "tags": tags,
        "pipeline": _get(it, "pipeline_tag") or "",
        "library": _get(it, "library_name") or "",
        "gated": bool(_get(it, "gated")),
        "license": _licence(card.get("license") if isinstance(card, dict) else None)
                   or next((t.split(":", 1)[1] for t in tags if t.startswith("license:")), ""),
        "description": (_get(it, "description") or "").strip(),
        "arxiv": sorted({t.split(":", 1)[1] for t in tags if t.startswith("arxiv:")}),
        "base_quantized": [t.split(":", 2)[2] for t in tags if t.startswith("base_model:quantized:")],
        "languages": [t.split(":", 1)[1] for t in tags if t.startswith("language:")] or
                     [t for t in tags if re.fullmatch(r"[a-z]{2,3}", t)],
        "name_says_bangla": bool(NAME.search(it.id)),
    }


def fold_quantized(models: list[dict]) -> tuple[list[dict], int]:
    """Quantized copies fold into their original, or into the most downloaded copy."""
    by_id = {m["id"]: m for m in models}
    groups = defaultdict(list)
    keep = []
    for m in models:
        base = next((b for b in m["base_quantized"]), None)
        if base:
            groups[base].append(m)
        else:
            keep.append(m)
    folded = 0
    for base, copies in groups.items():
        if base in by_id and not by_id[base]["base_quantized"]:
            by_id[base].setdefault("copies", []).extend(c["id"] for c in copies)
            folded += len(copies)
        else:
            best = max(copies, key=lambda c: c["downloads"])
            best["copies"] = [c["id"] for c in copies if c is not best]
            folded += len(copies) - 1
            keep.append(best)
    return keep, folded


def readme(kind: str, rid: str, token: str | None, session) -> str:
    prefix = "datasets/" if kind == "dataset" else ""
    url = f"https://huggingface.co/{prefix}{rid}/raw/main/README.md"
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    for attempt in range(5):
        r = session.get(url, headers=headers, timeout=30)
        if r.status_code == 429:
            time.sleep(15 * (attempt + 1))
            continue
        return r.text if r.status_code == 200 else ""
    return ""


def clean_card(text: str) -> str:
    """Card prose without YAML front matter, code, tables, HTML or images."""
    text = text.lstrip("\ufeff \t\r\n")
    # Strip YAML front matter even with leading blanks, CRLF, trailing spaces, or EOF closing,
    # without eating markdown prose, headings, or lists wrapped between horizontal rules.
    fm = re.match(r"\A---[ \t]*\r?\n(?:(.*?)\r?\n)?---[ \t]*(?:\r?\n|\Z)", text, flags=re.S)
    if fm:
        body_lines = [ln for ln in (fm.group(1) or "").splitlines() if ln.strip()]
        kv_re = re.compile(r"^[A-Za-z0-9_.-]+[ \t]*:")
        if not body_lines or (
            any(kv_re.match(ln) for ln in body_lines)
            and all(ln.startswith((" ", "\t", "#", "-")) or kv_re.match(ln) for ln in body_lines)
        ):
            text = text[fm.end():]
    # Strip a lone leading horizontal rule (---) before card prose.
    text = re.sub(r"\A---[ \t]*(?:\r?\n|\Z)", "", text)
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"<[^>]+>|!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = "\n".join(l for l in text.splitlines() if not l.strip().startswith("|"))
    text = re.sub(r"[#*_>`]+", " ", text)
    return " ".join(text.split())


def fold_copies(recs: list[dict]) -> tuple[list[dict], int]:
    """Repos with an identical, non-trivial card are copies; keep the most downloaded."""
    groups = defaultdict(list)
    for r in recs:
        card = r.get("card", "")
        key = hashlib.sha1(card.encode()).hexdigest() if len(card) > 200 else r["id"]
        groups[(r["kind"], key)].append(r)
    out, folded = [], 0
    for g in groups.values():
        best = max(g, key=lambda r: (r["downloads"], r["likes"]))
        if len(g) > 1:
            best.setdefault("copies", []).extend(r["id"] for r in g if r is not best)
            folded += len(g) - 1
        out.append(best)
    return out, folded


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--probe", action="store_true", help="only print counts and samples")
    ap.add_argument("--known", type=Path, nargs="*", default=[],
                    help="results files whose repos already have answers (their cards are not refetched)")
    args = ap.parse_args()

    from huggingface_hub import HfApi
    import requests

    token = os.environ.get("HF_TOKEN") or None
    api = HfApi(token=token)
    t0 = time.time()
    datasets, models, hits = fetch(api)
    print("Search hits:", dict(hits), f"({time.time() - t0:.0f}s)")

    recs = [r for r in (to_record("dataset", d) for d in datasets.values()) if r]
    mrecs = [r for r in (to_record("model", m) for m in models.values()) if r]
    print(f"Unique public repos: {len(recs)} datasets, {len(mrecs)} models")
    mrecs, q = fold_quantized(mrecs)
    print(f"Quantized copies folded: {q}, leaving {len(mrecs)} models")
    recs += mrecs

    kept, dropped = [], 0
    for r in recs:
        if len(r["languages"]) > MANY_LANGUAGES and not r["name_says_bangla"]:
            if r["downloads"] < MULTILINGUAL_MIN_DOWNLOADS:
                dropped += 1
                continue
            r["auto"] = "multilingual_many"
        kept.append(r)
    recs = kept
    print(f"Broadly multilingual: {sum(bool(r.get('auto')) for r in recs)} well-used kept, "
          f"{dropped} less-used dropped")

    if args.probe:
        for kind in ("dataset", "model"):
            rs = [r for r in recs if r["kind"] == kind]
            dl = sorted(r["downloads"] for r in rs)
            print(f"\n{kind}s: {len(rs)}")
            print("  downloads: zero", sum(d == 0 for d in dl), "| >=10", sum(d >= 10 for d in dl),
                  "| >=100", sum(d >= 100 for d in dl), "| >=1000", sum(d >= 1000 for d in dl))
            print("  name says Bangla:", sum(r["name_says_bangla"] for r in rs),
                  "| tagged with 1 language:", sum(len(r["languages"]) == 1 for r in rs),
                  "| 2-5 languages:", sum(2 <= len(r["languages"]) <= 5 for r in rs),
                  "| more:", sum(len(r["languages"]) > 5 for r in rs))
            print("  with arXiv link:", sum(bool(r["arxiv"]) for r in rs), "| gated:", sum(r["gated"] for r in rs))
            print("  top pipelines:", Counter(r["pipeline"] or "-" for r in rs).most_common(10))
            print("  most downloaded:", [r["id"] for r in sorted(rs, key=lambda r: -r["downloads"])[:12]])
            import random
            random.seed(3)
            print("  random sample:", [r["id"] for r in random.sample(rs, min(15, len(rs)))])
        return 0

    known = set()
    for f in args.known:
        if f.exists():
            for line in f.read_text(encoding="utf-8").splitlines():
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if "answers" in rec:
                    known.add(rec["key"])
    session = requests.Session()
    fetched = 0
    for r in recs:
        if r["id"] in known:
            continue
        r["card"] = clean_card(readme(r["kind"], r["id"], token, session))[:4000]
        fetched += 1
        if fetched % 200 == 0:
            print(f"  fetched {fetched} cards")
    print(f"Fetched {fetched} model and dataset cards ({len(known)} already classified)")
    before = len(recs)
    recs = [r for r in recs if r["id"] in known or
            len(r.get("card", "")) + len(r.get("description", "")) >= MIN_CARD_CHARS]
    print(f"Undocumented repos dropped: {before - len(recs)}")
    recs, c = fold_copies(recs)
    print(f"Card copies folded: {c}")

    WORK.mkdir(parents=True, exist_ok=True)
    with open(WORK / "candidates.jsonl", "w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    kinds = Counter(r["kind"] for r in recs)
    print(f"Wrote {len(recs)} candidates ({kinds['dataset']} datasets, {kinds['model']} models)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
