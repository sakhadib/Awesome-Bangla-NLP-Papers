"""What an author page shows from ORCID, for readers and for search engines."""
from __future__ import annotations

import html
import re

esc = lambda s: html.escape(str(s if s is not None else ""), quote=True)
SHORT = 420
ORCID_BASE_URL = "https://orcid.org/"
ID_NAMES = {"scopus author id": "Scopus", "researcherid": "Web of Science", "loop profile": "Loop", "scopus": "Scopus"}


def a(url: str, name: str) -> str:
    # Identifier lookups should not replace the researcher's current page.
    external = bool(re.match(r"^https?://(?:www\.)?(?:orcid\.org|openalex\.org)(?:[/?#]|$)", url, re.I))
    attrs = 'target="_blank" rel="noopener noreferrer"' if external else 'rel="noopener"'
    return f'<a href="{esc(url)}" {attrs}>{esc(name)}</a>'


def span(r: dict) -> str:
    lo, hi = r.get("from"), r.get("to")
    if lo and hi:
        return str(lo) if lo == hi else f"{lo} to {hi}"
    return f"{lo} to present" if lo else (f"until {hi}" if hi else "")


def current(o: dict) -> dict:
    """The newest position that has not ended."""
    return next((r for r in o.get("jobs", []) if "to" not in r), {})


def headline(o: dict) -> str:
    r = current(o)
    return ", ".join(x for x in (r.get("role"), r.get("org")) if x)


def rows(items: list[dict], ongoing: bool = True) -> str:
    out = ""
    for r in items:
        first = r.get("role") or r.get("dept") or r["org"]
        rest = [x for x in (r.get("dept") if r.get("role") else "", r["org"] if first != r["org"] else "", r.get("city")) if x]
        when = span(r) if ongoing or r.get("to") else str(r.get("from") or "")
        out += (f'<li><span class="cv-t">{a(r["url"], first) if r.get("url") else esc(first)}</span>'
                f'<span class="cv-m">{esc(", ".join(rest))}</span><span class="cv-y">{esc(when)}</span></li>')
    return f'<ul class="cv">{out}</ul>'


def about(o: dict) -> str:
    bio = o.get("bio", "")
    if len(bio) > SHORT * 1.4:
        cut = max((m.end() for m in re.finditer(r"[.!?।](?=\s)", bio[:SHORT])), default=0)
        cut = cut if cut > 160 else bio[:SHORT].rfind(" ")
        body = (f'<div class="bio"><p>{esc(bio[:cut])}</p><details class="rest"><summary>Read the rest</summary>'
                f"<p>{esc(bio[cut:].strip())}</p></details></div>")
    else:
        body = f'<div class="bio"><p>{esc(bio)}</p></div>' if bio else ""
    if o.get("keywords"):
        body += '<ul class="kw" aria-label="Research interests">' + "".join(f"<li>{esc(k)}</li>" for k in o["keywords"]) + "</ul>"
    return body


def after_papers(o: dict, sec) -> str:
    out = ""
    if o.get("jobs"):
        out += sec("Positions", rows(o["jobs"]))
    if o.get("study") or o.get("quals"):
        out += sec("Education", rows(o.get("study", []) + o.get("quals", [])))
    if o.get("awards"):
        out += sec("Awards and honours", rows(o["awards"], ongoing=False))
    if o.get("grants"):
        out += sec("Grants", rows([{**g, "role": g["t"], "org": g.get("org", "")} for g in o["grants"]], ongoing=False))
    serve = o.get("invited", []) + o.get("service", []) + o.get("member", [])
    if serve:
        out += sec("Service and memberships", rows(serve))
    if o.get("other"):
        lis = "".join(f'<li><span class="cv-t">{a(w["u"], w["t"]) if w.get("u") else esc(w["t"])}</span>'
                      f'<span class="cv-m">{esc(w.get("v", ""))}</span><span class="cv-y">{w.get("y", "")}</span></li>' for w in o["other"])
        more = ""
        if o.get("works", 0) > len(o["other"]):
            more = " " + a(ORCID_BASE_URL + o["orcid"], f"See all {o['works']:,} works on ORCID") + "."
        out += sec("Other research", f'<ul class="cv">{lis}</ul>', f"Work outside this list.{more}")
    return out


def side(o: dict) -> str:
    L = [(n, u) for n, u in o.get("links", [])] + [(ID_NAMES.get(t.lower(), t), u) for t, _, u in o.get("ids", [])]
    # The profile's ORCID is shown in the Author identifiers section instead.
    seen, lis = {ORCID_BASE_URL + o["orcid"].lower()}, ""
    for n, u in L:
        k = u.rstrip("/").lower()
        if k not in seen:
            seen.add(k)
            lis += f"<li>{a(u, n)}</li>"
    n = o.get("reviews", 0)
    links = f'<h2>Links</h2><ul class="side-l">{lis}</ul>' if lis else ""
    if n:
        suffix = "" if n == 1 else "s"
        links += f'<p class="side-p">{n:,} peer review{suffix} recorded on ORCID.</p>'
    return links


def person_ld(o: dict) -> dict:
    """Fields for schema.org/Person."""
    r = current(o)
    org = lambda x: {"@type": "Organization", "name": x["org"], **({"address": {"@type": "PostalAddress", **{k: v for k, v in (
        ("addressLocality", x.get("city")), ("addressCountry", x.get("country"))) if v}}} if x.get("city") or x.get("country") else {})}
    out = {
        "alternateName": o.get("also"), "description": o.get("bio"), "jobTitle": r.get("role"), "worksFor": org(r) if r else None,
        "affiliation": [org(x) for x in o.get("jobs", []) if "to" not in x][1:],
        "alumniOf": [{**org(x), "@type": "EducationalOrganization"} for x in {x["org"]: x for x in o.get("study", [])}.values()],
        "award": [", ".join(x for x in (w.get("role") or w.get("dept"), w["org"], str(w.get("from") or "")) if x) for w in o.get("awards", [])],
        "memberOf": [org(x) for x in {x["org"]: x for x in o.get("member", [])}.values()],
        "identifier": {"@type": "PropertyValue", "propertyID": "ORCID", "value": o["orcid"], "url": ORCID_BASE_URL + o["orcid"]},
        "sameAs": list(dict.fromkeys([ORCID_BASE_URL + o["orcid"]] + [u for _, u in o.get("links", [])] + [u for _, _, u in o.get("ids", [])])),
    }
    return {k: v for k, v in out.items() if v}


def rich(o: dict) -> bool:
    """Enough of its own to be worth a place in search results, even with one paper."""
    return bool(o) and (len(o.get("bio", "")) > 80 or bool(o.get("jobs")) or bool(o.get("study")))
