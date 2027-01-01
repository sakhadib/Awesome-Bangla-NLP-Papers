#!/usr/bin/env python3
"""Build the page of every paper, person and topic, the people map, the feeds and the sitemap.

Runs after build_site.py and reads only what that wrote (site/papers.json, datasets.json, models.json),
with the header and footer taken from site/index.html. Nothing it writes is committed.

    python3 scripts/build_pages.py
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import quote, unquote

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_site import BIB_DIR, CONTRIB_NAMES, ROLE_NAMES, SITE, SITE_URL, TASK_NAMES  # noqa: E402
import cards  # noqa: E402
import orcid_view as ov  # noqa: E402
import seo  # noqa: E402
from author_identity import author_ids, labels  # noqa: E402
from seo import clip, place, trail  # noqa: E402
from topics import ANGLES, TOPICS  # noqa: E402

REPO = "https://github.com/sakhadib/Awesome-Bangla-NLP-Papers"
PEOPLE_PAGE = "people.html"
esc = lambda s: html.escape(str(s if s is not None else ""), quote=True)
fmt = lambda n: f"{n:,}"
plural = lambda n, one, many=None: f"{fmt(n)} {one if n == 1 else many or one + 's'}"
paper_url = lambda k: f"paper/{k}.html"
person_url = lambda a: f"author/{quote(a)}.html"


# ------------------------------------------------------------------ the shared page

class Shell:
    def __init__(self):
        src = (SITE / "index.html").read_text(encoding="utf-8")
        self.head = src[: src.index('<section class="hero"')]
        self.foot = src[src.index('<footer class="site-footer">'):]
        self.mark = re.search(r'<svg class="hero-mark".*?</svg>', src, re.S).group(0)
        self.cards: list[dict] = []
        self.v = (re.search(r"style\.css\?v=([\w.-]+)", src) or [None, "dev"])[1]

    def page(self, path: str, title: str, desc: str, hero: str, main: str, current: str = "",
             script: str = "", index: bool = True, og: str = "", card: dict | None = None, kind: str = "website",
             tags: list | None = None, ld: list | None = None) -> str:
        up = "../" * path.count("/")
        og = og or title.split(" | ")[0]
        img = "cards/" + (path if up else "page/" + path)[:-5] + ".png"
        self.cards.append({"title": og, "foot": "awesomebanglanlp.org", **(card or {"sub": desc.split(". ")[0].rstrip(".") + "."}),
                           "out": str(SITE / unquote(img))})
        head = seo.put(self.head, seo.block(SITE_URL, path, title, desc, og=og, card=img, kind=kind, tags=tags, ld=ld, index=index))
        head = head.replace(' aria-current="page"', "").replace("Skip to results", "Skip to content")
        if current:
            head = head.replace(f'<a href="{current}">', f'<a href="{current}" aria-current="page">', 1)
        foot = re.sub(r'\s*<script src="app\.js[^"]*" defer></script>',
                      f'\n<script src="{script}?v={self.v}" defer></script>' if script else "", self.foot)
        body = f'{head}{hero}\n</header>\n{main}\n{foot}'
        if up:
            body = re.sub(r'((?:href|src)=")(?!https?:|#|data:|mailto:|\.\./|/)', rf"\1{up}", body)
        out = SITE / unquote(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(body, encoding="utf-8")
        return path


def hero(crumbs: list[tuple[str, str]], title: str, under: str = "", extra: str = "", cls: str = "", mark: str = "") -> str:
    trail = '<span aria-hidden="true">/</span>'.join(f'<a href="{u}">{esc(n)}</a>' for n, u in crumbs)
    return (f'<section class="hero pg-hero {cls}" aria-labelledby="hero-title"><div class="hero-in">{mark}'
            + (f'<nav class="crumbs" aria-label="Breadcrumb">{trail}</nav>' if trail else "")
            + f'<h1 class="hero-title" id="hero-title">{title}</h1>{under}{extra}</div></section>')


# ------------------------------------------------------------------ small pieces

def who(p: dict, n: int = 3) -> str:
    a = p["a"]
    return ", ".join(a[:n]) + (f" and {len(a) - n} more" if len(a) > n else "")


def mini(p: dict, show_year: bool = True) -> str:
    where = place(p) if show_year else p["v"]
    c = f'<span class="mini-c">cited by {p["cited"]} here</span>' if p["cited"] else ""
    return (f'<li class="mini"><a class="mini-t" href="{paper_url(p["k"])}">{esc(p["t"])}</a>'
            f'<span class="mini-m">{esc(who(p))}</span><span class="mini-m">{esc(where)} {c}</span></li>')


def minis(ps: list[dict], first: int = 0, label: str = "papers") -> str:
    if first and len(ps) > first + 2:
        return (f'<ul class="minis">{"".join(map(mini, ps[:first]))}</ul><details class="rest"><summary>Show '
                f'{len(ps) - first} more {label}</summary><ul class="minis">{"".join(map(mini, ps[first:]))}</ul></details>')
    return f'<ul class="minis">{"".join(map(mini, ps))}</ul>'


def sec(title: str, body: str, note: str = "", id_: str = "") -> str:
    return (f'<section class="pg-sec"{f" id={id_!r}" if id_ else ""}><h2>{title}</h2>'
            + (f'<p class="pg-note">{note}</p>' if note else "") + body + "</section>")


def year_bars(c: Counter, lo: int, hi: int, what: str) -> str:
    top = max(c.values(), default=1)
    bars = "".join(f'<i style="height:{max(4, round(100 * c[y] / top)) if c[y] else 0}%" title="{y}: {plural(c[y], "paper")}"></i>'
                   for y in range(lo, hi + 1))
    return (f'<div class="pg-years" role="img" aria-label="{esc(what)}, {lo} to {hi}"><div class="pg-bars">{bars}</div>'
            f'<div class="pg-axis"><span>{lo}</span><span>{hi}</span></div></div>')


def hbars(rows: list[tuple[str, int, str]]) -> str:
    top = max((n for _, n, _ in rows), default=1)
    return '<ul class="hbars">' + "".join(
        f'<li><a href="{esc(u)}"><span class="hb-l">{esc(l)}</span><span class="hb-n">{fmt(n)}</span>'
        f'<span class="hb-t"><i style="width:{100 * n / top:.0f}%"></i></span></a></li>' for l, n, u in rows) + "</ul>"


def res_list(rs: list[dict]) -> str:
    return '<ul class="minis">' + "".join(
        f'<li class="mini"><a class="mini-t is-res" href="{esc(r["url"])}">{esc(r["id"])}</a>'
        f'<span class="mini-m">{fmt(r["downloads"])} downloads{", " + esc(r["license"]) if r.get("license") else ""}</span>'
        + (f'<span class="mini-m">{esc(r["desc"][:150])}{"…" if len(r["desc"]) > 150 else ""}</span>' if r.get("desc") else "")
        + "</li>" for r in rs) + "</ul>"


def fix_url(kind: str, name: str, page: str) -> str:
    return (f"{REPO}/issues/new?template=fix-entry.yml&title={quote(f'Fix: {name[:90]}')}&page={quote(SITE_URL + page)}")


# ------------------------------------------------------------------ related papers

def related(P: list[dict], n: int = 5) -> dict[str, list[str]]:
    """Nearest papers by words in title and abstract, helped by shared references."""
    stop = set("the a an of and for in on to with is are was were we our this that these those by from as at be it its "
               "or not can has have which using use used based approach paper propose proposed present results result "
               "bangla bengali language languages show model models data dataset task tasks method methods study".split())
    docs = []
    for p in P:
        w = lambda s: [x for x in re.findall(r"[a-z][a-z0-9\-]{2,}", s.lower()) if x not in stop]
        t, ab = w(p["t"]), w(p["ab"] or "")
        c = Counter(ab)
        for x in t:
            c[x] += 3
        for a, b in zip(t, t[1:]):
            c[a + " " + b] += 2
        docs.append(c)
    df = Counter(x for d in docs for x in d)
    vocab = {x: i for i, x in enumerate(sorted(x for x, c in df.items() if 2 <= c <= 0.25 * len(P)))}
    X = np.zeros((len(P), len(vocab)), np.float32)
    for i, d in enumerate(docs):
        for x, c in d.items():
            if x in vocab:
                X[i, vocab[x]] = (1 + np.log(c)) * np.log(len(P) / df[x])
    X /= np.maximum(np.linalg.norm(X, axis=1, keepdims=True), 1e-6)
    pos = {p["k"]: i for i, p in enumerate(P)}
    out = {}
    refs = [set(p["refs"]) for p in P]
    for s in range(0, len(P), 256):
        S = X[s:s + 256] @ X.T
        for j, row in enumerate(S):
            i = s + j
            row[i] = -1
            cand = set(np.argpartition(-row, 40)[:40]) | {pos[r] for r in refs[i]}
            sc = lambda c: row[c] + (0.35 * len(refs[i] & refs[c]) / np.sqrt(len(refs[i]) * len(refs[c])) if refs[i] and refs[c] else 0) \
                + (0.05 if P[c]["task"] == P[i]["task"] else 0)
            linked = refs[i] | {P[c]["k"] for c in cand if P[i]["k"] in refs[c]}
            best = sorted((c for c in cand if P[c]["k"] not in linked and c != i), key=sc, reverse=True)[:n]
            out[P[i]["k"]] = [P[c]["k"] for c in best if sc(c) > 0.12]
    return out


# ------------------------------------------------------------------ pages

def paper_pages(sh: Shell, P, by, cited_by, rel, res_of) -> list[str]:
    done = []
    for p in P:
        path = paper_url(p["k"])
        task = p["task"] if p["task"] in TOPICS else None
        crumbs = [("Papers", "index.html")] + ([(TOPICS[task][0], f"topic/{task}.html")] if task else [])
        au = ", ".join(f'<a href="{person_url(i)}">{esc(a)}</a>' for i, a in zip(author_ids(p), p["a"]))
        where = place(p)
        x = p.get("extra", {})
        btn = []
        if p["pdf"]:
            btn.append(f'<a class="hb hb-solid" href="{esc(p["pdf"])}">Read the PDF</a>')
        if p["u"]:
            btn.append(f'<a class="hb{"" if p["pdf"] else " hb-solid"}" href="{esc(p["u"])}">{"Anthology page" if p["src"] == "acl" else "Paper page"}</a>')
        for lab, u in (("arXiv", x.get("arxiv")), ("Dataset", x.get("dataset")), ("Code", x.get("code")), ("Website", x.get("page")),
                       ("OpenReview", p["or"] if p["or"] != p["u"] else "")):
            if u:
                btn.append(f'<a class="hb" href="{esc(u)}">{lab}</a>')
        btn.append(f'<button type="button" class="hb" data-save="{esc(p["k"])}">Save to my list</button>')
        h = hero(crumbs, esc(p["t"]), (f'<p class="pg-authors">{au}</p>' if au else "") + f'<p class="pg-where">{esc(where)}</p>' if not p["y"] else (f'<p class="pg-authors">{au}</p>' if au else "") + f'<p class="pg-where">{esc(where)} <a href="year/{p["y"]}.html">All papers of {p["y"]}</a></p>',
                 f'<div class="hbs">{"".join(btn)}</div>', "is-paper")

        left = sec("Abstract", f'<p class="pg-abs">{esc(p["ab"])}</p>' if p["ab"] else '<p class="pg-note">No abstract is available for this paper.</p>')
        cb = sorted((by[k] for k in cited_by[p["k"]]), key=lambda q: (-(q["y"] or 0), -q["cited"]))
        if cb:
            left += sec("Cited by", minis(cb, 6), f"{plural(len(cb), 'paper')} in this list {'cites' if len(cb) == 1 else 'cite'} it.", "cited-by")
        rf = sorted((by[k] for k in p["refs"]), key=lambda q: -q["cited"])
        if rf:
            left += sec("Builds on", minis(rf, 6), f"Bangla NLP papers it cites, most cited first.", "builds-on")
        if rel.get(p["k"]):
            left += sec("Related papers", minis([by[k] for k in rel[p["k"]]]), "Closest in topic, and not linked by a citation above.")

        facts = []
        if task:
            facts.append(("Topic", f'<a href="topic/{task}.html">{esc(TOPICS[task][0])}</a>'))
        if p["c"]:
            facts.append(("Contributes", ", ".join(esc(CONTRIB_NAMES[c].lower()) for c in p["c"] if c in CONTRIB_NAMES)))
        if p["role"]:
            facts.append(("Bangla is", esc({"primary": "the main language", "multilingual_few": "one of a few languages",
                                            "multilingual_many": "one of many languages", "passing": "mentioned in passing"}[p["role"]])))
        facts.append(("Cited here", plural(p["cited"], "time") if p["cited"] else "not yet"))
        if p["n"]:
            facts.append(("Cited anywhere", f'{plural(p["n"], "time")} <small>OpenAlex</small>'))
        if p["doi"]:
            facts.append(("DOI", f'<a href="https://doi.org/{esc(p["doi"])}">{esc(p["doi"])}</a>'))
        side = '<dl class="facts">' + "".join(f"<div><dt>{a}</dt><dd>{b}</dd></div>" for a, b in facts) + "</dl>"
        if p.get("also"):
            side += '<h2>Also available as</h2><ul class="side-l">' + "".join(
                f'<li><a href="{esc(q["u"])}">{esc(q["v"] or "Another version")}, {q["y"]}</a>{"<br><small>" + esc(q["t"]) + "</small>" if q["t"] != p["t"] else ""}</li>' for q in p["also"]) + "</ul>"
        rs = res_of.get(p["k"], [])
        if rs:
            side += '<h2>On Hugging Face</h2><ul class="side-l">' + "".join(
                f'<li><a href="{esc(r["url"])}">{esc(r["id"])}</a><br><small>{kind}, {fmt(r["downloads"])} downloads</small></li>' for kind, r in rs[:8]) + "</ul>"
        side += (f'<h2>Cite this paper</h2><pre class="bib" id="bib" tabindex="0">{esc(strip_abstract(p["bib"]))}</pre>'
                 f'<button type="button" class="btn" data-copy="#bib">Copy BibTeX</button>'
                 f'<p class="pg-fix">Something wrong or missing? <a href="{esc(fix_url("paper", p["t"], path))}">Fix this page</a></p>')
        url = SITE_URL + path
        work = {"@type": "ScholarlyArticle", "@id": url, "url": url, "headline": clip(p["t"], 110), "name": p["t"],
                "author": [{"@type": "Person", "name": a, "url": SITE_URL + person_url(i)} for i, a in zip(author_ids(p), p["a"])],
                "sameAs": [u for u in dict.fromkeys((p["u"], p["or"], p["doi"] and "https://doi.org/" + p["doi"])) if u], "inLanguage": "en",
                "about": ["Bangla", "Bengali", "Natural language processing"] + ([TOPICS[task][0]] if task else [])}
        if p["y"]:
            work["datePublished"] = f'{p["y"]}-{p["mo"]:02d}' if p["mo"] else str(p["y"])
        if p["v"]:
            work["isPartOf"] = {"@type": "CreativeWork", "name": p["v"]}
        if p["ab"]:
            work["abstract"] = p["ab"]
        journal = p["bib"].lstrip().lower().startswith("@article")
        tags = [("citation_title", p["t"]), *(("citation_author", a) for a in p["a"]), ("citation_publication_date", f'{p["y"]}/{p["mo"]}' if p["y"] and p["mo"] else str(p["y"] or "")),
                ("citation_journal_title" if journal else "citation_conference_title", p["v"]), ("citation_doi", p["doi"]),
                ("citation_pdf_url", p["pdf"]), ("citation_language", "en")]
        lead = f'{p["a"][0]} et al.' if len(p["a"]) > 2 else " and ".join(p["a"])
        desc = ". ".join(x for x in (", ".join(x for x in (lead, where) if x), p["ab"] or "See its citations, related Bangla NLP papers and BibTeX") if x)
        sh.page(path, f'{p["t"]} | Awesome Bangla NLP', desc, h,
                f'<main class="pg-main pg-cols" id="results"><div>{left}</div><aside class="pg-side" aria-label="About this paper">{side}</aside></main>',
                "index.html", og=p["t"], card={"sub": who(p), "foot": where}, kind="article", tags=tags, ld=[work, trail(SITE_URL, crumbs + [(p["t"], path)])])
        done.append(path)
        for q in p.get("also", []):      # old addresses keep working
            (SITE / paper_url(q["k"])).write_text(
                f'<!doctype html><meta charset="utf-8"><title>{esc(p["t"])}</title><meta name="robots" content="noindex">'
                f'<link rel="canonical" href="{SITE_URL}{path}"><meta http-equiv="refresh" content="0; url={esc(p["k"])}.html">'
                f'<a href="{esc(p["k"])}.html">{esc(p["t"])}</a>', encoding="utf-8")
    return done


def strip_abstract(bib: str) -> str:
    return re.sub(r"\n\s*abstract\s*=\s*(?:\{.*?\}|\".*?\")\s*,?\s*\n(?=\s*(?:\w+\s*=|\}))", "\n", bib, flags=re.S)


def profile_card_subtitle(profile: dict, summary: str) -> str:
    """Keep the identity visible even when two shared cards have the same name."""
    if profile.get("unresolved"):
        return f"Unresolved name · {summary}"
    if profile.get("orcid"):
        return f'ORCID {profile["orcid"]} · {summary}'
    if profile.get("openalex"):
        return f'OpenAlex {profile["openalex"][0]} · {summary}'
    return summary


def person_summary(a, ps, year):
    ys = Counter(p["y"] for p in ps if p["y"])
    lo, hi = (min(ys), max(ys)) if ys else (year, year)
    first = sum(author_ids(p)[0] == a for p in ps)
    span = f"in {lo}" if lo == hi else f"from {lo} to {hi}"
    bits = [f"{plural(len(ps), 'Bangla NLP paper')} {span}"]
    if first and len(ps) > 1:
        bits.append(f"first author on {first}")
    cited = sum(p["cited"] for p in ps)
    if cited:
        bits.append(f"cited {plural(cited, 'time')} by other papers in this list")
    return ys, lo, hi, bits


def person_hero(a, name, ps, ys, bounds, year, bits, now=""):
    lo, hi = bounds
    if lo < 2005:
        start = 1994
    elif lo < 2015:
        start = 2005
    else:
        start = 2015
    bars = year_bars(ys, min(lo, start), max(year, hi), f"Papers by {name} per year") if len(ps) > 1 else ""
    return hero([("People", PEOPLE_PAGE)], esc(name), (f'<p class="pg-now">{esc(now)}</p>' if now else "") + f'<p class="hero-lede">{", ".join(bits)}.</p>',
                bars
                + f'<div class="hbs"><a class="hb" href="map.html#a={quote(a)}">See connections</a></div>')


def person_papers(ps):
    ps = sorted(ps, key=lambda p: (-(p["y"] or 0), -(p["mo"] or 0), p["t"]))
    top = sorted((p for p in ps if p["cited"] >= 3), key=lambda p: -p["cited"])[:3]
    left = (sec("Most cited here", minis(top)) if len(ps) >= 6 and top else "") + \
        sec("Papers" if len(ps) < 6 or not top else "All papers", minis(ps, 25), "Newest first." if len(ps) > 1 else "")
    return ps, left


def profile_note(profile):
    if profile.get("conflict"):
        return "Conflicting identifiers in OpenAlex; this profile needs review."
    if profile.get("unresolved"):
        return "Multiple ORCIDs exist for this name; these papers could not be assigned reliably."
    if profile.get("name_only") and (profile.get("orcid") or profile.get("openalex")):
        return "Some authorships lack an explicit ORCID and were matched using available metadata; identifiers are supplied by OpenAlex."
    if profile.get("orcid") or profile.get("openalex"):
        return "Identifiers are supplied by OpenAlex and can be wrong."
    return "No matched identifier: this name-based profile may represent more than one person."


def person_sidebar(ps, coauthors, names, profile, name, path, o=None):
    t = Counter(p["task"] for p in ps if p["task"] in TOPICS)
    side = ov.side(o) if o else ""
    if t:
        side += "<h2>Topics</h2>" + hbars([(TOPICS[k][0], n, f"topic/{k}.html") for k, n in t.most_common(6)])
    cs = coauthors.most_common()
    if cs:
        side += "<h2>Co-authors</h2>" + hbars([(names[b], n, person_url(b)) for b, n in cs[:12]])
        if len(cs) > 12:
            side += (f'<details class="rest"><summary>Show {len(cs) - 12} more</summary><p class="side-p">'
                     + ", ".join(f'<a href="{person_url(b)}">{esc(names[b])}</a>' for b, _ in cs[12:]) + "</p></details>")
    identifiers = []
    if o or profile.get("orcid"):
        i = o["orcid"] if o else profile["orcid"]
        label = "ORCID" if o else "ORCID (via OpenAlex)"
        identifiers.append(f'<li>{label}: {ov.a(ov.ORCID_BASE_URL + i, i)}</li>')
    if profile.get("openalex"):
        links = ", ".join(ov.a("https://openalex.org/" + i, i) for i in profile["openalex"])
        identifiers.append(f"<li>OpenAlex: {links}</li>")
    if identifiers:
        side += '<h2>Author identifiers</h2><ul class="side-l">' + "".join(identifiers) + "</ul>"
    if o:
        side += ('<p class="pg-fix">The biography, positions and links come from this person’s public '
                 f'{ov.a(ov.ORCID_BASE_URL + o["orcid"], "ORCID record")}. Is this you? Change it there and this page follows next month.</p>')
    else:
        side += (f'<p class="pg-fix">Is this you? Your ORCID biography, positions and links can be shown here. '
                 f'<a href="{esc(fix_url("person", name, path))}">Send us your ORCID</a></p>')
    side += (f'<p class="pg-fix">{profile_note(profile)} '
             f'<a href="{esc(fix_url("person", name, path))}">Fix this page</a></p>')
    return t, side


def person_pages(sh: Shell, authors: dict, co: dict, year: int, profiles: dict, orcids: dict | None = None) -> list[str]:
    done = []
    names = labels(p for ps in authors.values() for p in ps)
    for a, ps in authors.items():
        name = names[a]
        profile = profiles.get(a, {})
        o = (orcids or {}).get(a, {})
        now = ov.headline(o)
        path = person_url(a)
        ys, lo, hi, bits = person_summary(a, ps, year)
        h = person_hero(a, name, ps, ys, (lo, hi), year, bits, now)
        ps, left = person_papers(ps)
        if o:
            intro = ov.about(o)
            left = (sec("About", intro) if intro else "") + left + ov.after_papers(o, sec)
        t, side = person_sidebar(ps, co[a], names, profile, name, path, o)
        desc = f"{name}{', ' + now if now else ''}. {bits[0]}{', ' + ', '.join(bits[1:]) if bits[1:] else ''}. {o.get('bio') or 'See every paper, topic and co-author.'}"
        extra = ov.person_ld(o) if o else {}
        person = {"@type": "Person", "@id": SITE_URL + path, "name": name, "url": SITE_URL + path,
                  "knowsAbout": list(dict.fromkeys(["Bangla NLP"] + [TOPICS[k][0] for k, _ in t.most_common(4)] + o.get("keywords", []))), **extra}
        listed = len(ps) > 1 or ov.rich(o)
        sh.page(path, f"{name}: Bangla NLP papers and co-authors | Awesome Bangla NLP", desc, h,
                f'<main class="pg-main pg-cols" id="results"><div>{left}</div><aside class="pg-side" aria-label="About {esc(name)}">{side}</aside></main>',
                PEOPLE_PAGE, index=listed, og=name, kind="profile",
                card={"big": True, "sub": f"{clip(now, 60)} · {bits[0]}" if now else profile_card_subtitle(profile, bits[0]), **({"bars": [ys[y] for y in range(lo, max(year, hi) + 1)], "from": lo, "to": max(year, hi)} if hi - lo > 2 else {"foot": ps[0]["t"]})},
                ld=[{"@type": "ProfilePage", "url": SITE_URL + path, "mainEntity": person},
                    trail(SITE_URL, [("People", PEOPLE_PAGE), (name, path)])])
        if listed:
            done.append(path)
    return done


def legacy_profile_label(profile):
    if profile.get("unresolved"):
        return "unresolved name"
    return profile["orcid"] or ", ".join(profile["openalex"]) or "unresolved name"


def choose_page(sh, old, targets, profiles, authors):
    """One page for a name that several researchers share."""
    name = profiles[targets[0]]["name"]
    rows = ""
    for i in sorted(targets, key=lambda i: (bool(profiles[i].get("unresolved")), -len(authors[i]))):
        ps = authors[i]
        n = f'{len(ps)} paper{"s" if len(ps) > 1 else ""}'
        if profiles[i].get("unresolved"):
            n += " by someone with this name, but it is not known who"
        latest = max(ps, key=lambda p: p["y"] or 0)["t"]
        rows += (f'<li class="mini"><a class="mini-t" href="{person_url(i)}">{esc(profiles[i]["name"])}</a>'
                 f'<span class="mini-m">{n}</span><span class="mini-m">Latest: {esc(latest)}</span></li>')
    sh.page(person_url(old), f"{name} | Awesome Bangla NLP", f"{len(targets)} author pages share the name {name}.",
            hero([("People", "people.html")], esc(name),
                 '<p class="hero-lede">More than one researcher has published under this name. Choose the one you are looking for.</p>'),
            f'<main class="pg-main" id="results"><ul class="minis">{rows}</ul></main>', "people.html", index=False)


def legacy_pages(aliases, profiles, authors, sh=None):
    """Preserve old author URLs without choosing between same-name people."""
    for old, ids in aliases.items():
        targets = [i for i in ids if i in authors]
        if not targets or old in authors:
            continue
        if sh and len(targets) > 1:
            choose_page(sh, old, targets, profiles, authors)
            continue
        # IDs and aliases are generated internally, not arbitrary paths.
        path = SITE / unquote(person_url(old))
        links = "".join(f'<li><a href="{quote(i)}.html">{esc(profiles[i]["name"])}</a> '
                        f'({esc(legacy_profile_label(profiles[i]))})</li>'
                        for i in targets)
        redirect = (f'<meta http-equiv="refresh" content="0;url={quote(targets[0])}.html">'
                    if len(targets) == 1 else "")
        path.write_text('<!doctype html><html lang="en"><meta charset="utf-8">'
                        '<meta name="robots" content="noindex">' + redirect +
                        '<title>Author profiles</title><h1>Author profiles</h1>'
                        '<p>Select a profile:</p><ul>' + links + '</ul></html>', encoding="utf-8")


def gap_map(M: list[dict]) -> tuple[list[list[list[int]]], list[str]]:
    rx = [re.compile(r, re.I) for _, r in ANGLES]
    keys = list(TOPICS)
    cells = [[[] for _ in ANGLES] for _ in keys]
    for i, p in enumerate(M):
        if p["task"] in TOPICS:
            txt = p["t"] + " " + (p["ab"] or "")
            for j, r in enumerate(rx):
                if r.search(txt):
                    cells[keys.index(p["task"])][j].append(i)
    return cells, keys


def topic_pages(sh: Shell, M, D, Mo, cells, B) -> list[str]:
    done = []
    names = labels(M)
    for ti, (k, (name, lede)) in enumerate(TOPICS.items()):
        ps = [p for p in M if p["task"] == k]
        if not ps:
            continue
        ty = Counter(p["y"] for p in ps if p["y"])
        ds = [r for r in D if r["task"] == k]
        ms = [r for r in Mo if r["task"] == k]
        ys = Counter(p["y"] for p in ps if p["y"])
        rank = lambda q: sorted(q, key=lambda p: (-p["cited"], -(p["n"] or 0), -(p["y"] or 0)))
        ppl = Counter(a for p in ps for a in author_ids(p))
        now = Counter(a for p in ps if (p["y"] or 0) >= B - 2 for a in author_ids(p))
        bigs = "".join(f'<div class="st-big"><span class="st-big-n">{fmt(n)}</span><span class="st-big-l">{l}</span></div>'
                       for n, l in ((len(ps), "papers"), (sum("dataset" in p["c"] for p in ps), "papers with a dataset"),
                                    (len(ds), "datasets on Hugging Face"), (len(ms), "models on Hugging Face"), (len(ppl), "people")))
        h = hero([("Topics", "topics.html")], esc(name), f'<p class="hero-lede">{esc(lede)}</p>', f'<div class="st-bigs">{bigs}</div>')
        sv = rank([p for p in ps if "survey" in p["c"] and p["role"] != "multilingual_many"])[:3]
        used = {p["k"] for p in sv}
        best = [p for p in rank([p for p in ps if p["role"] != "multilingual_many"]) if p["k"] not in used][:6]
        used |= {p["k"] for p in best}
        dset = [p for p in rank([p for p in ps if "dataset" in p["c"] and p["role"] == "primary"]) if p["k"] not in used][:6]
        used |= {p["k"] for p in dset}
        new = [p for p in ps if p["role"] == "primary" and p["k"] not in used][:6]          # M is newest first
        left = ""
        if sv:
            left += sec("Surveys", minis(sv), "The quickest way into the topic.", "surveys")
        left += sec("Start here", minis(best), "The papers that other Bangla NLP papers cite most.", "start")
        if dset:
            left += sec("Papers with a dataset", minis(dset), "More work that others build on, each with its own data.", "data")
        foc = lambda rs: [r for r in rs if r["role"] == "primary"][:6]
        if foc(ds):
            left += sec("Ready to download", res_list(foc(ds)), f'Bangla datasets on Hugging Face, most downloaded first. <a href="datasets.html#task={k}">See all {len(ds)}</a>.', "hub")
        if foc(ms):
            left += sec("Models", res_list(foc(ms)), f'Bangla models on Hugging Face. <a href="models.html#task={k}">See all {len(ms)}</a>.', "models")
        if new:
            left += sec("Newest", minis(new), f'<a href="index.html#task={k}">See all {len(ps)} papers</a>.', "new")
        lo = min(ys)
        side = "<h2>Papers per year</h2>" + year_bars(ys, lo, max(B, max(ys)), f"{name} papers per year").replace("pg-years", "pg-years is-light", 1)
        if now:
            side += f"<h2>Active since {B - 2}</h2>" + hbars([(names[a], n, person_url(a)) for a, n in now.most_common(8)])
        side += "<h2>Most papers overall</h2>" + hbars([(names[a], n, person_url(a)) for a, n in ppl.most_common(8)])
        quiet = sorted(((len(c), ANGLES[j][0]) for j, c in enumerate(cells[ti])), key=lambda x: x[0])
        q3 = quiet[:5]
        side += ("<h2>Little studied</h2><p class='side-p'>Angles that few titles or abstracts in this topic mention:</p><ul class='side-l'>"
                 + "".join(f"<li>{esc(n)} <small>{plural(c, 'paper') if c else 'no papers yet'}</small></li>" for c, n in q3)
                 + '</ul><p class="side-p"><a href="topics.html#gaps">Open the gap map</a></p>')
        sh.page(f"topic/{k}.html", f"{name} in Bangla: papers, datasets and people | Awesome Bangla NLP",
                f"{lede} {len(ps)} papers, {len(ds)} datasets and {len(ms)} models, with where to start.", h,
                f'<main class="pg-main pg-cols" id="results"><div>{left}</div><aside class="pg-side" aria-label="About this topic">{side}</aside></main>', "topics.html", og=f"{name} in Bangla",
                card={"sub": f"{len(ps):,} papers, {len(ds):,} datasets, {len(ms):,} models", "bars": [ty[y] for y in range(min(ty), max(B, *ty) + 1)], "from": min(ty), "to": max(B, *ty)},
                ld=[{"@type": "CollectionPage", "name": f"{name} in Bangla", "description": lede, "url": f"{SITE_URL}topic/{k}.html"},
                    trail(SITE_URL, [("Topics", "topics.html"), (name, f"topic/{k}.html")])])
        done.append(f"topic/{k}.html")
    return done


def year_pages(sh: Shell, M, B) -> list[str]:
    """One plain page a year, so that a reader or a search engine can reach every paper by following links."""
    Y = defaultdict(list)
    for p in M:
        if p["y"]:
            Y[p["y"]].append(p)
    years, done = sorted(Y), []
    c = Counter({y: len(Y[y]) for y in years})
    span = {"bars": [c[y] for y in range(years[0], years[-1] + 1)], "from": years[0], "to": years[-1]}
    for i, y in enumerate(years):
        ps, path = Y[y], f"year/{y}.html"
        by_t = Counter(p["task"] for p in ps if p["task"] in TOPICS).most_common()
        top = [n if n[:3].isupper() else n.lower() for n in (TOPICS[k][0] for k, _ in by_t[:3])]
        most = f" Most are about {', '.join(top[:-1])} and {top[-1]}." if len(ps) > 9 and len(top) == 3 else ""
        body = "".join(sec(f'<a href="topic/{k}.html">{esc(TOPICS[k][0])}</a>', minis(sorted((p for p in ps if p["task"] == k), key=lambda p: (-p["cited"], p["t"])), 40), plural(n, "paper")) for k, n in by_t)
        rest = [p for p in ps if p["task"] not in TOPICS]
        if rest:
            body += sec("Other", minis(rest, 40), plural(len(rest), "paper"))
        near = "".join(f'<a class="hb" href="year/{years[j]}.html">{years[j]}</a>' for j in (i - 1, i + 1) if 0 <= j < len(years))
        sh.page(path, f"Bangla NLP papers of {y} | Awesome Bangla NLP",
                f"{plural(len(ps), 'research paper')} on Bangla (Bengali) NLP published in {y}, grouped by topic.{most} With abstracts, citations and BibTeX.",
                hero([("Years", "years.html")], f"Bangla NLP papers of {y}", f'<p class="hero-lede">{plural(len(ps), "paper")}, grouped by topic, most cited first.{most}</p>', f'<div class="hbs">{near}</div>'),
                f'<main class="pg-main" id="results">{body}</main>', card={"sub": f"{plural(len(ps), 'paper')}, grouped by topic", "mark": y, **span},
                ld=[{"@type": "CollectionPage", "name": f"Bangla NLP papers of {y}", "url": SITE_URL + path}, trail(SITE_URL, [("Years", "years.html"), (str(y), path)])])
        done.append(path)
    sh.page("years.html", "Bangla NLP papers by year | Awesome Bangla NLP",
            f"Every Bangla (Bengali) NLP paper from {years[0]} to {years[-1]}, one page for each year.",
            hero([], "Papers by year", f'<p class="hero-lede">{len(M):,} papers on Bangla, from {years[0]} to today.</p>', year_bars(c, years[0], years[-1], "Bangla NLP papers per year")),
            '<main class="pg-main" id="results">' + hbars([(str(y), c[y], f"year/{y}.html") for y in reversed(years)]) + "</main>",
            card={"sub": f"{len(M):,} papers, {years[0]} to today", **span}, ld=[trail(SITE_URL, [("Papers", "index.html"), ("Papers by year", "years.html")])])
    return done


def topics_page(sh: Shell, M, D, Mo, cells, keys, B) -> None:
    cards = ""
    for k in sorted(TOPICS, key=lambda k: -sum(p["task"] == k for p in M)):
        ps = [p for p in M if p["task"] == k]
        ys = Counter(p["y"] for p in ps if p["y"])
        cards += (f'<li><a class="tcard" href="topic/{k}.html"><span class="tc-n">{esc(TOPICS[k][0])}</span><span class="tc-d">{esc(TOPICS[k][1])}</span>'
                  + year_bars(ys, 1994, B, TOPICS[k][0]).replace("pg-years", "pg-years is-light is-bare", 1)
                  + f'<span class="tc-c">{plural(len(ps), "paper")}, {plural(sum(r["task"] == k for r in D), "dataset")}, {plural(sum(r["task"] == k for r in Mo), "model")}</span></a></li>')
    top = max(len(c) for row in cells for c in row)
    order = sorted(range(len(keys)), key=lambda i: -sum(map(len, cells[i])))
    head = "".join(f'<th scope="col"><span>{esc(n)}</span></th>' for n, _ in ANGLES)
    body = ""
    for i in order:
        tds = "".join(
            f'<td><button type="button" class="gc{" is-0" if not c else ""}" data-t="{i}" data-a="{j}" style="--a:{(len(c) / top) ** .5 if c else 0:.2f}" '
            f'aria-label="{esc(TOPICS[keys[i]][0])}, {esc(ANGLES[j][0])}: {plural(len(c), "paper")}">{len(c)}</button></td>' for j, c in enumerate(cells[i]))
        body += f'<tr><th scope="row"><a href="topic/{keys[i]}.html">{esc(TOPICS[keys[i]][0])}</a></th>{tds}</tr>'
    empty = sum(not c for row in cells for c in row)
    few = sum(0 < len(c) <= 3 for row in cells for c in row)
    h = hero([], 'Pick a topic, or find a <span class="hl-g">gap</span>',
             '<p class="hero-lede">Each topic page shows where to start, which data and models you can use today, who works on it, and what has barely been studied.</p>')
    main = (f'<main class="pg-main" id="results"><ul class="tcards">{cards}</ul>'
            + sec("The gap map", f'<div class="gap-wrap"><table class="gap"><thead><tr><td></td>{head}</tr></thead><tbody>{body}</tbody></table></div>'
                  '<div class="gap-out" id="gap-out" aria-live="polite"><p class="pg-note">Choose a square to see its papers.</p></div>',
                  f"How many papers in each topic touch each angle. {empty} squares are empty and {few} more have three papers or fewer, so each is a possible project. "
                  "Counted from words in titles and abstracts: a zero means no abstract we have says so, not that nobody ever tried.", "gaps")
            + "</main>")
    sh.page("topics.html", "Topics and research gaps in Bangla NLP | Awesome Bangla NLP",
            "Twelve areas of Bangla NLP, where to start in each, and a map of what has barely been studied.", h, main, "topics.html", script="topics.js", card={"sub": "Twelve topics, and what nobody has studied yet"})
    (SITE / "gaps.json").write_text(json.dumps({"topics": [TOPICS[k][0] for k in keys], "keys": keys, "angles": [n for n, _ in ANGLES],
        "cells": [[[M[i]["k"] for i in c] for c in row] for row in cells],
        "papers": {M[i]["k"]: [M[i]["t"], who(M[i]), M[i]["y"]] for row in cells for c in row for i in c}}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def coauthor_graph(authors, co, names, idx):
    import networkx as nx
    G = nx.Graph()
    G.add_nodes_from(a for a in names if len(authors[a]) > 1)
    for a in G.nodes:
        for b, n in co[a].items():
            if b in G and idx[a] < idx[b]:
                G.add_edge(a, b, weight=n)
    return G


def main_component_positions(main, authors):
    import networkx as nx
    pos = {}
    if len(main) == 1:
        pos[next(iter(main))] = np.array([0.0, 0.0])
    elif len(main) > 1:
        lay = nx.kamada_kawai_layout(main, weight=None) if len(main) > 3 else nx.circular_layout(main)
        # Push apart the circles that still overlap.
        order = list(main)
        xy = np.array([lay[a] for a in order])
        xy = (xy - np.median(xy, axis=0)) / np.percentile(np.hypot(*(xy - np.median(xy, axis=0)).T), 97)
        size = np.array([0.0035 + 0.0042 * len(authors[a]) ** .5 for a in order])
        for _ in range(60):
            d = xy[:, None] - xy[None]
            dist = np.hypot(d[..., 0], d[..., 1]) + 1e-9
            need = np.clip(size[:, None] + size[None] - dist, 0, None)
            np.fill_diagonal(need, 0)
            xy += (d / dist[..., None] * need[..., None] * 0.35).sum(1)
        lay = dict(zip(order, xy))
        pts = np.array([lay[a] for a in main])
        c = np.median(pts, axis=0)
        rad = np.percentile(np.hypot(*(pts - c).T), 97)
        for a in main:
            v = (lay[a] - c) / rad
            r = np.hypot(*v)
            pos[a] = v if r <= 1 else v / r * (1 + 0.08 * np.log1p(r - 1))
    return pos


def place_small_components(small, pos):
    # Small groups sit in a ring around the main one.
    ring, ang = 1.32, 0.0
    width = {i: 2 * (0.018 * len(c) ** .6 + 0.012) for i, c in enumerate(small)}
    gap = max(0.0, (2 * np.pi * ring - sum(width.values())) / max(1, len(small)))
    for i, comp in enumerate(small):
        size = width[i] / 2
        step = (width[i] + gap) / ring
        cx, cy = ring * np.cos(ang + step / 2), ring * np.sin(ang + step / 2)
        ang += step
        sub = sorted(comp)
        for i, a in enumerate(sub):
            t = 2 * np.pi * i / len(sub)
            pos[a] = np.array([cx + size * np.cos(t), cy + size * np.sin(t)])


def people_data(authors, co, profiles=None, aliases=None) -> dict:
    """Everyone and who wrote with whom, with a fixed place on the map for people with two papers or more."""
    import networkx as nx
    profiles = profiles or {}
    display = labels(p for ps in authors.values() for p in ps)
    names = sorted(authors, key=lambda a: (-len(authors[a]), a))
    idx = {a: i for i, a in enumerate(names)}
    keys = list(TOPICS)
    graph = coauthor_graph(authors, co, names, idx)
    comps = sorted(nx.connected_components(graph), key=len, reverse=True)
    main = graph.subgraph(comps[0] if comps else [])
    pos = main_component_positions(main, authors)
    small = [c for c in comps[1:] if len(c) > 1]
    place_small_components(small, pos)
    nodes = []
    for a in names:
        ps = authors[a]
        t = Counter(p["task"] for p in ps if p["task"] in TOPICS).most_common(1)
        ys = [p["y"] for p in ps if p["y"]]
        xy = [round(float(pos[a][0]), 4), round(float(pos[a][1]), 4)] if a in pos else []
        nodes.append([display[a], a, len(ps), keys.index(t[0][0]) if t else -1, min(ys, default=0), max(ys, default=0), sum(author_ids(p)[0] == a for p in ps), *xy])
    edges = [[idx[a], idx[b], n] for a in names for b, n in co[a].items() if idx[a] < idx[b]]
    print(f"map: {len(pos)} people placed, main group {len(main)}, {len(small)} smaller groups")
    return {"topics": [TOPICS[k][0] for k in keys], "nodes": nodes, "edges": edges, "main": len(main), "profiles": profiles, "aliases": aliases or {}}


def feeds(P: list[dict], first_seen: dict[str, str]) -> None:
    def atom(name, title, ps, link):
        now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        items = "".join(
            f'<entry><title>{esc(p["t"])}</title><id>{SITE_URL}{paper_url(p["k"])}</id><link href="{SITE_URL}{paper_url(p["k"])}"/>'
            f'<updated>{first_seen.get(p["k"], "2026-12")}-01T00:00:00Z</updated>' + "".join(f"<author><name>{esc(a)}</name></author>" for a in p["a"][:20])
            + f'<summary>{esc((p["ab"] or "")[:600])}</summary></entry>' for p in ps)
        (SITE / name).parent.mkdir(exist_ok=True)
        (SITE / name).write_text(f'<?xml version="1.0" encoding="utf-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom"><title>{esc(title)}</title>'
                                 f'<id>{SITE_URL}{name}</id><link rel="self" href="{SITE_URL}{name}"/><link href="{SITE_URL}{link}"/><updated>{now}</updated>{items}</feed>\n', encoding="utf-8")
    order = sorted(P, key=lambda p: (first_seen.get(p["k"], ""), p["y"] or 0, p["mo"] or 0), reverse=True)
    atom("feed.xml", "Awesome Bangla NLP: new papers", order[:60], "")
    for k, (name, _) in TOPICS.items():
        atom(f"topic/{k}.xml", f"Awesome Bangla NLP: {name}", [p for p in order if p["task"] == k][:40], f"topic/{k}.html")


def main() -> int:
    sh = Shell()
    data = json.loads((SITE / "papers.json").read_text(encoding="utf-8"))
    P = data["papers"]
    profiles = data["meta"].get("author_profiles", {})
    aliases = data["meta"].get("author_aliases", {})
    D = json.loads((SITE / "datasets.json").read_text(encoding="utf-8"))["items"]
    Mo = json.loads((SITE / "models.json").read_text(encoding="utf-8"))["items"]
    for d in ("paper", "author", "topic", "year", "cards"):
        shutil.rmtree(SITE / d, ignore_errors=True)
        (SITE / d).mkdir()
    M = [p for p in P if p["role"] != "passing"]
    B = dt.date.today().year
    by = {p["k"]: p for p in P}
    cited_by = defaultdict(list)
    for p in P:
        for r in p["refs"]:
            cited_by[r].append(p["k"])
    res_of = defaultdict(list)
    for kind, rs in (("Dataset", D), ("Model", Mo)):
        for r in rs:
            for q in r.get("papers", []):
                res_of[q["k"]].append((kind, r))
    A = defaultdict(list)
    co = defaultdict(Counter)
    for p in M:
        for a in author_ids(p):
            A[a].append(p)
            if len(p["a"]) <= 40:          # shared-task papers with huge author lists say little about who works together
                for b in author_ids(p):
                    if b != a:
                        co[a][b] += 1
    for p in P:                             # everyone named on a page needs a page
        for a in author_ids(p):
            if a not in A:
                A[a].append(p)
    cells, keys = gap_map(M)
    ok = paper_pages(sh, P, by, cited_by, related(P), res_of)
    orcids = json.loads((SITE / "orcid.json").read_text(encoding="utf-8"))["people"] if (SITE / "orcid.json").exists() else {}
    ok += person_pages(sh, A, co, B, profiles, orcids)
    legacy_pages(aliases, profiles, A, sh)
    ok += topic_pages(sh, M, D, Mo, cells, B)
    ok += year_pages(sh, M, B)
    topics_page(sh, M, D, Mo, cells, keys, B)
    ppl = people_data(A, co, profiles, aliases)
    (SITE / "people.json").write_text(json.dumps(ppl, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    from pages_text import static_pages
    static_pages(sh, hero, sec, dict(papers=len(M), people=len(A), datasets=len(D), models=len(Mo), links=sum(len(p["refs"]) for p in P),
                                     month=data["meta"]["month"], placed=sum(len(n) > 7 for n in ppl["nodes"])))
    from lab import lab_data, lab_page
    lab = lab_data(M, D, Mo, cells, keys, TOPICS, ANGLES, B)
    (SITE / "lab.json").write_text(json.dumps(lab, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    lab_page(sh, hero, lab)
    for name, title, sub in (("datasets", "Bangla datasets", f"{len(D):,} on Hugging Face, by task, type and licence"),
                             ("models", "Bangla models", f"{len(Mo):,} on Hugging Face, by task, type and licence"),
                             ("stats", "Bangla NLP in numbers", f"Thirty years and {len(M):,} papers, in charts")):
        sh.cards.append({"title": title, "sub": sub, "big": True, "foot": "awesomebanglanlp.org", "out": str(SITE / f"cards/page/{name}.png")})
    cards.render(sh.cards)
    first_seen = {}
    for b in sorted((BIB_DIR / "new").glob("*.bib")):
        for m in re.finditer(r"^@\w+\s*\{\s*([^,\s]+)\s*,", b.read_text(encoding="utf-8"), re.M):
            first_seen.setdefault(m.group(1), b.stem)
    feeds(M, first_seen)
    top = ["", "lab.html", "topics.html", "years.html", PEOPLE_PAGE, "map.html", "datasets.html", "models.html", "stats.html", "about.html"]
    (SITE / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                      + "".join(f"<url><loc>{SITE_URL}{esc(u)}</loc></url>" for u in top + ok) + "</urlset>\n", encoding="utf-8")
    print(f"Wrote {len(P)} paper pages, {len(A)} people, {len(TOPICS)} topics")
    return 0


if __name__ == "__main__":
    sys.exit(main())
