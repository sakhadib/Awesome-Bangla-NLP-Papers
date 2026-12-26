#!/usr/bin/env python3
"""Build the Stats page (site/stats.html) and its numbers (site/stats.json).

Every number is computed from the data the site already ships: site/papers.json,
site/datasets.json, site/models.json and results/merged.json. Charts are drawn here
as inline SVG, so the page needs no chart library and loads at once. Neutral colours
use the site's CSS variables, so the charts follow the light and dark themes.

Run after build_site.py:  python3 scripts/build_stats.py
"""
from __future__ import annotations

import collections
import datetime as dt
import html
import json
import math
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from people import slug  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"

INK, MUTED, RULE, PAPER, SURFACE = "var(--ink)", "var(--muted)", "var(--rule)", "var(--paper)", "var(--surface)"
NIL, VIO, LILAC, PINK, GREEN, RED, AMBER = "#3D33E0", "#6F68D8", "#B9B4FF", "#FF5C93", "#22B07D", "#E5484D", "#F5A524"
PALETTE = ["#3D33E0", "#FF5C93", "#14B8A6", "#F5A524", "#2BB3E0", "#8B5CF6", "#FF7A45", "#22B07D", "#D946EF", "#9AA1B9"]
F = "font-family='Hind, sans-serif'"


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def fmt(n) -> str:
    return f"{n:,}"


def t(x, y, s, size=13, fill=MUTED, anchor="start", weight=400, extra=""):
    return (f"<text x='{x:.1f}' y='{y:.1f}' {F} font-size='{size}' fill='{fill}' "
            f"text-anchor='{anchor}' font-weight='{weight}' {extra}>{s}</text>")


def smooth(pts):
    d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
    for i in range(len(pts) - 1):
        p0, p1, p2 = pts[max(i - 1, 0)], pts[i], pts[i + 1]
        p3 = pts[min(i + 2, len(pts) - 1)]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += f" C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}"
    return d


def svg(w, h, body, label, cls="", minw=0):
    style = f" style='min-width:{minw}px'" if minw else ""
    return (f"<svg class='st-svg {cls}' role='img' aria-label='{esc(label)}' viewBox='0 0 {w} {h}' "
            f"preserveAspectRatio='xMinYMin meet'{style}>{body}</svg>")


def link(href, inner, label=""):
    lab = f" aria-label='{esc(label)}'" if label else ""
    return f"<a href='{esc(href)}'{lab}>{inner}</a>"


def largest_remainder(counts: dict, total=100) -> dict:
    s = sum(counts.values()) or 1
    raw = {k: v * total / s for k, v in counts.items()}
    out = {k: int(v) for k, v in raw.items()}
    for k in sorted(raw, key=lambda k: raw[k] - out[k], reverse=True)[: total - sum(out.values())]:
        out[k] += 1
    return out


# ------------------------------------------------------------------ data

def load():
    P = json.loads((SITE / "papers.json").read_text(encoding="utf-8"))
    D = json.loads((SITE / "datasets.json").read_text(encoding="utf-8")) if (SITE / "datasets.json").exists() else {"items": [], "meta": {"names": {"task": {}}}}
    M = json.loads((SITE / "models.json").read_text(encoding="utf-8")) if (SITE / "models.json").exists() else {"items": [], "meta": {"names": {"task": {}}}}
    merged = ROOT / "results" / "merged.json"
    labels = json.loads(merged.read_text(encoding="utf-8")) if merged.exists() else []
    names = dict(D["meta"]["names"].get("task", {}))
    names.update(M["meta"]["names"].get("task", {}))
    names.update(P["meta"]["names"]["task"])
    return P, D["items"], M["items"], labels, names


def last_full_year(papers) -> int:
    today = dt.date.today()
    y = today.year if today.month >= 11 else today.year - 1
    return min(y, max(p["y"] for p in papers if p.get("y")))


# ------------------------------------------------------------------ charts

def era_flow(papers, names, B):
    """Stage-by-stage flow: each column is an era, ribbons follow a task between eras."""
    eras = [(0, 2009, "Up to 2009"), (2010, 2014, "2010 to 2014"), (2015, 2018, "2015 to 2018"),
            (2019, 2022, "2019 to 2022"), (2023, B, f"2023 to {B}")]
    tot = collections.Counter(p["task"] for p in papers if p.get("task") and p["task"] != "other")
    top = [k for k, _ in tot.most_common(8)]
    cats = top + ["other"]
    col = {k: PALETTE[i] for i, k in enumerate(top)} | {"other": PALETTE[9]}
    label = {k: names.get(k, k) for k in top} | {"other": "Other tasks"}
    grid = []
    for lo, hi, _ in eras:
        c = collections.Counter()
        for p in papers:
            if p.get("y") and lo <= p["y"] <= hi:
                c[p["task"] if p.get("task") in top else "other"] += 1
        grid.append(c)
    W, H, top_y, bw = 1248, 600, 64, 16
    xs = [40 + i * (W - 430) / (len(eras) - 1) for i in range(len(eras))]
    maxtot = max(sum(g.values()) for g in grid)
    gap = 6
    sc = (H - top_y - 20 - gap * (len(cats) - 1)) / maxtot
    pos = []
    for g in grid:
        total_h = sum(g.values()) * sc + gap * (len(cats) - 1)
        y = top_y + (H - top_y - 20 - total_h) / 2
        seg = {}
        for k in cats:
            h = g[k] * sc
            seg[k] = (y, y + h)
            y += h + gap
        pos.append(seg)
    body = ""
    # ribbons, one group per stage so the page can grow them in order
    for i in range(len(eras) - 1):
        xa, xb = xs[i] + bw, xs[i + 1]
        xm = (xa + xb) / 2
        body += f"<g class='stage' style='--i:{i + 1}'>"
        for k in cats:
            a0, a1 = pos[i][k]
            b0, b1 = pos[i + 1][k]
            if a1 - a0 < 0.2 and b1 - b0 < 0.2:
                continue
            href = f"index.html#task={k}&y={eras[i + 1][0]}-{eras[i + 1][1]}" if k != "other" else f"index.html#y={eras[i + 1][0]}-{eras[i + 1][1]}"
            body += link(href, f"<path d='M{xa:.1f},{a0:.1f} C{xm:.1f},{a0:.1f} {xm:.1f},{b0:.1f} {xb:.1f},{b0:.1f} "
                               f"L{xb:.1f},{b1:.1f} C{xm:.1f},{b1:.1f} {xm:.1f},{a1:.1f} {xa:.1f},{a1:.1f} Z' "
                               f"fill='{col[k]}' fill-opacity='0.30' class='ribbon'><title>{esc(label[k])}, {eras[i + 1][2]}: "
                               f"{grid[i + 1][k]} papers</title></path>")
        body += "</g>"
    # bars and labels per stage
    for i, (lo, hi, name) in enumerate(eras):
        body += f"<g class='stage' style='--i:{i}'>"
        n = sum(grid[i].values())
        body += t(xs[i] + bw / 2, 22, name, 14, INK, "middle", 600) + t(xs[i] + bw / 2, 42, f"{fmt(n)} papers", 13, MUTED, "middle")
        for k in cats:
            y0, y1 = pos[i][k]
            if y1 - y0 <= 0:
                continue
            body += (f"<rect x='{xs[i]:.1f}' y='{y0:.1f}' width='{bw}' height='{max(1.5, y1 - y0):.1f}' rx='3' fill='{col[k]}'>"
                     f"<title>{esc(label[k])}, {name}: {grid[i][k]} papers</title></rect>")
            if i == len(eras) - 1 and y1 - y0 >= 12:
                body += t(xs[i] + bw + 12, (y0 + y1) / 2 + 4,
                          f"<tspan fill='{INK}' font-weight='600'>{esc(label[k])}</tspan>  {grid[i][k]}", 13, MUTED)
            elif 0 < i < len(eras) - 1 and y1 - y0 >= 16:
                body += t(xs[i] + bw + 6, (y0 + y1) / 2 + 4, grid[i][k], 11, INK, "start", 600,
                          f"paint-order='stroke' stroke='{PAPER}' stroke-width='3'")
        body += "</g>"
    data = [{"era": e[2], **{k: grid[i][k] for k in cats}} for i, e in enumerate(eras)]
    return svg(W, H, body, "Papers by task in each era, from up to 2009 to the present", "grow", 760), data


