"""One name per person. Spellings that differ only in dots, accents, spacing or "Md" forms are one person;
other variants are listed in bibtex/author_aliases.json as {"variant": "name to use"}."""
from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ALIASES = Path(__file__).resolve().parent.parent / "bibtex" / "author_aliases.json"


def ascii_words(s: str) -> list[str]:
    s = "".join(c for c in unicodedata.normalize("NFKD", s.lower()) if not unicodedata.combining(c))
    for a, b in (("ı", "i"), ("ł", "l"), ("ø", "o"), ("đ", "d"), ("ß", "ss"), ("æ", "ae")):   # as in site/common.js
        s = s.replace(a, b)
    return re.sub(r"[^\w]+", " ", re.sub(r"\b0\d{3}\b", " ", s)).split()


def key(name: str) -> str:
    out, run = [], ""
    for w in ascii_words(name):
        if len(w) == 1:                      # A. K. M. and AKM are the same initials
            run += w
            continue
        if run:
            out.append(run)
            run = ""
        out.append("md" if w in ("mohd",) else w)
    if run:
        out.append(run)
    return " ".join(out)


def tidy(name: str) -> str:
    name = re.sub(r"\s*\b0\d{3}\b", "", unicodedata.normalize("NFC", name)).replace("‐", "-").strip(" ,;*")
    if name.isupper() or name.islower():
        name = name.title()
    return re.sub(r"\bMD\b\.?", "Md", re.sub(r"\s+", " ", name))


def canonical(lists: list[list[str]]) -> dict[str, str]:
    """{name as printed: name to show} over all author lists."""
    alias = json.loads(ALIASES.read_text(encoding="utf-8")) if ALIASES.exists() else {}
    akey = {key(tidy(k)): key(tidy(v)) for k, v in alias.items()}
    akey = {k: v for k, v in akey.items() if k != v}
    prefer = {key(tidy(v)): v for v in alias.values()}
    forms, where = defaultdict(Counter), {}
    for names in lists:
        for n in names:
            t = tidy(n)
            k = key(t)
            k = akey.get(k, k)
            where[n] = k
            forms[k][t] += 1
    show = {k: prefer.get(k) or max(c, key=lambda t: (c[t], not t.isascii(), len(t))) for k, c in forms.items()}
    page: dict[str, str] = {}                # two spellings that share a page address are one person
    for k, c in sorted(forms.items(), key=lambda x: -sum(x[1].values())):
        show[k] = page.setdefault(slug(show[k]), show[k])
    return {n: show[k] for n, k in where.items()}


def slug(name: str) -> str:
    return "-".join(ascii_words(name)) or "author"
