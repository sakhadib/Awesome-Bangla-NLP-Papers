"""Conservative author identity resolution using identifiers from OpenAlex.

Preserve canonical name-based profiles unless distinct ORCIDs establish a
same-name ambiguity. An ORCID checksum validates syntax, not ownership.
"""
from collections import Counter, defaultdict
import re
import unicodedata
from hashlib import sha256

from people import canonical, key, slug, tidy


# Same-name profiles with this many co-authors in common are one person.
SHARED_COAUTHORS = 2


def orcid(value):
    if not isinstance(value, str):
        return None
    # ASCII-only digit groups preserve strict identifier validation.
    m = re.fullmatch(r"(?:https?://orcid\.org/)?((?a:\d{4}-\d{4}-\d{4}-\d{3}[\dX]))", value.strip().upper(), re.I)
    if not m:
        return None
    ident = m.group(1)
    total = 0
    for digit in ident.replace("-", "")[:-1]:
        total = (total + int(digit)) * 2
    check = (12 - total % 11) % 11
    expected = "X" if check == 10 else str(check)
    return ident if ident[-1] == expected else None


def openalex_id(value):
    if not isinstance(value, str):
        return None
    m = re.fullmatch(r"(?:https?://openalex\.org/)?(A[1-9](?a:\d*))", value.strip(), re.I)
    ident = m.group(1).upper() if m else None
    # Historical shared NULL/deleted-author IDs, not personal identities.
    return ident if ident not in {"A9999999999", "A5317838346"} else None


def printed_name(value):
    if not isinstance(value, str):
        return ""
    n = " ".join(value.split())
    if n.count(",") == 1:
        last, first = [t.strip() for t in n.split(",")]
        n = f"{first} {last}".strip()
    return tidy(n)


def has_non_latin_letters(name):
    return any(c.isalpha() and "LATIN" not in unicodedata.name(c, "") for c in name)


def match_key(name):
    # Do not strip Indic vowel signs or merge distinct non-Latin names.
    if has_non_latin_letters(name):
        return " ".join("".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in
                                unicodedata.normalize("NFC", name).casefold()).split())
    return key(name)


def extract(work):
    rows = []
    for x in work.get("authorships") or []:
        if not isinstance(x, dict):
            continue
        a = x.get("author") or {}
        if not isinstance(a, dict):
            a = {}
        raw = printed_name(x.get("raw_author_name"))
        display = printed_name(a.get("display_name"))
        rows.append({"name": raw or display, "display": display,
                     "orcid": orcid(a.get("orcid")), "id": openalex_id(a.get("id")),
                     "raw_orcid": orcid(x.get("raw_orcid")),
                     "observed_orcids": sorted({o for v in a.get("observed_orcids") or [] if (o := orcid(v))})})
    return rows


def align(names, rows):
    """Match an ordered byline; otherwise only mutually unique name matches.

    No positional guessing for a changed/reordered byline. A raw name takes
    precedence over a potentially unrelated author entity's display name.
    """
    rows = [r if isinstance(r, dict) else {} for r in rows]
    nkeys = [match_key(n) for n in names]
    rkeys = [match_key(printed_name(r.get("name") or r.get("display"))) for r in rows]
    if len(names) == len(rows) and all(nkeys) and nkeys == rkeys:
        return rows
    nc, rc = Counter(nkeys), Counter(rkeys)
    lookup = {k: r for k, r in zip(rkeys, rows) if k and rc[k] == 1}
    return [lookup.get(k, {}) if nc[k] == 1 else {} for k in nkeys]


def author_ids(p):
    return p["ai"] if "ai" in p else [slug(n) for n in p.get("a", [])]


def labels(papers):
    return {i: n for p in papers for i, n in zip(author_ids(p), p.get("a", []))}


def orcid_claims(row):
    """Retain conflicting evidence rather than silently trusting a primary ID."""
    candidates = [row.get("orcid"), row.get("raw_orcid"), *(row.get("observed_orcids") or [])]
    return {o for value in candidates if (o := orcid(value))}


