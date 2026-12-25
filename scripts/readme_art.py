#!/usr/bin/env python3
"""Draw the README artwork as plain SVG paths (no fonts needed to view).

Run locally only when the artwork's wording or layout changes; the monthly
workflow only redraws the hero's bar chart (see build_site.py), using the
digit outlines saved in assets/digits.json.

Needs:  pip install fonttools uharfbuzz
Fonts (all SIL Open Font License):
    Kalpurush (Bangla), Hind 500/600, Literata 400 and Righteous 400 (.woff or .ttf)

Usage:
    python3 scripts/readme_art.py --kalpurush kalpurush.ttf \\
        --hind500 hind-latin-500-normal.woff --hind600 hind-latin-600-normal.woff \\
        --literata literata-latin-400-normal.woff --righteous righteous-latin-400-normal.woff
"""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

# The brand lives on a dark band (as in the site's header and footer), so both
# variants are dark; the light one sits a shade lighter to suit GitHub's light theme.
THEMES = {
    "light": {"card": "#11142B", "edge": "#11142B", "ink": "#FFFFFF", "muted": "#B6BAD6",
              "nil": "#B9B4FF", "bar": "#7F78E8", "halud": "#FF5C93", "box": "#1B1F3D"},
    "dark": {"card": "#0C0F22", "edge": "#262B52", "ink": "#FFFFFF", "muted": "#B6BAD6",
             "nil": "#B9B4FF", "bar": "#6F68D8", "halud": "#FF5C93", "box": "#171B36"},
}

SHAPLA_PETALS = ["M50 54 C40 40 42 22 50 10 C58 22 60 40 50 54 Z", "M50 54 C34 50 22 38 18 26 C32 26 46 36 50 54 Z",
                 "M50 54 C66 50 78 38 82 26 C68 26 54 36 50 54 Z", "M50 56 C34 62 18 62 8 54 C20 46 38 46 50 56 Z",
                 "M50 56 C66 62 82 62 92 54 C80 46 62 46 50 56 Z"]


def shapla(x: float, y: float, size: float) -> str:
    """The logo mark (dark-background version), drawn in a size x size box."""
    k = size / 100
    dots = "".join(f'<circle cx="{cx}" cy="{cy}" r="4.5" fill="#FFFFFF"/>'
                   for cx, cy in ((50, 10), (18, 26), (82, 26), (8, 54), (92, 54)))
    return (f'<g transform="translate({r(x)} {r(y)}) scale({k:.4f})">'
            f'<g fill="none" stroke="#B9B4FF" stroke-width="5" stroke-linejoin="round">'
            + "".join(f'<path d="{d}"/>' for d in SHAPLA_PETALS) +
            '</g><path d="M14 76 H86" stroke="#FFFFFF" stroke-width="5" stroke-linecap="round"/>'
            '<path d="M30 86 H70" stroke="#FFFFFF" stroke-width="5" stroke-linecap="round"/>'
            f'<circle cx="50" cy="55" r="7" fill="#FF5C93"/>{dots}</g>')


class Face:
    """A font that can shape a string with HarfBuzz and emit it as an SVG path."""

    def __init__(self, path: str):
        tt = TTFont(path)
        tt.flavor = None
        buf = io.BytesIO()
        tt.save(buf)
        data = buf.getvalue()
        self.tt = TTFont(io.BytesIO(data))
        self.glyphs = self.tt.getGlyphSet()
        self.order = self.tt.getGlyphOrder()
        self.upem = self.tt["head"].unitsPerEm
        self.hb = hb.Font(hb.Face(hb.Blob(data)))

    def run(self, text: str):
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(self.hb, buf, {"kern": True, "liga": True})
        return list(zip(buf.glyph_infos, buf.glyph_positions))

    def width(self, text: str, size: float) -> float:
        return sum(p.x_advance for _, p in self.run(text)) * size / self.upem

    def path(self, text: str, x: float, y: float, size: float) -> str:
        s = size / self.upem
        out = []
        cx = 0
        for info, pos in self.run(text):
            pen = SVGPathPen(self.glyphs, ntos=r)
            ox = x + (cx + pos.x_offset) * s
            oy = y - pos.y_offset * s
            self.glyphs[self.order[info.codepoint]].draw(TransformPen(pen, (s, 0, 0, -s, ox, oy)))
            cmd = pen.getCommands()
            if cmd:
                out.append(cmd)
            cx += pos.x_advance
        return "".join(out)


def text(face: Face, s: str, x: float, y: float, size: float, fill: str, anchor: str = "start") -> str:
    if anchor == "middle":
        x -= face.width(s, size) / 2
    elif anchor == "end":
        x -= face.width(s, size)
    return f'<path fill="{fill}" d="{face.path(s, x, y, size)}"/>'


def r(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".")


# ------------------------------------------------------------------ hero

HERO_W, HERO_H = 1280, 400
CHART = {"x0": 836, "x1": 1216, "top": 120, "base": 300, "label_y": 326}


