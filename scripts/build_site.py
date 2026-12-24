#!/usr/bin/env python3
"""Build the website data and the README paper list.

Reads the latest bibtex/<month>.bib (every paper with its BibTeX) and the
merged labels in results/<month>/merged.json (newest month wins per paper),
then writes:

    site/papers.json   everything the search site needs
    README.md          the part between the PAPERS markers is regenerated

Usage (from repo root):
    python3 scripts/build_site.py
"""

from __future__ import annotations

import datetime as dt
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIB_DIR = ROOT / "bibtex"
RESULTS = ROOT / "results"
SITE = ROOT / "site"
README = ROOT / "README.md"
SITE_URL = "https://sakhadib.github.io/Awesome-Bangla-NLP-Papers/"
START, END = "<!-- PAPERS:START -->", "<!-- PAPERS:END -->"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from process import get_field  # noqa: E402

TASK_NAMES = {
    "machine_translation": "Machine translation",
    "speech": "Speech",
    "ocr_handwriting": "OCR and handwriting",
    "sentiment_emotion": "Sentiment and emotion",
    "hate_abuse_misinformation": "Hate speech, abuse and misinformation",
    "information_extraction": "Information extraction",
    "question_answering": "Question answering",
    "generation_summarization": "Generation and summarization",
    "text_classification": "Text classification",
    "core_linguistics": "Core linguistics",
    "language_models_representations": "Language models and representations",
    "llm_evaluation": "LLM evaluation",
    "code_generation": "Code generation",
    "information_retrieval": "Information retrieval",
    "lexical_resources": "Lexical resources",
    "other": "Other",
}
ROLE_NAMES = {
    "primary": "Main language",
    "multilingual_few": "One of a few languages",
    "multilingual_many": "One of many languages",
    "passing": "Mentioned in passing",
}
CONTRIB_NAMES = {
    "dataset": "Dataset",
    "method": "Method",
    "evaluation": "Evaluation",
    "survey": "Survey",
    "shared_task": "Shared task",
    "tool": "Tool",
}
MODALITY_NAMES = {
    "text": "Text",
    "speech_audio": "Audio",
    "image_document": "Images and documents",
    "multimodal": "Multimodal",
}
MONTHS = {m: i for i, m in enumerate(
    "jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}

# ---------------------------------------------------------------- LaTeX

ACCENTS = {"'": "\u0301", "`": "\u0300", "^": "\u0302", '"': "\u0308", "~": "\u0303",
           "=": "\u0304", ".": "\u0307", "c": "\u0327", "v": "\u030C", "u": "\u0306",
           "H": "\u030B", "r": "\u030A", "k": "\u0328", "d": "\u0323"}
SPECIAL = {"o": "ø", "O": "Ø", "ss": "ß", "ae": "æ", "AE": "Æ", "oe": "œ", "OE": "Œ",
           "l": "ł", "L": "Ł", "th": "þ", "TH": "Þ", "dh": "ð", "DH": "Ð", "dj": "đ", "DJ": "Đ", "ng": "ŋ", "aa": "å", "AA": "Å", "i": "ı", "j": "ȷ",
           "leftrightarrow": "↔", "rightarrow": "→", "leftarrow": "←", "to": "→",
           "times": "×", "pm": "±", "approx": "≈", "sim": "~", "geq": "≥", "leq": "≤",
           "ge": "≥", "le": "≤", "cdot": "·", "ldots": "…", "dots": "…", "textendash": "–",
           "textemdash": "—", "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ",
           "lambda": "λ", "mu": "μ", "sigma": "σ", "tau": "τ", "theta": "θ", "rho": "ρ",
           "uparrow": "↑", "downarrow": "↓", "infty": "∞", "%": "%", "&": "&", "_": "_",
           "#": "#", "$": "$"}
ACCENT_RE = re.compile(
    r"\\([`'^\"~=.]|[cvuHrkd](?=[\s{]))\s*(?:\{\s*(\\?[A-Za-z])\s*\}|(\\?[A-Za-z]))")


def latex(s: str) -> str:
    if not s:
        return ""

    def accent(m):
        base = (m.group(2) or m.group(3)).lstrip("\\")
        base = {"i": "i", "j": "j"}.get(base, base)
        return unicodedata.normalize("NFC", base + ACCENTS[m.group(1)])

    s = ACCENT_RE.sub(accent, s)
    s = re.sub(r"\\(?:textit|emph|textbf|textsc|texttt|textrm|textsf|mathrm|mathbf|"
               r"mathit|ensuremath|mbox|text|url|href\{[^}]*\})\s*", "", s)
    s = re.sub(r"\\([A-Za-z]+|[%&_#$])(?![A-Za-z])\s?",
               lambda m: SPECIAL.get(m.group(1), ""), s)
    s = re.sub(r"\\(.)", r"\1", s)  # leftover escapes such as \{ or \:
    s = s.replace("$", "").replace("{", "").replace("}", "")
    s = s.replace("---", "—").replace("--", "–").replace("~", " ")
    s = s.replace("``", "“").replace("''", "”")
    return " ".join(s.split())


def authors(field: str) -> list[str]:
    out = []
    for name in re.split(r"\s+and\s+", field.strip()):
        name = latex(name)
        if not name:
            continue
        if "," in name:
            last, first = [x.strip() for x in name.split(",", 1)]
            name = f"{first} {last}".strip()
        out.append(name)
    return out


# ---------------------------------------------------------------- data

def entries(path: Path):
    for e in re.split(r"\n(?=@)", path.read_text(encoding="utf-8").strip()):
        m = re.match(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", e)
        if m:
            yield m.group(2), e.strip()


def load_labels() -> dict[str, dict]:
    labels: dict[str, dict] = {}
    for folder in sorted(p for p in RESULTS.glob("*") if p.is_dir()):
        f = folder / "merged.json"
        if f.exists():
            for r in json.loads(f.read_text(encoding="utf-8")):
                labels[r["key"]] = r
    return labels


def build() -> tuple[dict, list[dict]]:
    bibs = sorted(BIB_DIR.glob("*.bib"))
    if not bibs:
        sys.exit("No bibtex/*.bib found. Run scripts/process.py first.")
    latest = bibs[-1]

    first_seen: dict[str, str] = {}
    for b in bibs:
        for key, _ in entries(b):
            first_seen.setdefault(key, b.stem)

    labels = load_labels()
    has_history = len(bibs) > 1
    papers = []
    for key, bib in entries(latest):
        L = labels.get(key, {})
        lab = L.get("labels", {})
        url = get_field(bib, "url")
        month = get_field(bib, "month").strip().lower()[:3]
        papers.append({
            "k": key,
            "t": latex(get_field(bib, "title")),
            "a": authors(get_field(bib, "author") or get_field(bib, "editor")),
            "v": latex(get_field(bib, "booktitle") or get_field(bib, "journal")),
            "y": int(get_field(bib, "year") or 0) or None,
            "mo": MONTHS.get(month),
            "u": url,
            "pdf": (url.rstrip("/") + ".pdf") if "aclanthology.org" in url else "",
            "doi": get_field(bib, "doi"),
            "ab": latex(get_field(bib, "abstract")),
            "bib": bib,
            "task": lab.get("task"),
            "role": lab.get("centrality"),
            "mod": lab.get("modality"),
            "c": lab.get("contributions", []),
            "rv": bool(L.get("review")),
            "new": has_history and first_seen.get(key) == latest.stem,
        })
    papers.sort(key=lambda p: (-(p["y"] or 0), -(p["mo"] or 0), p["t"].lower()))

    meta = {
        "month": latest.stem,
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
        "count": len(papers),
        "labelled": sum(1 for p in papers if p["task"]),
        "names": {"task": TASK_NAMES, "role": ROLE_NAMES, "c": CONTRIB_NAMES,
                  "mod": MODALITY_NAMES},
    }
    return meta, papers


# ---------------------------------------------------------------- README

def md_escape(s: str) -> str:
    return re.sub(r"([\[\]*_`<>|])", r"\\\1", s)


def short_authors(a: list[str]) -> str:
    if not a:
        return ""
    if len(a) <= 3:
        return ", ".join(a)
    return f"{a[0]} et al."


def line(p: dict, names: dict) -> str:
    venue = f"*{md_escape(p['v'])}*" if p["v"] else ""
    tags = " ".join(f"`{names['c'][c]}`" for c in p["c"] if c in names["c"])
    who = md_escape(short_authors(p["a"]))
    bits = [f"[{md_escape(p['t'])}]({p['u']})" if p["u"] else md_escape(p["t"])]
    bits.append(", ".join(x for x in [who, venue, str(p["y"] or "")] if x))
    if tags:
        bits.append(tags)
    return "- " + ". ".join(bits[:2]) + (f" {bits[2]}" if len(bits) > 2 else "")


def readme_section(meta: dict, papers: list[dict]) -> str:
    names = meta["names"]
    shown = [p for p in papers if p["role"] != "passing"]
    by_task = defaultdict(list)
    for p in shown:
        by_task[p["task"] or "other"].append(p)
    roles = Counter(p["role"] for p in shown if p["role"])
    years = [p["y"] for p in shown if p["y"]]

    out = [START, "",
           f"**{len(shown)} papers** from the ACL Anthology, {min(years)} to {max(years)}. "
           f"Updated {meta['month']}. "
           f"[Search them all on the website]({SITE_URL}).", "",
           "| Role of Bangla | Papers |", "| --- | ---: |"]
    for r in ["primary", "multilingual_few", "multilingual_many"]:
        out.append(f"| {names['role'][r]} | {roles.get(r, 0)} |")
    out.append("")

    new = [p for p in shown if p["new"]]
    if new:
        out += [f"### New this month ({len(new)})", ""]
        out += [line(p, names) for p in new] + [""]

    out += ["### Papers by task", ""]
    order = sorted(by_task, key=lambda t: (t == "other", -len(by_task[t])))
    for t in order:
        ps = by_task[t]
        out += ["<details>",
                f"<summary><b>{names['task'].get(t, t)}</b> ({len(ps)})</summary>", ""]
        out += [line(p, names) for p in ps]
        out += ["", "</details>", ""]
    out += ["Task and contribution labels come from decision models and can be wrong. "
            "Papers that only mention Bangla in passing are left out here but are on the website.",
            "", END]
    return "\n".join(out)


def write_readme(section: str) -> None:
    text = README.read_text(encoding="utf-8") if README.exists() else ""
    if START in text and END in text:
        text = text[: text.index(START)] + section + text[text.index(END) + len(END):]
    else:
        text = (text.rstrip() + "\n\n" if text else "# **Awesome** - Bangla NLP Papers\n\n") + section + "\n"
    README.write_text(text, encoding="utf-8")


def main() -> int:
    meta, papers = build()
    SITE.mkdir(exist_ok=True)
    (SITE / "papers.json").write_text(
        json.dumps({"meta": meta, "papers": papers}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8")
    write_readme(readme_section(meta, papers))
    print(f"{meta['month']}: {meta['count']} papers ({meta['labelled']} labelled), "
          f"{sum(p['new'] for p in papers)} new")
    print("Wrote site/papers.json and README.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