def slope(papers, names, B):
    A = B - 5
    def shares(year):
        c = collections.Counter(p["task"] for p in papers if p.get("y") == year and p.get("task") and p["task"] != "other")
        s = sum(c.values()) or 1
        return {k: 100 * v / s for k, v in c.items()}
    a, b = shares(A), shares(B)
    tasks = sorted(set(a) | set(b), key=lambda k: -(a.get(k, 0) + b.get(k, 0)))[:8]
    W, H = 600, 400
    mx = max(max(a.get(k, 0), b.get(k, 0)) for k in tasks) or 1
    sy = lambda v: 360 - v / mx * 310
    x1, x2 = 250, 430
    body = t(x1, 24, A, 13, INK, "middle", 700) + t(x2, 24, B, 13, INK, "middle", 700)
    body += f"<line x1='{x1}' x2='{x1}' y1='36' y2='370' stroke='{RULE}'/><line x1='{x2}' x2='{x2}' y1='36' y2='370' stroke='{RULE}'/>"
    # keep labels apart on each side
    def spread(vals):
        order = sorted(vals, key=lambda kv: kv[1])
        out, last = {}, 1e9
        for k, y in sorted(order, key=lambda kv: -kv[1]):
            y = min(y, last - 15)
            out[k] = y
            last = y
        return out
    la = spread([(k, sy(a.get(k, 0))) for k in tasks])
    lb = spread([(k, sy(b.get(k, 0))) for k in tasks])
    for k in tasks:
        va, vb = a.get(k, 0), b.get(k, 0)
        up = vb >= va
        c = GREEN if up else RED
        g = (f"<line x1='{x1}' y1='{sy(va):.1f}' x2='{x2}' y2='{sy(vb):.1f}' stroke='{c}' stroke-width='3' stroke-linecap='round'/>"
             f"<circle cx='{x1}' cy='{sy(va):.1f}' r='5' fill='{c}'/><circle cx='{x2}' cy='{sy(vb):.1f}' r='5' fill='{c}'/>"
             + t(x1 - 12, la[k] + 4, f"{esc(names.get(k, k))} <tspan font-weight='600' fill='{INK}'>{va:.0f}%</tspan>", 12, MUTED, "end")
             + t(x2 + 12, lb[k] + 4, f"{vb:.0f}%", 12, c, "start", 700)
             + f"<title>{esc(names.get(k, k))}: {va:.1f}% in {A}, {vb:.1f}% in {B}</title>")
        body += link(f"index.html#task={k}&y={B}", f"<g class='hov'>{g}</g>")
    return svg(W, H, body, f"Share of papers by task, {A} against {B}", "", 520), {"from": A, "to": B, "a": a, "b": b}


def roles(papers, B):
    years = [y for y in range(2010, B + 1) if sum(1 for p in papers if p.get("y") == y) >= 10]
    keys = [("primary", NIL, "Main language", "#FFFFFF"), ("multilingual_few", VIO, "One of a few", "#FFFFFF"),
            ("multilingual_many", LILAC, "One of many", "#1C2240")]
    sh = []
    for y in years:
        c = collections.Counter(p["role"] for p in papers if p.get("y") == y)
        s = sum(c[k] for k, *_ in keys) or 1
        sh.append({k: c[k] / s for k, *_ in keys})
    W, H, top, h = 600, 400, 20, 330
    n = len(years)
    sx = lambda i: 10 + i * (W - 20) / max(1, n - 1)
    body, acc = "", [0.0] * n
    for k, c, lab, fg in keys:
        a = [(sx(i), top + acc[i] * h) for i in range(n)]
        b = [(sx(i), top + (acc[i] + sh[i][k]) * h) for i in range(n)]
        d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in a) + " L" + " L".join(f"{x:.1f},{y:.1f}" for x, y in b[::-1]) + " Z"
        body += f"<path d='{d}' fill='{c}'><title>{lab}</title></path>"
        acc = [acc[i] + sh[i][k] for i in range(n)]
    p0, p1 = sh[0]["primary"], sh[-1]["primary"]
    body += t(20, top + 34, "Main language", 15, "#FFFFFF", "start", 700) + t(20, top + 54, f"{p0:.0%} in {years[0]}, {p1:.0%} in {years[-1]}", 13, "#E4E6FA")
    yf = top + (sh[-1]["primary"] + sh[-1]["multilingual_few"] / 2) * h
    body += t(W - 20, yf + 5, f"One of a few  {sh[-1]['multilingual_few']:.0%}", 13, "#FFFFFF", "end", 700)
    ym = top + (1 - sh[-1]["multilingual_many"] / 2) * h
    if sh[-1]["multilingual_many"] * h > 16:
        body += t(W - 20, ym + 5, f"One of many  {sh[-1]['multilingual_many']:.0%}", 13, "#1C2240", "end", 700)
    for i, y in enumerate(years):
        if i in (0, n - 1) or y % 4 == 2:
            body += t(sx(i), H - 8, y, 12, MUTED, "middle" if 0 < i < n - 1 else ("start" if i == 0 else "end"))
    return svg(W, H, body, "Share of papers by role of Bangla per year", "", 520), {"years": years, "shares": sh}


