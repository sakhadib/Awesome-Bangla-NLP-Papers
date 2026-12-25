#!/usr/bin/env python3
"""Merge decision-model answers for Hugging Face repos into the published lists.

Reads resources/.work/candidates.jsonl (this month's catalogue) and
results/resources/<model>.jsonl for every model in scripts/resource_models.txt,
averages the models' probabilities, and writes the repos worth listing to:

    resources/datasets.json
    resources/models.json

A repo is listed when the models think it is a documented resource and Bangla
is more than a passing mention. Task and data type fall back to the Hub's own
tags where those settle it.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CANDIDATES = ROOT / "resources" / ".work" / "candidates.jsonl"
RESULTS = ROOT / "results" / "resources"
MODELS_FILE = Path(__file__).resolve().parent / "resource_models.txt"
OUT = ROOT / "resources"

REAL = 0.5        # averaged P(documented resource) needed to list a repo
TASK_FITS = 0.5   # averaged P(some task fits) needed to trust the task choice
LEVELS = ["passing", "multilingual_many", "multilingual_few", "primary"]

HUB_TASK = {
    "automatic-speech-recognition": "speech", "text-to-speech": "speech", "text-to-audio": "speech",
    "audio-classification": "speech", "audio-to-audio": "speech", "voice-activity-detection": "speech",
    "translation": "machine_translation",
    "text-classification": "text_classification", "zero-shot-classification": "text_classification",
    "token-classification": "information_extraction",
    "question-answering": "question_answering", "table-question-answering": "question_answering",
    "summarization": "generation_summarization", "text2text-generation": "generation_summarization",
    "fill-mask": "language_models_representations", "feature-extraction": "language_models_representations",
    "sentence-similarity": "language_models_representations", "text-generation": "language_models_representations",
    "text-retrieval": "information_retrieval",
    "image-to-text": "ocr_handwriting",
}
HUB_MODALITY = {
    "automatic-speech-recognition": "speech_audio", "text-to-speech": "speech_audio",
    "text-to-audio": "speech_audio", "audio-classification": "speech_audio", "audio-to-audio": "speech_audio",
    "voice-activity-detection": "speech_audio",
    "image-to-text": "image_document", "image-classification": "image_document",
    "object-detection": "image_document", "image-segmentation": "image_document",
    "image-text-to-text": "multimodal", "visual-question-answering": "multimodal",
    "any-to-any": "multimodal", "video-text-to-text": "multimodal",
}


def hub_tasks(r: dict) -> list[str]:
    out = [r["pipeline"]] if r.get("pipeline") else []
    out += [t.split(":", 1)[1] for t in r["tags"] if t.startswith("task_categories:")]
    return out


def code_task(r: dict) -> str | None:
    return next((HUB_TASK[t] for t in hub_tasks(r) if t in HUB_TASK), None)


def code_modality(r: dict) -> str:
    mods = {t.split(":", 1)[1] for t in r["tags"] if t.startswith("modality:")}
    if "audio" in mods and "text" not in mods:
        return "speech_audio"
    if mods & {"image", "video"} and "text" in mods:
        return "multimodal"
    if mods & {"image", "video"}:
        return "image_document"
    if "audio" in mods:
        return "speech_audio"
    return next((HUB_MODALITY[t] for t in hub_tasks(r) if t in HUB_MODALITY), "text")


def load(model: str) -> dict[str, dict]:
    f = RESULTS / (re.sub(r"[^A-Za-z0-9._-]+", "_", model) + ".jsonl")
    out = {}
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "answers" in rec:
                out[rec["key"]] = rec
    return out


def mean(dists: list[dict]) -> dict:
    keys = set().union(*dists)
    return {k: sum(d.get(k, 0.0) for d in dists) / len(dists) for k in keys}


def main() -> int:
    if not CANDIDATES.exists():
        sys.exit("No candidates. Run scripts/collect_hf.py first.")
    models = [l.strip() for l in MODELS_FILE.read_text().splitlines() if l.strip() and not l.startswith("#")]
    answers = {m: load(m) for m in models}
    cands = [json.loads(l) for l in CANDIDATES.read_text(encoding="utf-8").splitlines() if l.strip()]
    previous = {}
    for kind in ("datasets", "models"):
        f = OUT / f"{kind}.json"
        if f.exists():
            previous.update({r["id"]: r for r in json.loads(f.read_text(encoding="utf-8"))})

    listed = {"dataset": [], "model": []}
    why = Counter()
    for c in cands:
        if c.get("auto"):
            role, real, task = c["auto"], 1.0, code_task(c) or "other"
        else:
            recs = [answers[m][c["id"]] for m in models if c["id"] in answers[m]]
            if not recs:
                why["not classified yet"] += 1
                continue
            A = [r["answers"] for r in recs]
            cen = mean([a["bangla_centrality"]["probabilities"] for a in A])
            role = LEVELS[int(max(cen, key=cen.get))]
            real = sum(a["real_resource"]["noul"] for a in A) / len(A)
            fits = sum(a["task_fits"]["noul"] for a in A) / len(A)
            tdist = mean([a["task"]["probabilities"] for a in A])
            task = max(tdist, key=tdist.get) if fits >= TASK_FITS else (code_task(c) or "other")
        if real < REAL:
            why["undocumented or placeholder"] += 1
            continue
        if role == "passing":
            why["Bangla only in passing"] += 1
            continue
        desc = ""
        if c.get("card") or c.get("description"):
            from classify_resources import short_description
            desc = short_description(c)
        if not desc:
            desc = next((answers[m][c["id"]].get("desc", "") for m in models if c["id"] in answers[m]), "") \
                or previous.get(c["id"], {}).get("desc", "")
        prefix = "datasets/" if c["kind"] == "dataset" else ""
        listed[c["kind"]].append({
            "id": c["id"], "url": f"https://huggingface.co/{prefix}{c['id']}",
            "author": c["author"], "desc": desc,
            "task": task, "role": role, "mod": code_modality(c),
            "downloads": c["downloads"], "likes": c["likes"], "updated": c["updated"],
            "license": (", ".join(c["license"]) if isinstance(c["license"], list) else c["license"]) or "",
            "gated": c["gated"],
            "arxiv": c["arxiv"][:5], "copies": len(c.get("copies", [])),
            "hub_task": (hub_tasks(c) or [""])[0],
        })
        why["listed"] += 1

    OUT.mkdir(exist_ok=True)
    for kind, name in (("dataset", "datasets"), ("model", "models")):
        rows = sorted(listed[kind], key=lambda r: r["id"].lower())
        (OUT / f"{name}.json").write_text(
            "[\n" + ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows) + "\n]\n",
            encoding="utf-8")
    print(f"Listed {len(listed['dataset'])} datasets and {len(listed['model'])} models.", dict(why))
    print("Tasks:", Counter(r["task"] for k in listed for r in listed[k]).most_common())
    return 0


if __name__ == "__main__":
    sys.exit(main())