def hero(f: dict, t: dict) -> str:
    rg, h5, lit = f["rg"], f["h5"], f["lit"]
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{HERO_W}" height="{HERO_H}" '
        f'viewBox="0 0 {HERO_W} {HERO_H}" role="img" aria-labelledby="t d">',
        '<title id="t">Awesome Bangla NLP</title>',
        '<desc id="d">The Awesome Bangla NLP logo, a water lily drawn as a small network, with a chart of '
        'Bangla NLP papers per year. Papers, datasets and models, sorted by task and refreshed every month.</desc>',
        f'<rect x="0.5" y="0.5" width="{HERO_W - 1}" height="{HERO_H - 1}" rx="16" '
        f'fill="{t["card"]}" stroke="{t["edge"]}"/>',
        shapla(60, 92, 140),
        text(rg, "Awesome", 226, 160, 64, t["ink"]),
        text(rg, "Bangla NLP", 226, 226, 64, t["nil"]),
        text(lit, "Bangla NLP papers, datasets and models from the", 64, 314, 23, t["muted"]),
        text(lit, "ACL Anthology, OpenReview, arXiv and Hugging Face.", 64, 346, 23, t["muted"]),
        text(h5, "Papers per year", CHART["x0"], CHART["top"] - 22, 18, t["ink"]),
        "<!-- BARS:START --><!-- BARS:END -->",
        "</svg>",
    ]
    return "\n".join(parts)


# ------------------------------------------------------------------ pipeline

PIPE_W, PIPE_H = 1280, 250
STEPS = [
    ("Two sources", ["ACL Anthology export and", "an OpenReview search"]),
    ("Bangla filter", ["Keyword match, then", "duplicates removed"]),
    ("Decision models", ["Three models label task,", "data and contribution"]),
    ("Merged labels", ["Averaged into this list", "and the search website"]),
]


def pipeline(f: dict, t: dict) -> str:
    h5, h6, lit, rg = f["h5"], f["h6"], f["lit"], f["rg"]
    bw, bh, top = 262, 150, 50
    gap = (PIPE_W - 80 - bw * len(STEPS)) / (len(STEPS) - 1)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{PIPE_W}" height="{PIPE_H}" '
        f'viewBox="0 0 {PIPE_W} {PIPE_H}" role="img" aria-labelledby="t d">',
        '<title id="t">How the list is made</title>',
        '<desc id="d">Four steps: the ACL Anthology BibTeX export and an OpenReview search, a Bangla keyword filter with duplicates removed, '
        'three decision models that label each paper, and merged labels that build the README and website.</desc>',
        f'<rect x="0.5" y="0.5" width="{PIPE_W - 1}" height="{PIPE_H - 1}" rx="16" '
        f'fill="{t["card"]}" stroke="{t["edge"]}"/>',
    ]
    for i, (title, lines) in enumerate(STEPS):
        x = 40 + i * (bw + gap)
        parts.append(f'<rect x="{r(x)}" y="{top}" width="{bw}" height="{bh}" rx="8" '
                     f'fill="{t["box"]}" stroke="{t["edge"]}"/>')
        parts.append(f'<circle cx="{r(x + 34)}" cy="{top + 36}" r="15" fill="{t["halud"] if i == len(STEPS) - 1 else t["nil"]}"/>')
        parts.append(text(h6, str(i + 1), x + 34, top + 43, 19, t["card"], "middle"))
        parts.append(text(rg, title, x + 60, top + 44, 24, t["ink"]))
        for j, ln in enumerate(lines):
            parts.append(text(lit, ln, x + 24, top + 88 + j * 28, 18, t["muted"]))
        if i < len(STEPS) - 1:
            ax0, ax1, ay = x + bw + 10, x + bw + gap - 10, top + bh / 2
            parts.append(f'<path d="M{r(ax0)} {r(ay)}H{r(ax1 - 6)}" stroke="{t["nil"]}" stroke-width="2.5" fill="none"/>')
            parts.append(f'<path d="M{r(ax1)} {r(ay)}l-11 -7v14z" fill="{t["nil"]}"/>')
    parts.append("</svg>")
    return "\n".join(parts)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kalpurush", required=True)
    ap.add_argument("--hind500", required=True)
    ap.add_argument("--hind600", required=True)
    ap.add_argument("--literata", required=True)
    ap.add_argument("--righteous", required=True, help="Righteous 400, the logo's typeface")
    a = ap.parse_args()
    f = {"bn": Face(a.kalpurush), "h5": Face(a.hind500), "h6": Face(a.hind600), "lit": Face(a.literata),
         "rg": Face(a.righteous)}

    ASSETS.mkdir(exist_ok=True)
    for name, t in THEMES.items():
        (ASSETS / f"hero-{name}.svg").write_text(hero(f, t), encoding="utf-8")
        (ASSETS / f"pipeline-{name}.svg").write_text(pipeline(f, t), encoding="utf-8")

    # Digit outlines at 1 unit = 1px for a 16px label, so build_site.py can
    # draw year labels without fonts.
    size = 16
    digits = {}
    for d in "0123456789":
        digits[d] = {"d": f["h5"].path(d, 0, 0, size), "w": round(f["h5"].width(d, size), 2)}
    (ASSETS / "digits.json").write_text(json.dumps({"size": size, "glyphs": digits, "chart": CHART,
                                                     "themes": THEMES}), encoding="utf-8")
    print("Wrote assets/hero-*.svg, assets/pipeline-*.svg, assets/digits.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
