"""The pages that are mostly words or an app: people, map, my list, about, not found."""

from pathlib import Path

import seo
from build_site import SITE_URL

REPO = "https://github.com/sakhadib/Awesome-Bangla-NLP-Papers"
NEW = REPO + "/issues/new?template="


def static_pages(sh, hero, sec, n) -> None:
    f = lambda x: f"{x:,}"

    sh.page("people.html", "People in Bangla NLP | Awesome Bangla NLP",
            f"{f(n['people'])} researchers with a Bangla NLP paper: their papers, topics and co-authors.",
            hero([], 'The <span class="hl-g">people</span> behind Bangla NLP',
                 f'<p class="hero-lede">{f(n["people"])} people have written at least one of these papers. Everyone has a page with their papers, topics and co-authors.</p>',
                 '<form class="search" role="search" onsubmit="return false"><label class="sr-only" for="pq">Search people</label>'
                 '<svg class="search-icon" aria-hidden="true" viewBox="0 0 24 24" width="22" height="22"><g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></g></svg>'
                 '<input id="pq" type="search" autocomplete="off" spellcheck="false" placeholder="Type a name"></form>'
                 '<p class="pg-under"><a href="map.html">See how they are connected on the map</a></p>'),
            '<main class="pg-main" id="results"><div class="toolbar"><h2 class="count" id="pcount" aria-live="polite">Loading people</h2>'
            '<div class="toolbar-actions"><label class="sort">Topic <select id="ptopic"><option value="">All topics</option></select></label>'
            '<label class="sort">Sort by <select id="psort"><option value="n">Most papers</option><option value="f">Most as first author</option>'
            '<option value="r">Most recent</option><option value="a">Name</option></select></label></div></div>'
            '<ol class="plist" id="plist"></ol><button type="button" class="btn more" id="pmore" hidden></button>'
            '<p class="pg-note">Counts cover the papers in this list, not whole careers.</p></main>', "people.html", script="people.js", card={"sub": "Find any author, their papers and co-authors"})

    sh.page("map.html", "Map of Bangla NLP researchers | Awesome Bangla NLP",
            f"An interactive map of who writes Bangla NLP papers with whom, and how any two of {f(n['people'])} people are connected.",
            hero([], "Who works with whom",
                 f'<p class="hero-lede">Each circle is one of the {f(n["placed"])} people with two or more papers. A line joins two people who wrote a paper together. Choose any two names to see how they are connected.</p>',
                 '<form class="finder" id="finder" onsubmit="return false">'
                 '<div class="fx"><label for="fa">From</label><input id="fa" autocomplete="off" spellcheck="false" placeholder="A name" role="combobox" aria-expanded="false" aria-controls="fa-l"><ul class="fx-l" id="fa-l" role="listbox" hidden></ul></div>'
                 '<div class="fx"><label for="fb">To</label><input id="fb" autocomplete="off" spellcheck="false" placeholder="Another name" role="combobox" aria-expanded="false" aria-controls="fb-l"><ul class="fx-l" id="fb-l" role="listbox" hidden></ul></div>'
                 '<button type="button" class="hb" id="frand">Surprise me</button></form><div class="route" id="route" aria-live="polite"></div>', "is-map"),
            '<main class="map-main" id="results"><div class="map-box" id="map-box"><canvas id="map" tabindex="0" aria-label="Map of co-authors. Use the search above for a text answer."></canvas>'
            '<div class="map-tools"><button type="button" id="zin" aria-label="Zoom in">+</button><button type="button" id="zout" aria-label="Zoom out">&minus;</button><button type="button" id="zfit">Fit</button></div>'
            '<div class="map-tip" id="map-tip" hidden></div></div><div class="map-legend" id="map-legend" role="group" aria-label="Main topic"></div>'
            '<p class="map-note">Color shows the topic a person publishes on most. Papers with more than 40 authors are left out of the lines, because they say little about who works together. Names are kept together unless different ORCIDs identify a same-name ambiguity. Unresolved names and incorrect identifiers can still produce wrong connections.</p></main>',
            "map.html", script="map.js", card={"sub": "See who writes with whom, and how two people connect"})

    sh.page("list.html", "My reading list | Awesome Bangla NLP", "Papers you saved, ready to share or export as BibTeX.",
            hero([], "My reading list", '<p class="hero-lede" id="list-lede">Papers you save are kept in this browser only. Copy the link to share your list with a student, a co-author or yourself on another device.</p>',
                 '<div class="hbs"><button type="button" class="hb hb-solid" id="l-share">Copy a link to this list</button><button type="button" class="hb" id="l-bib">Download BibTeX</button>'
                 '<button type="button" class="hb" id="l-add" hidden>Save all to my list</button><button type="button" class="hb" id="l-clear">Clear the list</button></div>'),
            '<main class="pg-main" id="results"><ul class="minis is-wide" id="l-items"></ul><p class="empty" id="l-empty" hidden>Nothing saved yet. Open any <a href="index.html">paper</a> and choose “Save to my list”.</p></main>',
            script="list.js", index=False)

    code = lambda s: f'<pre class="bib">{s}</pre>'
    files = [("papers.json", "Every paper: title, authors (<code>a</code>), parallel profile IDs (<code>ai</code>), venue, abstract, links, labels, BibTeX, and the papers it cites (<code>refs</code>)."),
             ("people.json", "Every author profile with paper counts, identifiers, legacy aliases and co-author pairs."),
             ("datasets.json", "Bangla datasets on Hugging Face, with task, licence and downloads."),
             ("models.json", "Bangla models on Hugging Face."), ("gaps.json", "The gap map: papers for each topic and angle."), ("stats.json", "Every number on the Stats page.")]
    base = "https://awesomebanglanlp.org/"
    main = ('<main class="pg-main pg-read" id="results">'
        + sec("How the list is made", "<ol class='steps'>"
              "<li><b>Collect.</b> On the first of every month a program reads the whole ACL Anthology and searches OpenReview, which also carries papers from arXiv, journals and other conferences. It keeps every paper that names Bangla or Bengali in its title, abstract or venue.</li>"
              "<li><b>Label.</b> Decision models judge each paper’s topic, what it contributes, and whether Bangla is the main language or only mentioned. Where they disagree, the entry is marked for review.</li>"
              "<li><b>Connect.</b> OpenAlex fills in missing authors and says which papers cite which. We add citations found in the reference lists of openly available papers.</li>"
              "<li><b>Publish.</b> The site, the README and every page here are rebuilt from those files.</li></ol>")
        + sec("What can be wrong", "<ul class='steps'><li>Topics and labels come from models, and some are wrong.</li>"
              "<li>Names are grouped as before unless two distinct ORCIDs establish a same-name ambiguity. OpenAlex IDs can help assign papers within those ambiguous groups; unresolved authorships are not guessed.</li>"
              "<li>“Cited here” counts only the citations we could find between papers in this list, so the real number can be higher.</li>"
              "<li>A paper that never says Bangla or Bengali in its title or abstract is missing.</li></ul>"
              f"<p>If you spot a mistake, please <a href='{NEW}fix-entry.yml'>tell us</a>. If you would rather not have a page here, use the same form.</p>")
        + sec("Add your work", f"<p>If a Bangla NLP paper is missing, <a href='{NEW}add-paper.yml'>add it with a short form</a>. For a dataset or model, put it on Hugging Face with the language tag <code>bn</code> and it will appear here with the next update.</p>", id_="add")
        + sec("Data files and API", "<p>Everything on this site is a plain file that you can fetch from any program, with no key and no limit.</p><dl class='files'>"
              + "".join(f"<div><dt><a href='{u}'>{u}</a></dt><dd>{d}</dd></div>" for u, d in files) + "</dl>"
              + code(f"import requests\ndata = requests.get(\"{base}papers.json\").json()\nspeech = [p for p in data[\"papers\"] if p[\"task\"] == \"speech\"]")
              + "<p>New papers also come as a <a href='feed.xml'>feed</a>, and each topic has its own, such as <a href='topic/speech.xml'>speech</a>. Citation and author data come from <a href='https://openalex.org'>OpenAlex</a>.</p>", id_="data")
        + sec("Privacy", "<p>We count page views with <a href='https://www.goatcounter.com'>GoatCounter</a>, which uses no cookies and does not follow you to other sites. Your saved list stays in your own browser.</p>"
              "<p>Author pages can show a biography, positions, education, awards and links. These come only from what the person has made public on <a href='https://orcid.org'>ORCID</a>, and only when the name and the papers agree. We never read email addresses. Hide something on ORCID and it leaves this site with the next monthly update. For anything sooner, <a href='" + NEW + "fix-entry.yml'>write to us</a>.</p>", id_="privacy")
        + sec("Cite this list", "<p>If the list helped your research, please cite the dataset.</p>"
              + code("CITATION") + '<button type="button" class="btn" data-copy="#cite .bib">Copy BibTeX</button>', id_="cite")
        + "</main>")
    cite = ("@dataset{sakhawat2026banglanlp,\n  author    = {Sakhawat, Adib},\n  title     = {{Bangla NLP Papers and Resources}},\n  year      = {2026},\n"
            "  publisher = {Zenodo},\n  doi       = {10.5281/zenodo.25632289},\n  url       = {https://doi.org/10.5281/zenodo.25632289}\n}")
    sh.page("about.html", "How it works, data and citation | Awesome Bangla NLP",
            "How Awesome Bangla NLP is made, what can be wrong, and how to use its data, add a paper or cite it.",
            hero([], "How it works", f'<p class="hero-lede">{f(n["papers"])} papers, {f(n["people"])} people, {f(n["links"])} citations between papers, {f(n["datasets"])} datasets and {f(n["models"])} models, rebuilt every month.</p>'),
            main.replace("CITATION", cite), ld=[seo.dataset(SITE_URL)], card={"sub": "How the list is made, its data files, and how to cite it"})

    sh.page("404.html", "Page not found | Awesome Bangla NLP", "This page does not exist.",
            hero([], "This page does not exist", '<p class="hero-lede">The paper may have been renamed when a newer version was published. Try the search.</p>',
                 '<div class="hbs"><a class="hb hb-solid" href="index.html">Search the papers</a><a class="hb" href="topics.html">Browse topics</a></div>'),
            '<main class="pg-main" id="results"></main>', index=False)
    # GitHub serves this page at any address, however deep, so its links start from the top.
    out = Path(__file__).resolve().parent.parent / "site" / "404.html"
    out.write_text(out.read_text(encoding="utf-8").replace("<head>", '<head>\n<base href="/">', 1)
                   .replace('href="#results"', 'href="/404.html#results"'), encoding="utf-8")