def gap(papers, datasets, models, names):
    pc = collections.Counter(p["task"] for p in papers if p.get("task"))
    dc = collections.Counter(r["task"] for r in datasets)
    mc = collections.Counter(r["task"] for r in models)
    allt = [k for k in set(pc) | set(dc) | set(mc) if k != "other"]
    allt.sort(key=lambda k: -(pc[k] + dc[k] * 0.6 + mc[k] * 0.4))
    top = sorted(allt[:9], key=lambda k: -pc[k])
    cats = top + ["other"]
    lab = {k: names.get(k, k) for k in top} | {"other": "Other tasks"}
    col = {k: PALETTE[i] for i, k in enumerate(top)} | {"other": PALETTE[9]}
    def fold(c):
        return {k: c[k] for k in top} | {"other": sum(v for k, v in c.items() if k not in top)}
    P, D, M = fold(pc), fold(dc), fold(mc)
    W, H, bw, top_y = 1248, 600, 22, 56
    cols = [(330, P, "Papers", sum(P.values()), "index.html"), (690, D, "Datasets", sum(D.values()), "datasets.html"),
            (1050, M, "Models", sum(M.values()), "models.html")]
    pos = []
    for x, arr, *_ in cols:
        sc = (H - top_y - 10 - 5 * (len(cats) - 1)) / max(1, sum(arr.values()))
        y, seg = top_y, {}
        for k in cats:
            seg[k] = (y, y + arr[k] * sc)
            y += arr[k] * sc + 5
        pos.append(seg)
    body = ""
    for c in range(2):
        xa, xb = cols[c][0] + bw, cols[c + 1][0]
        xm = (xa + xb) / 2
        for k in cats:
            a0, a1 = pos[c][k]
            b0, b1 = pos[c + 1][k]
            body += (f"<path d='M{xa},{a0:.1f} C{xm},{a0:.1f} {xm},{b0:.1f} {xb},{b0:.1f} L{xb},{b1:.1f} C{xm},{b1:.1f} {xm},{a1:.1f} {xa},{a1:.1f} Z' "
                     f"fill='{col[k]}' fill-opacity='0.26' class='ribbon'><title>{esc(lab[k])}</title></path>")
    for ci, (x, arr, name, total, page) in enumerate(cols):
        body += t(x + bw / 2, 20, name, 15, INK, "middle", 700) + t(x + bw / 2, 40, fmt(total), 13, MUTED, "middle")
        for k in cats:
            y0, y1 = pos[ci][k]
            href = f"{page}#task={k}" if k != "other" else page
            body += link(href, f"<rect x='{x}' y='{y0:.1f}' width='{bw}' height='{max(1.5, y1 - y0):.1f}' rx='3' fill='{col[k]}'>"
                               f"<title>{esc(lab[k])}: {arr[k]} {name.lower()}</title></rect>")
            if y1 - y0 >= 11:
                if ci == 0:
                    body += t(x - 12, (y0 + y1) / 2 + 4, f"{esc(lab[k])}  <tspan fill='{INK}' font-weight='600'>{arr[k]}</tspan>", 13, MUTED, "end")
                else:
                    body += t(x + bw + 8, (y0 + y1) / 2 + 4, arr[k], 12, INK, "start", 600,
                              f"paint-order='stroke' stroke='{PAPER}' stroke-width='4'")
    notes = []
    cand = [k for k in top if P[k] >= 40]
    if cand:
        k = max(cand, key=lambda k: P[k] / max(1, D[k]))
        notes.append(f"{lab[k]}: {P[k]} papers, only {D[k]} datasets")
    cand = [k for k in top if M[k] > P[k]]
    if cand:
        k = max(cand, key=lambda k: M[k] / max(1, P[k]))
        notes.append(f"{lab[k]}: {M[k]} models for {P[k]} papers")
    return svg(W, H, body, "Papers, datasets and models per task", "", 900), notes, {"papers": P, "datasets": D, "models": M}


MOD = [("text", NIL, "Text"), ("speech_audio", PINK, "Speech and audio"),
       ("image_document", AMBER, "Images and documents"), ("multimodal", "#14B8A6", "Multimodal")]


def waffle(title, items, key):
    c = collections.Counter(r.get(key) for r in items)
    pct = largest_remainder({k: c[k] for k, *_ in MOD})
    cells = []
    for k, colr, lab in MOD:
        cells += [(colr, lab, pct[k])] * pct[k]
    s, g = 17, 4
    body = "".join(f"<rect x='{(i % 10) * (s + g)}' y='{(i // 10) * (s + g)}' width='{s}' height='{s}' rx='3' fill='{c_}'><title>{lab}: {p}%</title></rect>"
                   for i, (c_, lab, p) in enumerate(cells))
    return (f"<div class='st-waffle'><div class='st-waffle-title'>{title}</div>"
            + svg(10 * (s + g), 10 * (s + g), body, f"{title} by kind of data") + "</div>"), pct


def release(papers, B):
    years = [y for y in range(2010, B + 1) if sum(1 for p in papers if p.get("y") == y) >= 10]
    rows = []
    for y in years:
        ps = [p for p in papers if p.get("y") == y]
        rows.append((y, 100 * sum("dataset" in p.get("c", []) for p in ps) / len(ps), 100 * sum("tool" in p.get("c", []) for p in ps) / len(ps)))
    W, H = 600, 340
    mx = max(10, math.ceil(max(max(r[1], r[2]) for r in rows) / 10) * 10)
    n = len(rows)
    sx = lambda i: 44 + i * (W - 70) / max(1, n - 1)
    sy = lambda v: 300 - v / mx * 270
    body = ""
    for v in range(0, mx + 1, 10):
        body += f"<line x1='44' x2='{W - 20}' y1='{sy(v):.1f}' y2='{sy(v):.1f}' stroke='{RULE}'/>" + t(34, sy(v) + 4, f"{v}%", 12, MUTED, "end")
    for idx, (c, lab, fg) in enumerate(((PINK, "Release a dataset", "#D6336C"), (NIL, "Release a tool", NIL))):
        pts = [(sx(i), sy(r[idx + 1])) for i, r in enumerate(rows)]
        body += f"<path d='{smooth(pts)}' fill='none' stroke='{c}' stroke-width='3'/>"
        body += "".join(f"<circle cx='{x:.1f}' cy='{y:.1f}' r='3' fill='{c}'><title>{rows[i][0]}: {rows[i][idx + 1]:.0f}%</title></circle>" for i, (x, y) in enumerate(pts))
        dy = -12 if idx == 0 else 24
        body += t(pts[-1][0] - 6, pts[-1][1] + dy, f"{lab} {rows[-1][idx + 1]:.0f}%", 13, fg, "end", 700, f"paint-order='stroke' stroke='{PAPER}' stroke-width='4'")
    for i, r in enumerate(rows):
        if i in (0, n - 1) or r[0] % 4 == 2:
            body += t(sx(i), H - 8, r[0], 12, MUTED, "middle")
    return svg(W, H, body, "Share of papers that release a dataset or a tool, per year", "", 480), rows


VENUES = [
    ("BLP workshop", re.compile(r"bangla language processing|\bblp\b", re.I)),
    ("arXiv only", re.compile(r"^arxiv$|corr", re.I)),
    ("ACL, EMNLP, NAACL, EACL, AACL", re.compile(r"annual meeting of the association|empirical methods|north american chapter|european chapter|asia-pacific chapter|findings of the association|\b(acl|emnlp|naacl|eacl|aacl)\b", re.I)),
    ("LREC and COLING", re.compile(r"lrec|language resources and evaluation|coling|international conference on computational linguistics", re.I)),
    ("Workshops", re.compile(r"workshop|shared task|wmt|semeval", re.I)),
    ("Journals and book series", re.compile(r"journal|transactions|data in brief|ieee access|letters|plos|peerj|heliyon|scientific reports|applied sciences|electronics|sensors|computers|neural computing|expert systems|information processing|lecture notes|springer|elsevier|frontiers|mdpi", re.I)),
]