def explicit_orcid(row):
    # The publisher-deposited work-level ORCID takes precedence; an author
    # profile with multiple observed ORCIDs cannot identify this authorship.
    raw = orcid(row.get("raw_orcid"))
    candidates = orcid_claims(row)
    return raw or (next(iter(candidates)) if len(candidates) == 1 else None)


def collect_claims(matched):
    claims = defaultdict(set)
    for rows in matched:
        for row in rows:
            a = openalex_id(row.get("id"))
            if a:
                claims[a].update(orcid_claims(row))
    return claims


def name_group(name, show):
    """Preserve the existing curated aliases and non-Latin vowel signs."""
    return match_key(name if has_non_latin_letters(name) else show[name])


def name_orcids(papers, matched, show):
    """Only explicit, aligned ORCIDs can establish a split in a name group."""
    groups = defaultdict(set)
    for paper, rows in zip(papers, matched):
        for name, row in zip(paper["a"], rows):
            if o := explicit_orcid(row):
                groups[name_group(name, show)].add(o)
    return groups


def coauthor_circles(papers, matched, show, groups, claims):
    """Co-authors of every ORCID in a shared name, and of every paper without one."""
    circles = defaultdict(lambda: defaultdict(set))      # name group -> ORCID or paper number -> co-authors
    count, apart = Counter(), defaultdict(list)
    for n, (paper, rows) in enumerate(zip(papers, matched)):
        names = [name_group(a, show) for a in paper["a"]]
        on_paper = defaultdict(set)
        for g, row in zip(names, rows):
            if len(groups[g]) < 2:
                continue
            part = partition_for(row, groups[g], claims)
            # A list of 40 names says little about who works together.
            circles[g][part or n].update(x for x in names if x != g and len(names) <= 40)
            if part:
                count[g, part] += 1
                on_paper[g].add(part)
        for g, parts in on_paper.items():
            apart[g].append(parts)
    return circles, count, apart


def join_circles(sets, apart):
    """Merge [ORCIDs, co-authors] pairs until no two share enough co-authors."""
    for i, (ids, who) in enumerate(sets):
        for j in range(i + 1, len(sets)):
            both = ids | sets[j][0]
            if len(who & sets[j][1]) >= SHARED_COAUTHORS and all(len(p & both) < 2 for p in apart):
                rest = [s for k, s in enumerate(sets) if k not in (i, j)]
                return join_circles([(both, who | sets[j][1]), *rest], apart)
    return sets


def same_people(papers, matched, show, groups, claims):
    """Find same-name ORCIDs that belong to one person, by their co-authors.

    Many people have registered more than one ORCID. Same-name profiles that
    share at least SHARED_COAUTHORS co-authors are taken as one person, unless
    both are named on the same paper. Returns {name group: {ORCID: the ORCID
    to show}} and {(paper number, name group): ORCID} for papers without one.
    """
    circles, count, apart = coauthor_circles(papers, matched, show, groups, claims)
    joined, placed = {}, {}
    for g, circle in circles.items():
        start = [({o}, circle[o]) for o in sorted(k for k in circle if isinstance(k, str))]
        sets = [(min(ids, key=lambda o, g=g: (-count[g, o], o)), ids, who) for ids, who in join_circles(start, apart[g])]
        joined[g] = {o: best for best, ids, _ in sets for o in ids}
        for n in (k for k in circle if isinstance(k, int)):
            near = [best for best, _, who in sets if len(who & circle[n]) >= SHARED_COAUTHORS]
            if len(near) == 1:
                placed[n, g] = near[0]
    return joined, placed


def partition_for(row, group_orcids, claims):
    """Use OpenAlex only to assign an already-established ORCID homonym."""
    if len(group_orcids) < 2:
        return None
    if o := explicit_orcid(row):
        return o
    a = openalex_id(row.get("id"))
    if a and len(claims[a]) == 1:
        o = next(iter(claims[a]))
        if o in group_orcids:
            return o
    # Do not guess which confirmed homonym owns an unresolved authorship.
    return None


