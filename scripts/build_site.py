#!/usr/bin/env python3
"""Build the website data and the README paper list.

Reads bibtex/papers.bib (every paper with its BibTeX), bibtex/new/*.bib (the
month each paper first appeared) and results/merged.json (labels), then writes:

    site/papers.json      everything the search site needs (built, not committed)
    README.md             the parts between the PAPERS and BADGES markers
    assets/hero-*.svg     the papers-per-year chart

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
NEW_SHOWN = 30  # the README lists at most this many new papers; the website has the rest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from people import canonical  # noqa: E402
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
SOURCE_NAMES = {
    "acl": "ACL Anthology",
    "other": "Other venues and arXiv",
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
    f = RESULTS / "merged.json"
    if not f.exists():
        return {}
    return {r["key"]: r for r in json.loads(f.read_text(encoding="utf-8"))}


EXTRA_LINK_LABELS = {
    "arxiv": "arXiv",
    "dataset": "Dataset",
    "code": "Code",
    "pdf": "PDF",
    "page": "Website",
}


def load_extra_links() -> dict[str, dict[str, str]]:
    """Curated alternate/open-access links keyed by BibTeX key."""
    f = BIB_DIR / "extra_links.json"
    if not f.exists():
        return {}
    return json.loads(f.read_text(encoding="utf-8"))


def load_json(name: str, default):
    """A curated or collected file in bibtex/, or the default when it is not there."""
    f = BIB_DIR / name
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else default


def fold_versions(papers: list[dict], versions: dict[str, str]) -> list[dict]:
    """A preprint and its published version are one paper: keep the published entry, link the other."""
    by = {p["k"]: p for p in papers}
    out = []
    for p in papers:
        main = by.get(versions.get(p["k"], ""))
        if not main:
            out.append(p)
            continue
        main.setdefault("also", []).append({"k": p["k"], "t": p["t"], "v": p["v"], "y": p["y"], "u": p["u"]})
        if not main["a"]:
            main["a"] = p["a"]
        if ARXIV.search(p["pdf"] or p["u"] or "") and not main["pdf"]:
            main["pdf"] = p["pdf"]
    return out


def add_citations(papers, versions, openalex, extra) -> None:
    """p["refs"]: papers in this list that p cites. p["cited"]: how many cite it. p["n"]: all citations."""
    have = {p["k"] for p in papers}
    year = {p["k"]: p["y"] or 0 for p in papers}
    to = lambda k: versions.get(k, k)
    refs = defaultdict(set)
    for src in (extra, {k: v.get("refs", []) for k, v in openalex.items()}):
        for k, rs in src.items():
            for r in rs:
                a, b = to(k), to(r)
                # A citation cannot point well into the future; such links are matching errors.
                if a != b and a in have and b in have and year[b] <= year[a] + 1:
                    refs[a].add(b)
    cited = Counter(b for rs in refs.values() for b in rs)
    for p in papers:
        p["refs"] = sorted(refs[p["k"]])
        p["cited"] = cited[p["k"]]
        p["n"] = max([openalex.get(k, {}).get("n", 0) for k in [p["k"], *(x["k"] for x in p.get("also", []))]])
        if not p["pdf"] and openalex.get(p["k"], {}).get("pdf", "").startswith("https://"):
            p["pdf"] = openalex[p["k"]]["pdf"]


def build() -> tuple[dict, list[dict]]:
    latest = BIB_DIR / "papers.bib"
    if not latest.exists():
        sys.exit("No bibtex/papers.bib found. Run scripts/process.py first.")
    meta_file = BIB_DIR / "meta.json"
    updated = (json.loads(meta_file.read_text(encoding="utf-8")).get("updated")
             if meta_file.exists() else dt.date.today().strftime("%Y-%m"))

    first_seen: dict[str, str] = {}
    new_files = sorted((BIB_DIR / "new").glob("*.bib"))
    for b in new_files:
        for key, _ in entries(b):
            first_seen.setdefault(key, b.stem)

    labels = load_labels()
    extra_links = load_extra_links()
    # Author names: the source's own, then extra_authors.json (curated), then OpenAlex.
    extra_authors = load_json("extra_authors.json", {})
    openalex = load_json("openalex.json", {}).get("papers", {})
    versions = load_json("versions.json", {})        # {preprint key: key of the published version}
    # The first month holds the whole back catalogue, so nothing is "new" until a second month exists.
    has_history = len(new_files) > 1
    papers = []
    for key, bib in entries(latest):
        names = extra_authors.get(key) or openalex.get(key, {}).get("a")
        if names and not get_field(bib, "author") and not get_field(bib, "editor"):
            head, rest = bib.split("\n", 1)
            bib = f"{head}\n    author = {{{' and '.join(names)}}},\n{rest}"
        L = labels.get(key, {})
        lab = L.get("labels", {})
        url = get_field(bib, "url")
        month = get_field(bib, "month").strip().lower()[:3]
        paper = {
            "k": key,
            "t": latex(get_field(bib, "title")),
            "a": authors(get_field(bib, "author") or get_field(bib, "editor")),
            "v": latex(get_field(bib, "booktitle") or get_field(bib, "journal")),
            "y": int(get_field(bib, "year") or 0) or None,
            "mo": MONTHS.get(month),
            "u": url,
            "pdf": get_field(bib, "pdf") or ((url.rstrip("/") + ".pdf") if "aclanthology.org" in url else ""),
            "or": get_field(bib, "openreview"),
            "src": "acl" if "aclanthology.org" in url else "other",
            "doi": get_field(bib, "doi"),
            "ab": latex(get_field(bib, "abstract")),
            "bib": bib,
            "task": lab.get("task"),
            "role": lab.get("centrality"),
            "mod": lab.get("modality"),
            "c": lab.get("contributions", []),
            "rv": bool(L.get("review")),
            "new": has_history and first_seen.get(key) == updated,
        }
        if key in extra_links:
            paper["extra"] = extra_links[key]
            # An open arXiv copy is a better PDF button than a paywalled publisher file.
            if "arxiv" in extra_links[key]:
                paper["pdf"] = extra_links[key]["arxiv"].replace("/abs/", "/pdf/")
        papers.append(paper)
    papers = fold_versions(papers, versions)
    add_citations(papers, versions, openalex, load_json("extra_citations.json", {}))
    show = canonical([p["a"] for p in papers])
    for p in papers:
        p["a"] = list(dict.fromkeys(show[n] for n in p["a"]))
    papers.sort(key=lambda p: (-(p["y"] or 0), -(p["mo"] or 0), p["t"].lower()))

    meta = {
        "month": updated,
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
        "count": len(papers),
        "labelled": sum(1 for p in papers if p["task"]),
        "names": {"task": TASK_NAMES, "role": ROLE_NAMES, "c": CONTRIB_NAMES,
                  "mod": MODALITY_NAMES, "src": SOURCE_NAMES},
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
    extra = " · ".join(
        f"[{EXTRA_LINK_LABELS.get(k, k.title())}]({v})"
        for k, v in (p.get("extra") or {}).items()
    )
    out = "- " + ". ".join(bits[:2]) + (f" {bits[2]}" if len(bits) > 2 else "")
    return f"{out} · {extra}" if extra else out


def readme_section(meta: dict, papers: list[dict]) -> str:
    names = meta["names"]
    shown = [p for p in papers if p["role"] != "passing"]
    by_task = defaultdict(list)
    for p in shown:
        by_task[p["task"] or "other"].append(p)
    roles = Counter(p["role"] for p in shown if p["role"])
    years = [p["y"] for p in shown if p["y"]]

    contribs = Counter(c for p in shown for c in p["c"])
    order = sorted(by_task, key=lambda t: (t == "other", -len(by_task[t])))

    out = [START, "", "## At a glance", "",
           f"**{len(shown)} papers** from {min(years)} to {max(years)}"
           + (f": {sum(p['src'] == 'acl' for p in shown)} from the ACL Anthology and "
              f"{sum(p['src'] != 'acl' for p in shown)} from other venues and arXiv, found through OpenReview. "
              if any(p['src'] != 'acl' for p in shown) else ". ")
           + f"Last refreshed {meta['month']}. "
           f"The [website]({SITE_URL}) searches all of them, including abstracts.", "",
           "<table>", "<tr>", '<td valign="top">', "",
           "| Role of Bangla | Papers |", "| :-- | --: |"]
    for r in ["primary", "multilingual_few", "multilingual_many"]:
        out.append(f"| {names['role'][r]} | {roles.get(r, 0)} |")
    out += ["", "</td>", '<td valign="top">', "", "| Largest tasks | Papers |", "| :-- | --: |"]
    for t in [t for t in order if t != "other"][:5]:
        out.append(f"| {names['task'].get(t, t)} | {len(by_task[t])} |")
    out += ["", "</td>", '<td valign="top">', "", "| Contribution | Papers |", "| :-- | --: |"]
    for c in ["dataset", "shared_task", "tool", "survey"]:
        out.append(f"| {names['c'][c]} | {contribs.get(c, 0)} |")
    out += ["", "</td>", "</tr>", "</table>", ""]

    new = [p for p in shown if p["new"]]
    if new:
        out += [f"## New this month ({len(new)})", ""]
        out += [line(p, names) for p in new[:NEW_SHOWN]]
        if len(new) > NEW_SHOWN:
            out.append(f"- …and {len(new) - NEW_SHOWN} more. [See them all on the website]({SITE_URL}).")
        out.append("")

    out += ["## Papers by task", "",
            "Each task opens to its papers, newest first. Tags mark what a paper contributes.", ""]
    for t in order:
        ps = by_task[t]
        out += ["<details>",
                f"<summary><b>{names['task'].get(t, t)}</b> ({len(ps)})</summary>", ""]
        out += [line(p, names) for p in ps]
        out += ["", "</details>", ""]
    out += ["> [!NOTE]",
            "> Task and contribution labels come from decision models and can be wrong. "
            "Papers that only mention Bangla in passing are left out here but are on the website.",
            "", END]
    return "\n".join(out)


def replace_block(text: str, name: str, content: str) -> str:
    start, end = f"<!-- {name}:START -->", f"<!-- {name}:END -->"
    if start not in text or end not in text:
        return text
    return text[: text.index(start)] + start + content + end + text[text.index(end) + len(end):]


def write_readme(section: str, badges: str) -> None:
    text = README.read_text(encoding="utf-8") if README.exists() else ""
    if START in text and END in text:
        text = text[: text.index(START)] + section + text[text.index(END) + len(END):]
    else:
        text = (text.rstrip() + "\n\n" if text else "# **Awesome** - Bangla NLP Papers\n\n") + section + "\n"
    text = replace_block(text, "BADGES", badges)
    README.write_text(text, encoding="utf-8")


def badges(meta: dict, papers: list[dict]) -> str:
    n = sum(p["role"] != "passing" for p in papers)
    repo = "sakhadib/Awesome-Bangla-NLP-Papers"
    items = [
        ("Awesome", "https://awesome.re/badge.svg", "https://awesome.re"),
        (f"{n} papers", f"https://img.shields.io/badge/papers-{n}-3D33E0?style=flat-square",
         SITE_URL),
        (f"Updated {meta['month']}",
         f"https://img.shields.io/badge/updated-{meta['month'].replace('-', '--')}-E0306E?style=flat-square",
         f"https://github.com/{repo}/actions/workflows/update.yml"),
        ("Search the website", "https://img.shields.io/badge/search-website-11142B?style=flat-square",
         SITE_URL),
        ("GitHub stars", f"https://img.shields.io/github/stars/{repo}?style=flat-square&color=3D33E0",
         f"https://github.com/{repo}/stargazers"),
    ]
    return "\n" + "\n".join(f'  <a href="{u}"><img alt="{a}" src="{img}"></a>' for a, img, u in items) + "\n"


def draw_hero_bars(papers: list[dict]) -> None:
    """Redraw the bar chart inside assets/hero-*.svg from this month's papers."""
    spec_file = ROOT / "assets" / "digits.json"
    if not spec_file.exists():
        return
    spec = json.loads(spec_file.read_text(encoding="utf-8"))
    c, glyphs = spec["chart"], spec["glyphs"]
    counts = Counter(p["y"] for p in papers if p["y"] and p["role"] != "passing")
    if not counts:
        return
    lo, hi = min(counts), max(counts)
    years = list(range(lo, hi + 1))
    peak = max(counts.values())
    gap = 3
    bw = (c["x1"] - c["x0"] - gap * (len(years) - 1)) / len(years)
    height = c["base"] - c["top"]

    def label(year: int, x: float, anchor: str, fill: str) -> str:
        s = str(year)
        w = sum(glyphs[d]["w"] for d in s)
        x -= {"start": 0, "middle": w / 2, "end": w}[anchor]
        out = []
        for d in s:
            out.append(f'<path transform="translate({x:.1f} {c["label_y"]})" d="{glyphs[d]["d"]}"/>')
            x += glyphs[d]["w"]
        return f'<g fill="{fill}">' + "".join(out) + "</g>"

    for name, t in spec["themes"].items():
        f = ROOT / "assets" / f"hero-{name}.svg"
        if not f.exists():
            continue
        g = []
        for i, y in enumerate(years):
            n = counts.get(y, 0)
            h = max(2.0, n / peak * height) if n else 0
            x = c["x0"] + i * (bw + gap)
            fill = t["halud"] if y == hi else t["bar"]
            if h:
                g.append(f'<rect x="{x:.1f}" y="{c["base"] - h:.1f}" width="{bw:.1f}" height="{h:.1f}" rx="1.5" fill="{fill}"/>')
        g.append(f'<path d="M{c["x0"]} {c["base"] + 0.5}H{c["x1"]}" stroke="{t["ink"]}" stroke-width="1"/>')
        g.append(label(lo, c["x0"], "start", t["muted"]))
        g.append(label(hi, c["x1"], "end", t["muted"]))
        for y in years:
            if y % 10 == 0 and y - lo > 3 and hi - y > 3:
                i = y - lo
                g.append(label(y, c["x0"] + i * (bw + gap) + bw / 2, "middle", t["muted"]))
        f.write_text(replace_block(f.read_text(encoding="utf-8"), "BARS", "".join(g)), encoding="utf-8")