DBLP_JOURNAL = re.compile(r"\b[A-Z][a-z]+\.(\s|$)|advances in|lecture notes|studies in|book")


def venue_family(v: str) -> str:
    v = (v or "").strip()
    if not v:
        return "Venue not recorded"
    if not re.search(r"proceedings|conference|workshop|symposium", v, re.I) and DBLP_JOURNAL.search(v):
        return "Journals and book series"
    for name, rx in VENUES:
        if rx.search(v):
            return name
    return "Other conferences"


def squarify(data, x, y, w, h):
    tot0 = sum(v for v, _ in data) or 1
    vals = [(v * w * h / tot0, l, v) for v, l in data]
    out = []
    def worst(row, s):
        tot = sum(r[0] for r in row)
        return max(max(s * s * r[0] / (tot * tot), (tot * tot) / (s * s * r[0])) for r in row)
    while vals:
        s = min(w, h)
        row = [vals.pop(0)]
        while vals and worst(row + [vals[0]], s) <= worst(row, s):
            row.append(vals.pop(0))
        tot = sum(r[0] for r in row)
        rest = sum(r[0] for r in vals) + tot
        frac = tot / rest
        if w >= h:
            rw, yy = w * frac, y
            for a, l, v in row:
                hh = h * a / tot
                out.append((x, yy, rw, hh, l, v)); yy += hh
            x += rw; w -= rw
        else:
            rh, xx = h * frac, x
            for a, l, v in row:
                ww = w * a / tot
                out.append((xx, y, ww, rh, l, v)); xx += ww
            y += rh; h -= rh
    return out


