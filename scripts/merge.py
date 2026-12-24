#!/usr/bin/env python3
"""Merge decision-model results from several models into final labels.

Reads every results/<month>/*.jsonl written by classify.py (default: the
latest month), averages each model's probabilities per question (a soft
vote), and writes:

    results/<month>/merged.json   full record per paper: labels, averaged
                                  probabilities, each model's own label
    results/<month>/merged.csv    one row per paper, labels only
    results/<month>/review.csv    papers that need a human look, with reasons

Usage (from repo root):
    python3 scripts/merge.py
    python3 scripts/merge.py --month 2026-12
    python3 scripts/merge.py --models typesafe_jev-1.16 google_gemini-decision-2
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
OWN_FILES = {"merged"}

# ---- Gates. Each threshold applies to the probability averaged over models.
# Yes/no questions: >= YES counts as yes. Between REVIEW_LOW and REVIEW_HIGH
# the models are unsure, so the paper is flagged rather than trusted.
YES = 0.5
REVIEW_LOW, REVIEW_HIGH = 0.3, 0.7
# Choice questions: if the top averaged option is below this, the models
# spread their probability and the label is flagged. A wrong task label only
# misfiles a paper in the list, so this is lenient.
MIN_CHOICE_PROB = 0.5

CENTRALITY_LEVELS = ["passing", "multilingual_many", "multilingual_few", "primary"]
CONTRIBS = ["dataset", "method", "evaluation", "survey", "shared_task", "tool"]
# The models disagree a lot on these two (71-76% three-way agreement in Dec
# 2026), so their uncertainty is recorded as a note but does not by itself
# send a paper to review; otherwise half the list would need checking.
SOFT_CONTRIBS = {"method", "evaluation"}
NO_TASK = "other"


def load_model(path: Path) -> dict[str, dict]:
    """Latest successful record per bib key."""
    recs = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if "answers" in r:
            recs[r["key"]] = r
    return recs


def mean_dist(dists: list[dict]) -> dict:
    keys = set().union(*dists)
    return {k: sum(d.get(k, 0.0) for d in dists) / len(dists) for k in sorted(keys)}


def top(dist: dict) -> tuple[str, float]:
    k = max(dist, key=dist.get)
    return k, dist[k]


def argmax(answer: dict) -> str:
    if "choice" in answer:
        return answer["choice"]
    p = answer.get("probabilities") or {}
    return max(p, key=p.get) if p else str(round(answer["score"]))


def merge_paper(key: str, per_model: dict[str, dict]) -> dict:
    any_rec = next(iter(per_model.values()))
    models = list(per_model)
    ans = {m: r["answers"] for m, r in per_model.items()}
    review: list[str] = []

    # Centrality (score): average the per-level distributions.
    cen = mean_dist([ans[m]["bangla_centrality"]["probabilities"] for m in models])
    cen_level, cen_p = top(cen)
    cen_votes = {m: CENTRALITY_LEVELS[int(argmax(ans[m]["bangla_centrality"]))] for m in models}
    if cen_p < MIN_CHOICE_PROB:
        review.append(f"centrality unsure ({cen_p:.2f})")

    # Task: the choice counts only if the models think some option fits.
    fits = sum(ans[m]["task_fits"]["noul"] for m in models) / len(models)
    task_dist = mean_dist([ans[m]["task"]["probabilities"] for m in models])
    task_top, task_p = top(task_dist)
    task_votes = {m: ans[m]["task"]["choice"] for m in models}
    if fits >= REVIEW_HIGH:
        task = task_top
    elif fits <= REVIEW_LOW:
        task = NO_TASK
    else:
        task = task_top
        review.append(f"task may not fit any class (fits {fits:.2f})")
    if task != NO_TASK and task_p < MIN_CHOICE_PROB:
        review.append(f"task unsure ({task_top} {task_p:.2f})")
    if len(set(task_votes.values())) == len(models) > 2:
        review.append("every model picked a different task")

    # Modality (choice).
    mod_dist = mean_dist([ans[m]["modality"]["probabilities"] for m in models])
    modality, mod_p = top(mod_dist)
    if mod_p < MIN_CHOICE_PROB:
        review.append(f"modality unsure ({modality} {mod_p:.2f})")

    # Contributions (independent yes/no each).
    contrib_p = {c: sum(ans[m][f"contrib_{c}"]["noul"] for m in models) / len(models)
                 for c in CONTRIBS}
    contribs = [c for c, p in contrib_p.items() if p >= YES]
    notes: list[str] = []
    for c, p in contrib_p.items():
        if REVIEW_LOW < p < REVIEW_HIGH:
            (notes if c in SOFT_CONTRIBS else review).append(f"contribution {c} unsure ({p:.2f})")

    return {
        "key": key,
        "title": any_rec["title"],
        "year": any_rec["year"],
        "url": any_rec["url"],
        "has_abstract": any_rec["has_abstract"],
        "labels": {
            "centrality": CENTRALITY_LEVELS[int(cen_level)],
            "task": task,
            "modality": modality,
            "contributions": contribs,
        },
        "include": CENTRALITY_LEVELS[int(cen_level)] != "passing",
        "review": review,
        "notes": notes,
        "probabilities": {
            "centrality": {CENTRALITY_LEVELS[int(k)]: round(v, 4) for k, v in cen.items()},
            "task_fits": round(fits, 4),
            "task": {k: round(v, 4) for k, v in task_dist.items()},
            "modality": {k: round(v, 4) for k, v in mod_dist.items()},
            "contributions": {k: round(v, 4) for k, v in contrib_p.items()},
        },
        "votes": {"centrality": cen_votes, "task": task_votes},
        "models": {m: r["model"] for m, r in per_model.items()},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--month", help="results/<month> folder (default: latest)")
    ap.add_argument("--models", nargs="+", help="file stems to merge (default: all)")
    args = ap.parse_args()

    if args.month:
        folder = RESULTS / args.month
    else:
        folders = sorted(p for p in RESULTS.glob("*") if p.is_dir())
        if not folders:
            sys.exit("No results/<month>/ folder found. Run scripts/classify.py first.")
        folder = folders[-1]

    files = sorted(p for p in folder.glob("*.jsonl") if p.stem not in OWN_FILES)
    if args.models:
        files = [p for p in files if p.stem in set(args.models)]
    if not files:
        sys.exit(f"No model results in {folder}.")

    data = {p.stem: load_model(p) for p in files}
    all_keys = sorted(set().union(*data.values()))
    print(f"Merging {len(files)} models from {folder.relative_to(ROOT)}: " + ", ".join(data))

    merged, missing = [], Counter()
    for key in all_keys:
        per_model = {m: d[key] for m, d in data.items() if key in d}
        for m in data:
            if key not in data[m]:
                missing[m] += 1
        rec = merge_paper(key, per_model)
        if len(per_model) < len(data):
            rec["review"].append(f"only {len(per_model)}/{len(data)} models answered")
        merged.append(rec)

    (folder / "merged.json").write_text(
        json.dumps(merged, ensure_ascii=False, indent=1), encoding="utf-8")

    cols = ["key", "title", "year", "url", "include", "centrality", "task", "modality",
            "contributions", "has_abstract", "needs_review"]
    with open(folder / "merged.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in merged:
            L = r["labels"]
            w.writerow([r["key"], r["title"], r["year"], r["url"], r["include"],
                        L["centrality"], L["task"], L["modality"], ";".join(L["contributions"]),
                        r["has_abstract"], bool(r["review"])])

    flagged = [r for r in merged if r["review"]]
    with open(folder / "review.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["key", "title", "url", "centrality", "task", "contributions", "reasons"])
        for r in flagged:
            L = r["labels"]
            w.writerow([r["key"], r["title"], r["url"], L["centrality"], L["task"],
                        ";".join(L["contributions"]), " | ".join(r["review"])])

    inc = sum(r["include"] for r in merged)
    print(f"{len(merged)} papers: {inc} included, {len(merged) - inc} only mention Bangla in passing")
    print("centrality:", dict(Counter(r["labels"]["centrality"] for r in merged).most_common()))
    print("task:", dict(Counter(r["labels"]["task"] for r in merged).most_common()))
    print(f"{len(flagged)} flagged for review")
    for m, n in missing.items():
        print(f"  note: {m} has no answer for {n} papers")
    print(f"Wrote {folder.relative_to(ROOT)}/merged.json, merged.csv, review.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
