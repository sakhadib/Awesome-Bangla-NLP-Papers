(() => {
  "use strict";
  const V = new URL(document.currentScript.src).searchParams.get("v") || "dev";

  const PAGE = 40;
  const $ = (id) => document.getElementById(id);
  const els = {
    q: $("q"), stamp: $("stamp"), years: $("years"), yearsState: $("years-state"),
    filters: $("filters"), filterCount: $("filter-count"), filtersBox: $("filters-box"),
    count: $("count"), sort: $("sort"), download: $("download"), reset: $("reset"),
    note: $("passing-note"), results: $("results"), empty: $("empty"),
    emptyReset: $("empty-reset"), more: $("more"), toast: $("toast"),
  };

  // Filter groups, in the order they appear in the sidebar.
  const GROUPS = [
    { id: "task", label: "Task", get: (p) => (p.task ? [p.task] : []) },
    { id: "role", label: "Role of Bangla", get: (p) => (p.role ? [p.role] : []), fixedOrder: true },
    { id: "c", label: "Contribution", get: (p) => p.c || [] },
    { id: "mod", label: "Data", get: (p) => (p.mod ? [p.mod] : []), fixedOrder: true },
    { id: "src", label: "Source", get: (p) => (p.src ? [p.src] : []), fixedOrder: true },
  ];
  const DEFAULT_ROLES = ["primary", "multilingual_few", "multilingual_many"];

  let DATA = null;
  let NAMES = {};
  const state = {
    q: "", sort: "auto", y0: null, y1: null, shown: PAGE,
    sel: { task: new Set(), role: new Set(DEFAULT_ROLES), c: new Set(), mod: new Set(), src: new Set() },
  };

  // ------------------------------------------------------------ text helpers

  const fold = (s) => (s || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const esc = (s) => (s || "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const reEsc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

  function parseQuery(q) {
    const terms = [];
    const re = /"([^"]+)"|(\S+)/g;
    let m;
    while ((m = re.exec(q))) {
      const t = fold(m[1] || m[2]).trim();
      if (t) terms.push(t);
    }
    return terms;
  }

  function highlight(text, terms) {
    if (!terms.length || !text) return esc(text);
    // Match on the original text, ignoring case; accents in the query are optional.
    const pattern = terms.map((t) => reEsc(t)).sort((a, b) => b.length - a.length).join("|");
    const re = new RegExp(`(${pattern})`, "gi");
    return text.split(re).map((part, i) => (i % 2 ? `<mark>${esc(part)}</mark>` : esc(part))).join("");
  }

  function snippet(text, terms) {
    if (!text || !terms.length) return "";
    const low = text.toLowerCase();
    let at = -1;
    for (const t of terms) {
      const i = low.indexOf(t);
      if (i >= 0 && (at < 0 || i < at)) at = i;
    }
    if (at < 0) return "";
    const start = Math.max(0, text.lastIndexOf(" ", Math.max(0, at - 90)) + 1);
    let end = text.indexOf(" ", Math.min(text.length, at + 160));
    if (end < 0) end = text.length;
    return (start > 0 ? "…" : "") + highlight(text.slice(start, end), terms) + (end < text.length ? "…" : "");
  }

  // ------------------------------------------------------------ URL state

  function readHash() {
    const h = new URLSearchParams(location.hash.slice(1));
    state.q = h.get("q") || "";
    state.sort = h.get("sort") || "auto";
    const y = (h.get("y") || "").split("-").map(Number).filter(Boolean);
    state.y0 = y[0] || null;
    state.y1 = y[1] || y[0] || null;
    for (const g of GROUPS) {
      const v = h.get(g.id);
      if (g.id === "role") state.sel.role = new Set(v === null ? DEFAULT_ROLES : v.split(",").filter(Boolean));
      else state.sel[g.id] = new Set(v ? v.split(",") : []);
    }
  }

  function writeHash() {
    const h = new URLSearchParams();
    if (state.q) h.set("q", state.q);
    if (state.sort !== "auto") h.set("sort", state.sort);
    if (state.y0) h.set("y", state.y0 === state.y1 ? `${state.y0}` : `${state.y0}-${state.y1}`);
    for (const g of GROUPS) {
      const s = [...state.sel[g.id]];
      if (g.id === "role") {
        const isDefault = s.length === DEFAULT_ROLES.length && DEFAULT_ROLES.every((r) => state.sel.role.has(r));
        if (!isDefault) h.set("role", s.join(","));
      } else if (s.length) h.set(g.id, s.join(","));
    }
    const str = h.toString();
    history.replaceState(null, "", str ? `#${str}` : location.pathname + location.search);
  }

  // ------------------------------------------------------------ filtering

  function matchesGroup(p, g) {
    const sel = state.sel[g.id];
    if (!sel.size) return g.id !== "role";
    return g.get(p).some((v) => sel.has(v));
  }

  function matchesYear(p) {
    if (!state.y0) return true;
    return p.y >= state.y0 && p.y <= state.y1;
  }

  function score(p, terms) {
    let s = 0;
    for (const t of terms) {
      if (!p._hay.includes(t)) return -1;
      if (p._t.includes(t)) s += 6;
      if (p._a.includes(t)) s += 4;
      if (p._v.includes(t)) s += 1.5;
      if (p._ab.includes(t)) s += 1;
    }
    return s;
  }

  function compute() {
    const terms = parseQuery(state.q);
    const base = [];
    for (const p of DATA) {
      const s = terms.length ? score(p, terms) : 0;
      if (s >= 0) { p._score = s; base.push(p); }
    }
    // Facet counts: each group counts papers that pass every other filter.
    const counts = {};
    for (const g of GROUPS) {
      const c = {};
      for (const p of base) {
        if (!matchesYear(p)) continue;
        if (!GROUPS.every((o) => o === g || matchesGroup(p, o))) continue;
        for (const v of g.get(p)) c[v] = (c[v] || 0) + 1;
      }
      counts[g.id] = c;
    }
    const noYear = base.filter((p) => GROUPS.every((g) => matchesGroup(p, g)));
    const yearCounts = {};
    for (const p of noYear) if (p.y) yearCounts[p.y] = (yearCounts[p.y] || 0) + 1;
    const list = noYear.filter(matchesYear);

    const sort = state.sort === "auto" ? (terms.length ? "rel" : "new") : state.sort;
    const byNew = (a, b) => (b.y || 0) - (a.y || 0) || (b.mo || 0) - (a.mo || 0) || a.t.localeCompare(b.t);
    if (sort === "rel") list.sort((a, b) => b._score - a._score || byNew(a, b));
    else if (sort === "new") list.sort(byNew);
    else if (sort === "old") list.sort((a, b) => -byNew(a, b));
    else list.sort((a, b) => a.t.localeCompare(b.t));

    const passingHidden = !state.sel.role.has("passing")
      ? base.filter((p) => p.role === "passing" && matchesYear(p) &&
          GROUPS.every((g) => g.id === "role" || matchesGroup(p, g))).length
      : 0;

    return { terms, list, counts, yearCounts, passingHidden };
  }

  // ------------------------------------------------------------ rendering

  const isDefaultRoles = () => state.sel.role.size === DEFAULT_ROLES.length && DEFAULT_ROLES.every((r) => state.sel.role.has(r));

  function renderFilters(counts) {
    els.filters.innerHTML = GROUPS.map((g) => {
      const names = NAMES[g.id] || {};
      let values = Object.keys(names).filter((v) => (counts[g.id][v] || 0) > 0 || state.sel[g.id].has(v));
      if (!g.fixedOrder) values.sort((a, b) => (counts[g.id][b] || 0) - (counts[g.id][a] || 0));
      const opts = values.map((v) => {
        const n = counts[g.id][v] || 0;
        const on = state.sel[g.id].has(v);
        return { on, html: `<label class="opt${n ? "" : " is-zero"}">
          <input type="checkbox" data-g="${g.id}" value="${esc(v)}"${on ? " checked" : ""}>
          <span>${esc(names[v] || v)}</span><span class="opt-count">${n.toLocaleString()}</span></label>` };
      });
      const active = g.id === "role" ? (isDefaultRoles() ? 0 : state.sel.role.size) : state.sel[g.id].size;
      return ABN.group(g.id, g.label, opts, active);
    }).join("");

    const chips = [];
    if (state.y0) chips.push({ g: "year", v: "", label: state.y0 === state.y1 ? `${state.y0}` : `${state.y0} to ${state.y1}` });
    for (const g of GROUPS) {
      if (g.id === "role") { if (!isDefaultRoles()) chips.push({ g: "role", v: "", label: "Role of Bangla: " + [...state.sel.role].map((v) => (NAMES.role || {})[v] || v).join(", ") }); continue; }
      for (const v of state.sel[g.id]) chips.push({ g: g.id, v, label: (NAMES[g.id] || {})[v] || v });
    }
    ABN.chips(document.getElementById("chips"), chips);
    renderPopular();

    const active = GROUPS.reduce((n, g) => {
      if (g.id === "role") {
        const def = state.sel.role.size === DEFAULT_ROLES.length && DEFAULT_ROLES.every((r) => state.sel.role.has(r));
        return n + (def ? 0 : 1);
      }
      return n + state.sel[g.id].size;
    }, 0) + (state.y0 ? 1 : 0);
    els.filterCount.textContent = active ? `(${active} on)` : "";
    els.reset.hidden = !active && !state.q;
  }

  let POPULAR = [];
  function renderPopular() {
    if (!POPULAR.length) {
      const c = {};
      for (const p of DATA) if (p.task && p.task !== "other" && p.role !== "passing") c[p.task] = (c[p.task] || 0) + 1;
      POPULAR = Object.entries(c).sort((a, b) => b[1] - a[1]).slice(0, 6).map(([v]) => [v, (NAMES.task || {})[v] || v]);
    }
    ABN.popular(state.sel.task, POPULAR);
  }

  function renderYears(yearCounts) {
    const all = DATA.map((p) => p.y).filter(Boolean);
    const lo = Math.min(...all), hi = Math.max(...all);
    const max = Math.max(1, ...Object.values(yearCounts));
    let bars = "", axis = "";
    for (let y = lo; y <= hi; y++) {
      const n = yearCounts[y] || 0;
      const pressed = state.y0 && y >= state.y0 && y <= state.y1;
      const h = n ? Math.max(4, Math.round((n / max) * 100)) : 0;
      const cls = ["year", n ? "" : "is-empty", y === hi ? "is-current" : "", state.y0 && !pressed ? "is-dim" : ""].join(" ").trim();
      bars += `<button type="button" class="${cls}" data-y="${y}" aria-pressed="${pressed ? "true" : "false"}"
        aria-label="${y}: ${n} paper${n === 1 ? "" : "s"}" title="${y}: ${n} paper${n === 1 ? "" : "s"}"
        ${n || pressed ? "" : 'tabindex="-1"'}><span class="year-bar" style="height:${h}%"></span></button>`;
      const label = y === lo || y === hi || (y % 5 === 0 && y - lo > 2 && hi - y > 2) ? y : "";
      axis += `<span>${label}</span>`;
    }
    els.years.innerHTML = bars;
    let ax = els.years.nextElementSibling;
    if (!ax || !ax.classList.contains("years-axis")) {
      ax = document.createElement("div");
      ax.className = "years-axis";
      ax.setAttribute("aria-hidden", "true");
      els.years.after(ax);
    }
    ax.innerHTML = axis;

    if (state.y0) {
      const span = state.y0 === state.y1 ? `${state.y0}` : `${state.y0} to ${state.y1}`;
      els.yearsState.innerHTML = `Showing ${span}. <button type="button" class="link" data-clear-years>Show all years</button>`;
    } else {
      els.yearsState.textContent = "Select a year to filter. Select a second year for a range.";
    }
  }

  function authorLine(a, terms) {
    if (!a.length) return "";
    const shown = a.length > 8 ? a.slice(0, 6) : a;
    const rest = a.length - shown.length;
    return highlight(shown.join(", "), terms) + (rest ? `, and ${rest} more` : "");
  }

  function tagButton(group, value, extra = "") {
    const name = (NAMES[group] || {})[value];
    if (!name) return "";
    const on = state.sel[group].has(value) && group !== "role";
    return `<button type="button" class="tag ${extra}${on ? " is-on" : ""}" data-tag-g="${group}"
      data-tag-v="${esc(value)}" title="Show only: ${esc(name)}">${esc(name)}</button>`;
  }

  const EXTRA_LABELS = { arxiv: "arXiv", dataset: "Dataset", code: "Code", pdf: "PDF", page: "Website" };

  function paperHTML(p, terms, i) {
    const titleMatch = terms.some((t) => p._t.includes(t));
    const absMatch = terms.length && !titleMatch && terms.some((t) => p._ab.includes(t));
    const tags = [
      p.task && p.task !== "other" ? tagButton("task", p.task, "tag-task") : "",
      ...(p.c || []).map((c) => tagButton("c", c)),
      // Skip the data tag when the task already says it (speech task on audio, OCR on images).
      p.mod && p.mod !== "text" &&
        !(p.mod === "speech_audio" && p.task === "speech") &&
        !(p.mod === "image_document" && p.task === "ocr_handwriting") ? tagButton("mod", p.mod) : "",
      p.role && p.role !== "primary" ? tagButton("role", p.role) : "",
    ].join("");
    const venue = [p.v ? highlight(p.v, terms) : "", p.y ? `<span class="yr">${p.y}</span>` : ""]
      .filter(Boolean).join(", ");
    const link = p.u ? `href="${esc(p.u)}"` : "";
    const extraLinks = Object.entries(p.extra || {}).map(([k, u]) =>
      `<a href="${esc(u)}">${esc(EXTRA_LABELS[k] || (k[0].toUpperCase() + k.slice(1)))}</a>`
    ).join("");
    return `<li class="paper" data-i="${i}">
      <h3 class="paper-title"><a ${link}>${highlight(p.t, terms)}</a>${p.new ? '<span class="badge-new">New this month</span>' : ""}</h3>
      <p class="paper-authors">${authorLine(p.a, terms)}</p>
      <p class="paper-venue">${venue}</p>
      ${absMatch ? `<p class="snippet">${snippet(p.ab, terms)}</p>` : ""}
      ${tags ? `<div class="tags">${tags}</div>` : ""}
      <div class="actions">
        <button type="button" class="act" data-act="abs" aria-expanded="false" aria-controls="abs-${i}">Abstract</button>
        <button type="button" class="act" data-act="bib">Copy BibTeX</button>
        ${p.pdf ? `<a href="${esc(p.pdf)}">PDF</a>` : ""}
        ${p.u ? `<a href="${esc(p.u)}">${p.src === "acl" ? "Anthology page" : "Paper page"}</a>` : ""}
        ${p.or && p.or !== p.u ? `<a href="${esc(p.or)}">OpenReview</a>` : ""}
        ${p.doi ? `<a href="https://doi.org/${esc(p.doi)}">DOI</a>` : ""}
        ${extraLinks}
      </div>
      <div class="abstract" id="abs-${i}" hidden></div>
    </li>`;
  }

  let current = { list: [], terms: [] };

  function render({ keepPage = false } = {}) {
    if (!keepPage) state.shown = PAGE;
    const r = compute();
    current = r;
    renderFilters(r.counts);
    renderYears(r.yearCounts);

    const n = r.list.length;
    els.count.textContent = `${n.toLocaleString()} paper${n === 1 ? "" : "s"}`;
    els.download.disabled = !n;
    els.download.textContent = n === DATA.length ? "Download BibTeX" : `Download BibTeX for these ${n}`;

    if (r.passingHidden) {
      els.note.hidden = false;
      els.note.innerHTML = `${r.passingHidden} more paper${r.passingHidden === 1 ? " only mentions" : "s only mention"} Bangla in passing. <button type="button" class="link" data-show-passing>Include ${r.passingHidden === 1 ? "it" : "them"}</button>`;
    } else {
      els.note.hidden = true;
    }

    els.empty.hidden = n > 0;
    els.results.setAttribute("aria-busy", "false");
    els.results.innerHTML = r.list.slice(0, state.shown).map((p) => paperHTML(p, r.terms, p._i)).join("");
    const left = n - state.shown;
    els.more.hidden = left <= 0;
    els.more.textContent = `Show ${Math.min(PAGE, left)} more of ${left.toLocaleString()}`;
    writeHash();
  }

  // ------------------------------------------------------------ actions

  let toastTimer;
  function toast(msg) {
    els.toast.textContent = msg;
    els.toast.classList.add("is-on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => els.toast.classList.remove("is-on"), 1800);
  }

  async function copy(text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.append(ta);
      ta.select();
      const ok = document.execCommand("copy");
      ta.remove();
      return ok;
    }
  }

  function toggleSel(group, value, on) {
    const s = state.sel[group];
    if (on === undefined) on = !s.has(value);
    on ? s.add(value) : s.delete(value);
  }

  function bind() {
    let t;
    els.q.addEventListener("input", () => {
      clearTimeout(t);
      t = setTimeout(() => { state.q = els.q.value.trim(); render(); }, 120);
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "/" && document.activeElement !== els.q &&
          !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) {
        e.preventDefault();
        els.q.focus();
        els.q.select();
      } else if (e.key === "Escape" && document.activeElement === els.q && els.q.value) {
        els.q.value = "";
        state.q = "";
        render();
      }
    });

    document.querySelectorAll(".example").forEach((b) => b.addEventListener("click", () => {
      els.q.value = b.dataset.q;
      state.q = b.dataset.q;
      render();
      els.q.focus();
    }));

    els.filters.addEventListener("change", (e) => {
      const cb = e.target.closest("input[data-g]");
      if (!cb) return;
      toggleSel(cb.dataset.g, cb.value, cb.checked);
      render();
      const again = els.filters.querySelector(`input[data-g="${cb.dataset.g}"][value="${CSS.escape(cb.value)}"]`);
      if (again) again.focus();
    });

    ABN.bindGroups(els.filters, () => render({ keepPage: true }));
    document.getElementById("chips").addEventListener("click", (e) => {
      const c = e.target.closest("[data-chip-g]");
      if (!c) return;
      const g = c.dataset.chipG;
      if (g === "year") state.y0 = state.y1 = null;
      else if (g === "role") state.sel.role = new Set(DEFAULT_ROLES);
      else state.sel[g].delete(c.dataset.chipV);
      render();
      els.results.focus();
    });
    document.getElementById("popular").addEventListener("click", (e) => {
      const b = e.target.closest("[data-pop]");
      if (!b) return;
      toggleSel("task", b.dataset.pop);
      render();
      const again = document.querySelector(`[data-pop="${CSS.escape(b.dataset.pop)}"]`);
      if (again) again.focus();
    });

    els.years.addEventListener("click", (e) => {
      const b = e.target.closest(".year");
      if (!b || (b.classList.contains("is-empty") && b.getAttribute("aria-pressed") !== "true")) return;
      const y = +b.dataset.y;
      if (!state.y0) { state.y0 = state.y1 = y; }
      else if (state.y0 === state.y1) {
        if (y === state.y0) state.y0 = state.y1 = null;
        else { state.y1 = Math.max(state.y0, y); state.y0 = Math.min(state.y0, y); }
      } else { state.y0 = state.y1 = y; }
      render();
      const again = els.years.querySelector(`[data-y="${y}"]`);
      if (again) again.focus();
    });

    document.addEventListener("click", async (e) => {
      if (e.target.closest("[data-clear-years]")) { state.y0 = state.y1 = null; render(); return; }
      if (e.target.closest("[data-show-passing]")) { state.sel.role.add("passing"); render(); return; }

      const tag = e.target.closest("[data-tag-g]");
      if (tag) {
        const g = tag.dataset.tagG, v = tag.dataset.tagV;
        if (g === "role") state.sel.role = new Set([v]);
        else toggleSel(g, v);
        render();
        els.results.focus();
        return;
      }

      const act = e.target.closest("[data-act]");
      if (act) {
        const li = act.closest(".paper");
        const p = DATA[+li.dataset.i];
        if (act.dataset.act === "abs") {
          const box = li.querySelector(".abstract");
          const open = box.hidden;
          if (open && !box.innerHTML) {
            box.innerHTML = p.ab
              ? `<p>${highlight(p.ab, current.terms)}</p>`
              : `<p class="none">The Anthology has no abstract for this paper.</p>`;
          }
          box.hidden = !open;
          act.setAttribute("aria-expanded", String(open));
        } else if (act.dataset.act === "bib") {
          toast((await copy(p.bib)) ? "Copied BibTeX" : "Could not copy. Select the text from the download instead.");
        }
      }
    });

    els.sort.addEventListener("change", () => { state.sort = els.sort.value; render(); });

    els.more.addEventListener("click", () => {
      const first = state.shown;
      state.shown += PAGE;
      render({ keepPage: true });
      const next = els.results.children[first];
      if (next) next.querySelector("a, button").focus({ preventScroll: true });
    });

    const resetAll = () => {
      state.q = ""; els.q.value = "";
      state.y0 = state.y1 = null;
      for (const g of GROUPS) state.sel[g.id] = new Set(g.id === "role" ? DEFAULT_ROLES : []);
      render();
    };
    els.reset.addEventListener("click", resetAll);
    els.emptyReset.addEventListener("click", resetAll);

    els.download.addEventListener("click", () => {
      const text = current.list.map((p) => p.bib).join("\n\n") + "\n";
      const blob = new Blob([text], { type: "application/x-bibtex;charset=utf-8" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = current.list.length === DATA.length ? "bangla-nlp-papers.bib" : "bangla-nlp-papers-selection.bib";
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
      toast(`Downloaded ${current.list.length} BibTeX entries`);
    });

    window.addEventListener("hashchange", () => { readHash(); syncInputs(); render(); });

    // Filters fold away on narrow screens and are always open from 64rem.
    const wide = matchMedia("(min-width: 64rem)");
    const syncFilters = () => { els.filtersBox.open = wide.matches; };
    syncFilters();
    wide.addEventListener("change", syncFilters);
  }

  function syncInputs() {
    els.q.value = state.q;
    els.sort.value = state.sort;
  }

  // ------------------------------------------------------------ start

  fetch(`papers.json?v=${encodeURIComponent(V)}`)
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(({ meta, papers }) => {
      NAMES = meta.names;
      DATA = papers.map((p, i) => Object.assign(p, {
        _i: i,
        _t: fold(p.t), _a: fold(p.a.join(" ")), _v: fold(p.v), _ab: fold(p.ab),
        _hay: fold([p.t, p.a.join(" "), p.v, p.ab, p.k, p.y].join(" ")),
      }));
      const ys = DATA.map((p) => p.y).filter(Boolean);
      const core = DATA.filter((p) => p.role !== "passing").length;
      els.stamp.textContent = `${core.toLocaleString()} papers from the ACL Anthology, OpenReview, arXiv and journals, labelled by task and refreshed on the first of every month.`;
      readHash();
      syncInputs();
      bind();
      render();
    })
    .catch(() => {
      els.results.setAttribute("aria-busy", "false");
      els.results.innerHTML = "";
      els.count.textContent = "The paper list did not load. Reload the page to try again.";
    });
})();