def treemap(papers):
    c = collections.Counter(venue_family(p.get("v")) for p in papers)
    data = sorted(((v, k) for k, v in c.items() if v), reverse=True)
    W, H = 600, 340
    tones = ["#3D33E0", "#2B3A8C", "#8B5CF6", "#6F68D8", "#FF5C93", "#14B8A6", "#F5A524", "#9AA1B9"]
    dark_text = {"#14B8A6", "#F5A524", "#9AA1B9"}
    body = ""
    for i, (x, y, w, h, l, v) in enumerate(squarify(data, 0, 0, W, H)):
        col = tones[i % len(tones)]
        fc = "#1C2240" if col in dark_text else "#FFFFFF"
        body += f"<rect x='{x + 1.5:.1f}' y='{y + 1.5:.1f}' width='{max(0, w - 3):.1f}' height='{max(0, h - 3):.1f}' rx='6' fill='{col}'><title>{esc(l)}: {v} papers</title></rect>"
        if w > 84 and h > 46:
            words, line, lines = l.split(" "), "", []
            for wd in words:
                if line and len(line + " " + wd) * 7.4 > w - 24:
                    lines.append(line); line = wd
                else:
                    line = (line + " " + wd).strip()
            lines.append(line)
            lines = lines[: max(1, int((h - 30) // 17))]
            for j, ln in enumerate(lines):
                body += t(x + 12, y + 24 + j * 17, esc(ln), 13, fc, "start", 700)
            body += t(x + 12, y + 24 + len(lines) * 17 + 2, fmt(v), 13, fc, "start", 400)
        elif w > 34 and h > 22:
            body += t(x + w / 2, y + h / 2 + 4, v, 12, fc, "middle", 700)
    return svg(W, H, body, "Papers by venue family"), dict(c)


MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}


def calendar(papers, B):
    grid = collections.Counter()
    for p in papers:
        m = re.search(r"month\s*=\s*[{\"]?([A-Za-z]+)", p.get("bib") or "")
        if m and p.get("y") and m.group(1)[:3].lower() in MONTHS:
            grid[(p["y"], MONTHS[m.group(1)[:3].lower()])] += 1
    years = list(range(B - 11, B + 1))
    mx = max([grid[(y, m)] for y in years for m in range(12)] + [1])
    W, H = 600, 340
    cw, ch, gp, x0, y0 = 36, 20, 4, 60, 26
    body = "".join(t(x0 + j * (cw + gp) + cw / 2, 16, m, 11, MUTED, "middle") for j, m in enumerate("JFMAMJJASOND"))
    for i, y in enumerate(years):
        body += t(x0 - 10, y0 + i * (ch + gp) + 14, y, 12, MUTED, "end")
        for j in range(12):
            v = grid[(y, j)]
            op = 0.07 + 0.93 * math.sqrt(v / mx) if v else 0.05
            fill = NIL if v else MUTED
            body += (f"<rect x='{x0 + j * (cw + gp)}' y='{y0 + i * (ch + gp)}' width='{cw}' height='{ch}' rx='4' fill='{fill}' fill-opacity='{op:.2f}'>"
                     f"<title>{'JFMAMJJASOND'[j]} {y}: {v} papers</title></rect>")
    return svg(W, H, body, "ACL Anthology papers by month"), {f"{y}-{m + 1:02d}": v for (y, m), v in grid.items()}


def shared_tasks(papers, B):
    years = list(range(2010, B + 1))
    c = collections.Counter(p["y"] for p in papers if "shared_task" in p.get("c", []) and p.get("y"))
    mx = max([c[y] for y in years] + [1])
    peaks = sorted(years, key=lambda y: -c[y])[:2]
    W, H = 600, 340
    bw = (W - 40) / len(years)
    body = ""
    for i, y in enumerate(years):
        h = c[y] / mx * 270
        col = PINK if y in peaks else VIO
        body += link(f"index.html#c=shared_task&y={y}", f"<rect x='{20 + i * bw + 3:.1f}' y='{300 - h:.1f}' width='{bw - 6:.1f}' height='{max(1, h):.1f}' rx='4' fill='{col}'><title>{y}: {c[y]} shared task papers</title></rect>")
        if y in peaks:
            body += t(20 + i * bw + bw / 2, 300 - h - 8, c[y], 13, INK, "middle", 700)
        if y % 2 == 0:
            body += t(20 + i * bw + bw / 2, 324, y, 12, MUTED, "middle")
    return svg(W, H, body, "Shared task papers per year"), {y: c[y] for y in years}


def network(papers):
    import networkx as nx
    count = collections.Counter(a for p in papers for a in p.get("a", []))
    top = {a for a, _ in count.most_common(90)}
    G = nx.Graph()
    for p in papers:
        au = [a for a in p.get("a", []) if a in top]
        for i in range(len(au)):
            for j in range(i + 1, len(au)):
                w = G.get_edge_data(au[i], au[j], {"weight": 0})["weight"]
                G.add_edge(au[i], au[j], weight=w + 1)
    G.remove_nodes_from([n for n in list(G) if G.degree(n) == 0])
    if len(G):
        G = G.subgraph(max(nx.connected_components(G), key=len)).copy()
    if len(G) == 0:
        return "<p class='st-empty'>Not enough co-authorship data yet.</p>", {}
    comms = sorted(nx.community.greedy_modularity_communities(G, weight="weight"), key=len, reverse=True)
    comm = {n: i for i, c in enumerate(comms) for n in c}
    pos = nx.spring_layout(G, k=2.4 / math.sqrt(len(G)), iterations=600, seed=7, weight=None)
    W, H, pad = 1248, 600, 60
    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    def px(n):
        x, y = pos[n]
        return (pad + (x - min(xs)) / ((max(xs) - min(xs)) or 1) * (W - 2 * pad),
                pad + (y - min(ys)) / ((max(ys) - min(ys)) or 1) * (H - 2 * pad))
    cols = ["#3D33E0", "#FF5C93", "#14B8A6", "#F5A524", "#2BB3E0", "#8B5CF6", "#FF7A45", "#22B07D"]
    colr = lambda n: cols[comm[n]] if comm[n] < len(cols) else "#9AA1B9"
    rad = lambda n: 4 + 2.2 * math.sqrt(count[n])
    body = ""
    for a, b, d in G.edges(data=True):
        (x1, y1), (x2, y2) = px(a), px(b)
        same = comm[a] == comm[b]
        body += (f"<line x1='{x1:.1f}' y1='{y1:.1f}' x2='{x2:.1f}' y2='{y2:.1f}' stroke='{colr(a) if same else MUTED}' "
                 f"stroke-opacity='{0.35 if same else 0.22}' stroke-width='{min(4, 0.8 + d['weight'] * 0.4):.1f}'/>")
    for n in sorted(G, key=lambda n: count[n]):
        x, y = px(n)
        tip = f"{n}: {count[n]} papers, {G.degree(n)} co-authors among the most active"
        body += link(f"author/{slug(n)}.html", f"<circle cx='{x:.1f}' cy='{y:.1f}' r='{rad(n):.1f}' fill='{colr(n)}' stroke='{SURFACE}' stroke-width='2' class='node'><title>{esc(tip)}</title></circle>", n)
    # label the most prolific author in each of the larger groups
    labelled = []
    for c in comms[:8]:
        if len(c) < 3:
            continue
        n = max(c, key=lambda n: count[n])
        x, y = px(n)
        r = rad(n)
        anchor = "start" if x < W - 220 else "end"
        dx = r + 6 if anchor == "start" else -(r + 6)
        wtxt = len(n) * 7.6
        box = (x + dx, x + dx + wtxt) if anchor == "start" else (x + dx - wtxt, x + dx)
        if any(box[0] < bx1 + 8 and bx0 < box[1] + 8 and abs(y - ly) < 22 for bx0, bx1, ly in labelled):
            continue
        labelled.append((box[0], box[1], y))
        body += t(x + dx, y + 4, esc(n), 13, INK, anchor, 700, f"paint-order='stroke' stroke='{PAPER}' stroke-width='5' stroke-linejoin='round'")
    groups = [{"size": len(c), "lead": max(c, key=lambda n: count[n]),
               "papers": len({p["k"] for p in papers if set(p.get("a", [])) & set(c)})} for c in comms[:8]]
    return svg(W, H, body, "Co-author network of the most active authors", "", 900), {"nodes": len(G), "edges": G.number_of_edges(), "groups": groups}


def top_authors(papers, B):
    count = collections.Counter(a for p in papers for a in p.get("a", []))
    years = list(range(2010, B + 1))
    rows = ""
    data = []
    for i, (a, n) in enumerate(count.most_common(10)):
        per = collections.Counter(p["y"] for p in papers if a in p.get("a", []) and p.get("y"))
        vals = [per[y] for y in years]
        mx = max(vals + [1])
        sp = smooth([(k * 120 / (len(years) - 1), 26 - 22 * v / mx) for k, v in enumerate(vals)])
        first = min(per) if per else ""
        rows += (f"<li class='st-author'><span class='st-rank'>{i + 1}</span>"
                 f"<a class='st-name' href='author/{slug(a)}.html'>{esc(a)}</a>"
                 + svg(122, 28, f"<path d='{sp}' fill='none' stroke='{VIO}' stroke-width='2'/>", f"Papers per year by {a}", "st-spark")
                 + f"<span class='st-n'>{n}</span></li>")
        data.append({"author": a, "papers": n, "first": first})
    return f"<ol class='st-authors'>{rows}</ol>", data


def swarm(papers, B):
    years = list(range(2010, B + 1))
    rnd = random.Random(11)
    W, H = 600, 340
    cap = 12
    sx = lambda i: 44 + i * (W - 70) / (len(years) - 1)
    sy = lambda v: 300 - v / cap * 270
    body = ""
    for v in range(2, cap + 1, 2):
        body += f"<line x1='44' x2='{W - 20}' y1='{sy(v):.1f}' y2='{sy(v):.1f}' stroke='{RULE}'/>" + t(34, sy(v) + 4, v if v < cap else f"{cap}+", 12, MUTED, "end")
    med = []
    for i, y in enumerate(years):
        ns = sorted(len(p["a"]) for p in papers if p.get("y") == y and p.get("a"))
        if not ns:
            med.append(None); continue
        med.append(ns[len(ns) // 2] if len(ns) % 2 else (ns[len(ns) // 2 - 1] + ns[len(ns) // 2]) / 2)
        for n in ns:
            body += f"<circle cx='{sx(i) + rnd.uniform(-10, 10):.1f}' cy='{sy(min(n, cap)) + rnd.uniform(-4, 4):.1f}' r='2.4' fill='{VIO}' fill-opacity='0.4'/>"
    pts = [(sx(i), sy(m)) for i, m in enumerate(med) if m is not None]
    body += f"<path d='{smooth(pts)}' fill='none' stroke='{PINK}' stroke-width='3'/>"
    body += t(pts[-1][0] - 4, pts[-1][1] - 14, f"median {med[-1]:g} authors", 13, "#D6336C", "end", 700, f"paint-order='stroke' stroke='{PAPER}' stroke-width='5'")
    for i, y in enumerate(years):
        if i in (0, len(years) - 1) or y % 4 == 2:
            body += t(sx(i), H - 8, y, 12, MUTED, "middle")
    return svg(W, H, body, "Authors per paper over time", "", 480), {y: m for y, m in zip(years, med)}


TERMS = [("SVM", r"\bsvms?\b|support vector", "#9AA1B9"), ("CRF", r"\bcrfs?\b|conditional random field", "#6B7190"),
         ("CNN", r"\bcnns?\b|convolutional", "#14B8A6"), ("LSTM and RNN", r"\b(bi-?)?lstms?\b|\brnns?\b|recurrent neural", "#2BB3E0"),
         ("BERT", r"\w*bert\w*", "#3D33E0"), ("Transformer", r"transformer", "#8B5CF6"),
         ("LLM", r"\bllms?\b|large language model", "#FF5C93"), ("Prompting", r"prompt", "#F5A524")]


def bump(papers, B):
    rx = [(n, re.compile(r, re.I), c) for n, r, c in TERMS]
    years = []
    share = {}
    for y in range(2008, B + 1):
        abs_ = [p["ab"] for p in papers if p.get("ab") and p.get("y") in (y - 1, y)]
        if len(abs_) < 20:
            continue
        years.append(y)
        share[y] = {n: sum(bool(r.search(a)) for a in abs_) / len(abs_) for n, r, _ in rx}
    ranks = {y: {n: i for i, n in enumerate(sorted(share[y], key=lambda n: -share[y][n]))} for y in years}
    W, H = 1248, 420
    n = len(years)
    sx = lambda i: 90 + i * (W - 260) / max(1, n - 1)
    sy = lambda r: 30 + r * 46
    body = "".join(t(60, sy(r) + 4, f"#{r + 1}", 12, MUTED, "end") for r in range(len(TERMS)))
    for name, _, c in rx:
        pts = [(sx(i), sy(ranks[y][name])) for i, y in enumerate(years)]
        bold = name in ("LLM", "BERT", "CNN")
        g = f"<path d='{smooth(pts)}' fill='none' stroke='{c}' stroke-width='{5 if bold else 3}' stroke-linecap='round' stroke-opacity='{1 if bold else 0.8}'/>"
        g += "".join(f"<circle cx='{x:.1f}' cy='{y_:.1f}' r='4.5' fill='{c}' stroke='{PAPER}' stroke-width='1.5'><title>{name}, {years[i]}: in {share[years[i]][name]:.0%} of abstracts</title></circle>" for i, (x, y_) in enumerate(pts))
        g += t(pts[-1][0] + 14, pts[-1][1] + 5, name, 14, INK, "start", 700)
        body += f"<g class='hov'>{g}</g>"
    for i, y in enumerate(years):
        if y % 2 == 0 or i == n - 1:
            body += t(sx(i), H - 4, y, 12, MUTED, "middle")
    return svg(W, H, body, "Rank of method words in abstracts per year", "", 900), {y: share[y] for y in years}


def lorenz(repos):
    d = sorted(r.get("downloads", 0) for r in repos)
    tot = sum(d) or 1
    n = len(d)
    top1 = sum(d[-max(1, n // 100):]) / tot
    W, H, x0, y0, s = 400, 340, 44, 16, 270
    body = f"<rect x='{x0}' y='{y0}' width='{s}' height='{s}' fill='none' stroke='{RULE}'/>"
    body += f"<line x1='{x0}' y1='{y0 + s}' x2='{x0 + s}' y2='{y0}' stroke='{MUTED}' stroke-dasharray='4 4' stroke-opacity='0.6'/>"
    pts, acc = [], 0
    step = max(1, n // 200)
    for i, v in enumerate(d):
        acc += v
        if i % step == 0 or i == n - 1:
            pts.append((x0 + s * (i + 1) / n, y0 + s - s * acc / tot))
    pts = [(x0, y0 + s)] + pts
    poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    body += f"<polygon points='{poly} {x0 + s},{y0 + s}' fill='{LILAC}' fill-opacity='0.35'/><polyline points='{poly}' fill='none' stroke='{NIL}' stroke-width='3'/>"
    yk = y0 + s * top1
    body += f"<circle cx='{x0 + s * 0.99:.1f}' cy='{yk:.1f}' r='6' fill='{PINK}'/>"
    body += t(x0 + 12, y0 + 26, "The top 1% of repos get", 13, INK, "start", 600) + t(x0 + 12, y0 + 46, f"{top1:.0%} of all downloads", 15, "#D6336C", "start", 700)
    body += t(x0 + s / 2, H - 6, "repos, least to most downloaded", 12, MUTED, "middle")
    body += t(x0 - 12, y0 + s / 2, "share of downloads", 12, MUTED, "middle", 400, f"transform='rotate(-90 {x0 - 12} {y0 + s / 2})'")
    return svg(W, H, body, "Concentration of downloads across repos"), top1


def licence_cat(l) -> str:
    l = (" ".join(l) if isinstance(l, list) else (l or "")).lower().strip()
    if not l:
        return "none"
    if "nc" in re.split(r"[-_ ]", l):
        return "nc"
    if re.search(r"apache|mit|bsd|cc-by|cc0|gpl|lgpl|agpl|mpl|openrail|unlicense|odc|pddl|wtfpl|afl|artistic|cc-by-sa|ecl|isc", l):
        return "open"
    return "other"


def licences(datasets, models):
    cats = [("open", GREEN, "Open"), ("nc", AMBER, "Non-commercial"), ("none", RED, "No licence"), ("other", LILAC, "Other or custom")]
    W, H = 400, 340
    body, data = "", {}
    for r, (name, items) in enumerate((("Datasets", datasets), ("Models", models))):
        c = collections.Counter(licence_cat(i.get("license")) for i in items)
        pct = largest_remainder({k: c[k] for k, *_ in cats})
        data[name] = pct
        y = 26 + r * 96
        body += t(0, y, name, 15, INK, "start", 700)
        x = 0.0
        for k, col, lab in cats:
            w = pct[k] / 100 * W
            if w <= 0:
                continue
            fg = "#1C2240"
            body += f"<rect x='{x:.1f}' y='{y + 12}' width='{max(1, w - 3):.1f}' height='34' rx='5' fill='{col}'><title>{lab}: {pct[k]}%</title></rect>"
            if w > 42:
                body += t(x + 10, y + 34, f"{pct[k]}%", 13, fg if col != RED else "#FFFFFF", "start", 700)
            x += w
    for i, (k, col, lab) in enumerate(cats):
        body += f"<rect x='{(i % 2) * 200}' y='{228 + (i // 2) * 28}' width='14' height='14' rx='3' fill='{col}'/>" + t((i % 2) * 200 + 22, 240 + (i // 2) * 28, lab, 13, INK)
    gated = sum(1 for d in datasets if d.get("gated"))
    body += t(0, 324, f"{gated} datasets are gated behind an agreement.", 13, MUTED)
    return svg(W, H, body, "Licences of datasets and models"), data


def uploaders(repos):
    c = collections.Counter(r["id"].split("/")[0] for r in repos if "/" in r.get("id", ""))
    rows = c.most_common(7)
    W, H = 400, 340
    mx = rows[0][1] if rows else 1
    body = ""
    for i, (n, v) in enumerate(rows):
        y = 10 + i * 46
        body += link(f"https://huggingface.co/{n}", t(0, y + 14, esc(n), 14, INK, "start", 600)
                     + f"<rect x='0' y='{y + 22}' width='{max(4, v / mx * (W - 60)):.1f}' height='10' rx='5' fill='{PINK if i == 0 else VIO}'/>"
                     + t(W, y + 32, v, 13, INK, "end", 700), f"{n} on Hugging Face")
    return svg(W, H, body, "Owners with the most Bangla repos"), rows


def funnel(repos):
    total = len(repos)
    ax = sum(1 for r in repos if r.get("arxiv"))
    ours = sum(1 for r in repos if r.get("papers"))
    rows = [(f"{fmt(total)} Bangla repos on Hugging Face", total, LILAC), (f"{fmt(ax)} cite an arXiv paper", ax, VIO),
            (f"{fmt(ours)} link to a paper in this list", ours, PINK)]
    W, H = 1248, 150
    body = ""
    for i, (l, v, c) in enumerate(rows):
        w = max(8, v / max(1, total) * (W - 420))
        body += f"<rect x='0' y='{i * 48}' width='{w:.1f}' height='34' rx='6' fill='{c}'/>" + t(w + 16, i * 48 + 23, l, 16, INK, "start", 700)
    return svg(W, H, body, "How many repos link back to papers", "", 640), {"repos": total, "arxiv": ax, "in_list": ours}


def agreement(labels, names):
    inc = [x for x in labels if x.get("include")]
    per = collections.defaultdict(lambda: [0, 0])
    conf, review = [], 0
    for x in inc:
        task = x.get("labels", {}).get("task")
        votes = list(x.get("votes", {}).get("task", {}).values())
        if task and votes:
            per[task][1] += 1
            per[task][0] += len(set(votes)) == 1
        p = x.get("probabilities", {}).get("task", {})
        if task and p:
            conf.append(p.get(task, 0))
        review += bool(x.get("review"))
    rows = sorted(((k, 100 * a / n, n) for k, (a, n) in per.items() if n >= 15 and k != "other"), key=lambda r: -r[1])
    W = 640
    H = len(rows) * 38 + 40
    x0 = 250
    lo = min(50, int(min((r[1] for r in rows), default=50) // 10 * 10))
    sx = lambda v: x0 + (v - lo) / (100 - lo) * (W - x0 - 60)
    body = ""
    for v in range(lo, 101, 25 if lo <= 50 else 10):
        body += f"<line x1='{sx(v):.1f}' x2='{sx(v):.1f}' y1='0' y2='{len(rows) * 38}' stroke='{RULE}'/>" + t(sx(v), len(rows) * 38 + 18, f"{v}%", 12, MUTED, "middle")
    for i, (k, v, n) in enumerate(rows):
        y = 18 + i * 38
        c = GREEN if v >= 85 else (AMBER if v >= 70 else RED)
        body += link(f"index.html#task={k}", t(x0 - 14, y + 5, esc(names.get(k, k)), 13, INK, "end")
                     + f"<line x1='{sx(lo):.1f}' x2='{sx(v):.1f}' y1='{y}' y2='{y}' stroke='{c}' stroke-width='3'/><circle cx='{sx(v):.1f}' cy='{y}' r='7' fill='{c}'><title>{esc(names.get(k, k))}: all three agreed on {v:.0f}% of {n} papers</title></circle>"
                     + t(sx(v) + 14, y + 5, f"{v:.0f}%", 13, INK, "start", 700))
    agree_svg = svg(W, H, body, "How often all three models chose the same task", "", 520)
    # confidence histogram
    bins = [0] * 10
    for p in conf:
        bins[min(9, int(p * 10))] += 1
    W2, H2 = 480, 340
    mx = max(bins + [1])
    bw = W2 / 10
    hb = ""
    for i, b in enumerate(bins):
        h = b / mx * 260
        c = RED if i < 5 else (AMBER if i < 8 else NIL)
        hb += f"<rect x='{i * bw + 3:.1f}' y='{290 - h:.1f}' width='{bw - 6:.1f}' height='{max(1, h):.1f}' rx='3' fill='{c}'><title>{i * 10}% to {i * 10 + 10}%: {b} papers</title></rect>"
        hb += t(i * bw + bw / 2, 310, f"{i * 10}", 11, MUTED, "middle")
    hi = sum(1 for p in conf if p >= 0.9) / max(1, len(conf))
    hb += t(W2, 334, "confidence in the chosen task, %", 12, MUTED, "end")
    hb += t(10, 24, f"{hi:.0%} of papers above 90%", 15, INK, "start", 700)
    hb += t(10, 44, f"{review / max(1, len(inc)):.0%} flagged for review", 13, "#C2333B", "start", 600)
    return agree_svg, svg(W2, H2, hb, "Confidence of the task labels"), {"agreement": {k: v for k, v, _ in rows}, "above_90": hi, "review_share": review / max(1, len(inc))}


# ------------------------------------------------------------------ page

def fig(title, note, body, cls=""):
    return (f"<figure class='st-fig {cls}'><figcaption><span class='st-fig-title'>{title}</span>"
            f"<span class='st-fig-note'>{note}</span></figcaption><div class='st-scroll'>{body}</div></figure>")


def section(sid, title, lede, inner):
    return (f"<section class='st-sec' id='{sid}' aria-labelledby='{sid}-h'><h2 id='{sid}-h'>{title}</h2>"
            f"<p class='st-lede'>{lede}</p>{inner}</section>")


def legend(items):
    return "<div class='st-legend'>" + "".join(f"<span><i style='background:{c}'></i>{esc(l)}</span>" for l, c in items) + "</div>"


def build():
    P, datasets, models, labels, names = load()
    papers = [p for p in P["papers"] if p.get("role") != "passing"]
    B = last_full_year(papers)
    repos = datasets + models
    years = [p["y"] for p in papers if p.get("y")]
    authors = {a for p in papers for a in p.get("a", [])}
    cnt = collections.Counter(years)
    growth = (cnt[B] - cnt[B - 1]) / max(1, cnt[B - 1])
    recent = sum(v for y, v in cnt.items() if y >= B - 4) / max(1, len(years))

    flow, flow_d = era_flow(papers, names, B)
    tot = collections.Counter(p["task"] for p in papers if p.get("task") and p["task"] != "other")
    top = [k for k, _ in tot.most_common(8)]
    flow_leg = legend([(names.get(k, k), PALETTE[i]) for i, k in enumerate(top)] + [("Other tasks", PALETTE[9])])
    sl, sl_d = slope(papers, names, B)
    ro, ro_d = roles(papers, B)
    gp, gap_notes, gap_d = gap(papers, datasets, models, names)
    wp, wp_d = waffle("Papers", papers, "mod")
    wd, wd_d = waffle("Datasets", datasets, "mod")
    wm, wm_d = waffle("Models", models, "mod")
    rl, rl_d = release(papers, B)
    tm, tm_d = treemap(papers)
    ca, ca_d = calendar(papers, B)
    stx, st_d = shared_tasks(papers, B)
    nw, nw_d = network(papers)
    au, au_d = top_authors(papers, B)
    sw, sw_d = swarm(papers, B)
    bp, bp_d = bump(papers, B)
    lz, top1 = lorenz(repos)
    li, li_d = licences(datasets, models)
    up, up_d = uploaders(repos)
    fu, fu_d = funnel(repos)
    ag, hi_, ag_d = agreement(labels, names)

    def big(n, l, cls=""):
        return f"<div class='st-big {cls}'><span class='st-big-n'>{n}</span><span class='st-big-l'>{l}</span></div>"
    hero_nums = (big(fmt(len(papers)), "papers") + big(fmt(len(datasets)), "datasets") + big(fmt(len(models)), "models")
                 + big(fmt(len(authors)), "authors") + big(f"{min(years)}–{B}", "years covered")
                 + big(f"{recent:.0%}", f"of all papers came out in {B - 4} to {B}", "is-up"))
    notes = "".join(f"<li>{esc(n)}</li>" for n in gap_notes)
    content = (
        section("growth", "Growth", "Bangla NLP was a handful of papers a year for two decades. Each era since has been larger than the last, and the mix of topics has changed with it.",
                fig("Papers by task, era by era", "Each column is one era, drawn to scale. Ribbons follow a task from one era to the next. Select a ribbon to see its papers.", flow + flow_leg, "is-wide")
                + "<div class='st-two'>" + fig("Which tasks are rising", f"Share of all papers in {sl_d['from']} and in {sl_d['to']}.", sl)
                + fig("Bangla alone, or one of many", "Share of papers where Bangla is the main language, one of a few, or one of many.", ro) + "</div>")
        + section("gap", "The resource gap", "The same tasks counted three ways. Where the papers column is thick and the datasets column is thin, researchers are short of open data.",
                  fig("Papers, datasets and models per task", "Each ribbon follows one task from papers to datasets to models. Select a bar to open that list.", gp + (f"<ul class='st-notes'>{notes}</ul>" if notes else ""), "is-wide")
                  + "<figure class='st-fig is-wide'><figcaption><span class='st-fig-title'>What kind of data</span><span class='st-fig-note'>Each square is 1% of the entries.</span></figcaption>"
                  + f"<div class='st-waffles'>{wp}{wd}{wm}</div>" + legend([(l, c) for _, c, l in MOD]) + "</figure>")
        + section("publishing", "Publishing", "How often papers give something back to the field, where they appear, and when in the year they arrive.",
                  "<div class='st-two'>" + fig("Papers that release something", "Share of papers each year that release a dataset or a tool.", rl)
                  + fig("Where papers are published", "Area is the number of papers in each venue family.", tm) + "</div>"
                  + "<div class='st-two'>" + fig("When papers arrive", "ACL Anthology papers by month of the event. Darker means more papers.", ca)
                  + fig("Shared tasks", "Papers written for a shared task, by year. Select a bar to see them.", stx) + "</div>")
        + section("people", "People", "Who writes Bangla NLP, and who writes it together.",
                  fig("Who works with whom", f"The largest connected group among the 90 most active authors. A line joins two authors who share a paper; circle size is their number of papers, colour is their group. Select an author to see their papers.", nw, "is-wide")
                  + "<div class='st-two'>" + fig("Most active authors", "Papers in this list, with papers per year since 2010.", au)
                  + fig("Bigger teams", "Authors per paper. Each dot is one paper; the line is the median.", sw) + "</div>")
        + section("methods", "Methods", "The words abstracts use show each era of methods taking over from the last.",
                  fig("The vocabulary shift", "Rank of each method word by the share of abstracts that mention it, over two-year windows.", bp, "is-wide"))
        + section("hub", "Hugging Face", "How Bangla datasets and models are shared, licensed and used.",
                  "<div class='st-three'>" + fig("Downloads are concentrated", "Share of all downloads against share of repos.", lz)
                  + fig("Licences", "Open, non-commercial, missing or custom.", li) + fig("Top uploaders", "Owners with the most Bangla repos.", up) + "</div>"
                  + fig("Do repos point back to papers?", "Most Bangla repos on the Hub name no paper at all.", fu, "is-wide"))
        + section("labels", "Label quality", "Three decision models label every paper. This is how often they agree, and how sure the final labels are.",
                  "<div class='st-two is-uneven'>" + fig("Agreement by task", "Share of papers where all three models chose the same task.", ag)
                  + fig("Confidence", "Confidence of the final task label across all papers.", hi_) + "</div>")
    )
    page = f"""<section class="hero st-hero" aria-labelledby="hero-title">
    <div class="hero-in">
      HERO_MARK
      <h1 class="hero-title" id="hero-title"><span class="hl-g">Bangla</span> <span class="hl-r">NLP</span>, in numbers</h1>
      <p class="hero-lede">What three decades of Bangla language research looks like, counted from every paper, dataset and model in this list. Recomputed with every monthly update.</p>
      <div class="st-bigs">{hero_nums}</div>
    </div>
  </section>
</header>
<nav class="st-nav" aria-label="Sections of this page">
  <a href="#growth">Growth</a><a href="#gap">The resource gap</a><a href="#publishing">Publishing</a><a href="#people">People</a><a href="#methods">Methods</a><a href="#hub">Hugging Face</a><a href="#labels">Label quality</a>
</nav>
<main class="st-main" id="results">
{content}
<p class="st-source">Numbers from {fmt(len(papers))} papers, {fmt(len(datasets))} datasets and {fmt(len(models))} models, updated {P['meta']['month']}. <a href="stats.json">Download every number as JSON</a>.</p>
</main>
"""
    numbers = {"updated": P["meta"]["month"], "papers": len(papers), "datasets": len(datasets), "models": len(models),
               "authors": len(authors), "recent_share": recent, "first_year": min(years), "last_full_year": B, "growth": growth,
               "eras": flow_d, "task_share": sl_d, "roles": ro_d, "resource_gap": gap_d,
               "data_kind": {"papers": wp_d, "datasets": wd_d, "models": wm_d}, "release": rl_d, "venues": tm_d,
               "acl_months": ca_d, "shared_tasks": st_d, "network": nw_d, "top_authors": au_d, "median_authors": sw_d,
               "method_words": bp_d, "top1_download_share": top1, "licences": li_d, "uploaders": up_d,
               "paper_links": fu_d, "labels": ag_d}
    return page, numbers


def main() -> int:
    page, numbers = build()
    src = (SITE / "index.html").read_text(encoding="utf-8")
    mark = re.search(r'<svg class="hero-mark".*?</svg>', src, re.S).group(0)
    a = src.index('<section class="hero"')
    b = src.index('<footer class="site-footer">')
    out = src[:a] + page.replace("HERO_MARK", mark) + "\n" + src[b:]
    out = re.sub(r"<title>.*?</title>", "<title>Stats - Awesome Bangla NLP</title>", out, count=1, flags=re.S)
    out = re.sub(r'<meta name="description" content="[^"]*">',
                 '<meta name="description" content="Bangla (Bengali) NLP in numbers: growth by task, the gap between papers, datasets and models, venues, authors, method trends and Hugging Face licences.">', out, count=1)
    out = out.replace('<a href="index.html" aria-current="page">Papers</a>', '<a href="index.html">Papers</a>')
    out = out.replace('<a href="stats.html">Stats</a>', '<a href="stats.html" aria-current="page">Stats</a>', 1)
    out = out.replace('<a class="skip" href="#results">Skip to results</a>', '<a class="skip" href="#results">Skip to the numbers</a>')
    v = (re.search(r'style\.css\?v=([\w.-]+)', src) or [None, "dev"])[1]
    out = re.sub(r'\s*<script src="app\.js[^"]*" defer></script>', f'\n<script src="stats.js?v={v}" defer></script>', out)
    (SITE / "stats.html").write_text(out, encoding="utf-8")
    (SITE / "stats.json").write_text(json.dumps(numbers, ensure_ascii=False, default=str, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote site/stats.html and site/stats.json ({numbers['papers']} papers, {numbers['datasets']} datasets, {numbers['models']} models)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