def add_profile(name, row, show, groups, claims, records, legacy, joined, near):
    group = name_group(name, show)
    one = joined.get(group, {})
    group_orcids = {one.get(o, o) for o in groups[group]}
    part = partition_for(row, groups[group], claims)
    part = (one.get(part, part) or near) if len(group_orcids) > 1 else None
    o = part if len(group_orcids) > 1 else next(iter(group_orcids), None)
    ident = (group, part)
    profile, forms = records.setdefault(ident, (
        {"orcid": o, "openalex": [], "conflict": False, "name": "",
         "name_only": False, "unresolved": len(group_orcids) > 1 and part is None}, Counter()))
    a = openalex_id(row.get("id"))
    if a and a not in profile["openalex"]:
        profile["openalex"].append(a)
    profile["conflict"] |= len(orcid_claims(row)) > 1 or bool(a and len(claims[a]) > 1)
    profile["name_only"] |= not bool(explicit_orcid(row))
    display = tidy(name) if has_non_latin_letters(name) else show[name]
    forms[display] += 1
    for old in (slug(name), slug(show[name]), slug(display)):
        legacy[old].add(ident)
    return ident


def collect_profiles(papers, matched, show, groups, claims, joined, placed):
    records, legacy = {}, defaultdict(set)
    for n, (paper, rows) in enumerate(zip(papers, matched)):
        ids = []
        for name, row in zip(paper["a"], rows):
            near = placed.get((n, name_group(name, show)))
            ident = add_profile(name, row, show, groups, claims, records, legacy, joined, near)
            if ident not in ids:
                ids.append(ident)
        paper["ai"] = ids
    profiles = {}
    for ident, (profile, counts) in records.items():
        profile["name"] = min(counts, key=lambda n, counts=counts: (-counts[n], n.casefold(), n))
        profile["openalex"].sort()
        profiles[ident] = profile
    return profiles, legacy


def identity_slug(ident, profile, legacy, repeated_orcids):
    group, part = ident
    old = slug(profile["name"])
    # Name URLs remain primary whenever there is only one possible target.
    if part is None and not profile["unresolved"] and legacy[old] == {ident} and not old.startswith("id-"):
        return old
    suffix = sha256(group.encode()).hexdigest()[:24]
    if part:
        base = "id-orcid-" + part.lower()
        return base + "-" + suffix if repeated_orcids[part] > 1 else base
    # Genuine homonyms without a reliable assignment, and distinct names
    # whose transliterated slugs collide, need a separate safe path.
    return "id-name-" + suffix


def retain_legacy_names(papers, profiles, legacy):
    repeated_orcids = Counter(part for _, part in profiles if part)
    rename = {i: identity_slug(i, profile, legacy, repeated_orcids) for i, profile in profiles.items()}
    profiles = {rename[i]: profile for i, profile in profiles.items()}
    aliases = {old: {rename[i] for i in ids} for old, ids in legacy.items()}
    for paper in papers:
        paper["ai"] = [rename[i] for i in paper["ai"]]
        paper["a"] = [profiles[i]["name"] for i in paper["ai"]]
    return profiles, {k: sorted(v) for k, v in sorted(aliases.items()) if k not in profiles}


def resolve(papers, metadata):
    """Keep canonical names together, splitting only on distinct ORCIDs.

    OpenAlex IDs provide supporting evidence, not a reason to split a name.
    For confirmed homonyms, unresolved papers are kept in a separate profile
    rather than attributed to either identified author by guesswork.
    """
    show = canonical([p["a"] for p in papers])
    matched = [align(p["a"], metadata.get(p.pop("_author_source", p["k"]), {}).get("authorships") or [])
               for p in papers]
    claims = collect_claims(matched)
    groups = name_orcids(papers, matched, show)
    joined, placed = same_people(papers, matched, show, groups, claims)
    profiles, legacy = collect_profiles(papers, matched, show, groups, claims, joined, placed)
    return retain_legacy_names(papers, profiles, legacy)