# ---------------------------------------------------------------- datasets and models

ARXIV = re.compile(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})")
RES_SHOWN = 12  # per task in the README; the website lists everything


def compact_number(n: int) -> str:
    for div, unit in ((1_000_000, "M"), (1_000, "k")):
        if n >= div:
            v = n / div
            return f"{v:.1f}".rstrip("0").rstrip(".") + unit
    return str(n)


def build_resources(papers: list[dict]) -> dict:
    """site/datasets.json and site/models.json, with links to papers in the list by arXiv id."""
    by_arxiv = {}
    for p in papers:
        for u in (p["u"], p.get("pdf", ""), *(p.get("extra") or {}).values()):
            m = ARXIV.search(u or "")
            if m:
                by_arxiv[m.group(1)] = {"k": p["k"], "t": p["t"]}
    out = {}
    for name in ("datasets", "models"):
        f = ROOT / "resources" / f"{name}.json"
        rows = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
        for r in rows:
            r["papers"] = [by_arxiv[a] for a in r.get("arxiv", []) if a in by_arxiv]
            r["desc"] = " ".join((r.get("desc") or "").split())
        rows.sort(key=lambda r: (-r["downloads"], r["id"].lower()))
        out[name] = rows
        (SITE / f"{name}.json").write_text(json.dumps(
            {"meta": {"count": len(rows), "names": {"task": TASK_NAMES, "role": ROLE_NAMES,
                                                     "mod": MODALITY_NAMES}},
             "items": rows}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return out


def write_status(meta: dict, papers: list[dict], res: dict) -> None:
    """site/status.json: what the footer's status strip shows."""
    meta_file = BIB_DIR / "meta.json"
    m = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {}
    status = {
        "refreshed": m.get("refreshed") or f"{meta['month']}-01",
        "papers": sum(p["role"] != "passing" for p in papers),
        "datasets": len(res.get("datasets", [])),
        "models": len(res.get("models", [])),
    }
    (SITE / "status.json").write_text(json.dumps(status), encoding="utf-8")


def resources_section(res: dict) -> str:
    out = []
    for name, label, page in (("datasets", "Datasets", "datasets.html"), ("models", "Models", "models.html")):
        everything = res.get(name, [])
        if not everything:
            continue
        roles = Counter(r["role"] for r in everything)
        # Broadly multilingual repos would top every list by downloads, so the
        # README lists Bangla-focused ones; the website has the rest.
        rows = [r for r in everything if r["role"] != "multilingual_many"]
        tasks = defaultdict(list)
        for r in rows:
            tasks[r["task"]].append(r)
        order = sorted(tasks, key=lambda t: (t == "other", -len(tasks[t])))
        out += ["", f"## {label}", "",
                f"**{len(everything)} {name}** on Hugging Face that cover Bangla, with copies and quantized "
                f"versions folded together. The lists below show the {len(rows)} that focus on Bangla, most "
                f"downloaded first. [Browse all of them on the website]({SITE_URL}{page}).", "",
                "| Role of Bangla | " + label + " |", "| :-- | --: |"]
        for k in ["primary", "multilingual_few", "multilingual_many"]:
            out.append(f"| {ROLE_NAMES[k]} | {roles.get(k, 0)} |")
        out.append("")
        for t in order:
            rs = tasks[t]
            out += ["<details>", f"<summary><b>{TASK_NAMES.get(t, t)}</b> ({len(rs)})</summary>", ""]
            for r in rs[:RES_SHOWN]:
                d = " ".join((r["desc"] or "").split()).lstrip("-• ")
                desc = md_escape(d[:110] + ("…" if len(d) > 110 else "")) if d else ""
                stats = f"{compact_number(r['downloads'])} downloads"
                out.append(f"- [{md_escape(r['id'])}]({r['url']}). {stats}." + (f" {desc}" if desc else ""))
            if len(rs) > RES_SHOWN:
                out.append(f"- [See all {len(rs)} on the website]({SITE_URL}{page})")
            out += ["", "</details>", ""]
    if out:
        out += ["> [!NOTE]", "> Lists are sorted by downloads. Tasks and the role of Bangla are judged by "
                "decision models from each repository's card and can be wrong.", ""]
    return "\n" + "\n".join(out) if out else "\n"


def stamp_version() -> None:
    """On deploy, give scripts, styles and data a fresh ?v= so browsers never mix old and new copies."""
    import os
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    v = (os.environ.get("GITHUB_SHA") or dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S"))[:10]
    for page in SITE.glob("*.html"):
        html = page.read_text(encoding="utf-8")
        html = re.sub(r'((?:href|src)="(?:style\.css|common\.js|app\.js|resources\.js|stats\.js))(?:\?v=[^"]*)?"',
                      rf'\1?v={v}"', html)
        page.write_text(html, encoding="utf-8")


def main() -> int:
    stamp_version()
    meta, papers = build()
    SITE.mkdir(exist_ok=True)
    (SITE / "papers.json").write_text(
        json.dumps({"meta": meta, "papers": papers}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8")
    res = build_resources(papers)
    write_status(meta, papers, res)
    write_readme(readme_section(meta, papers), badges(meta, papers))
    text = README.read_text(encoding="utf-8")
    README.write_text(replace_block(text, "RESOURCES", resources_section(res)), encoding="utf-8")
    draw_hero_bars(papers)
    print(f"{meta['month']}: {meta['count']} papers ({meta['labelled']} labelled), "
          f"{sum(p['new'] for p in papers)} new")
    print("Wrote site/papers.json, README.md and the hero chart")
    return 0


if __name__ == "__main__":
    sys.exit(main())
