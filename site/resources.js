(() => {
  "use strict";

  const KIND = document.currentScript.dataset.kind; // "datasets" or "models"
  // The deploy stamps a version on the script URL; the data file uses the same
  // one, so a browser never pairs a cached file with a newer one.
  const V = new URL(document.currentScript.src).searchParams.get("v") || "dev";
  const PAGE = 40;
  const $ = (id) => document.getElementById(id);
  const els = {
    q: $("q"), filters: $("filters"),
    filterCount: $("filter-count"), filtersBox: $("filters-box"), count: $("count"),
    sort: $("sort"), reset: $("reset"), note: $("note"), results: $("results"),
    empty: $("empty"), emptyReset: $("empty-reset"), more: $("more"),
  };

  const ACCESS = { open: "Open", gated: "Gated" };
  const GROUPS = [
    { id: "task", label: "Task", get: (r) => [r.task] },
    { id: "role", label: "Role of Bangla", get: (r) => [r.role], fixed: true },
    { id: "mod", label: "Data", get: (r) => [r.mod], fixed: true },
    { id: "lic", label: "Licence", get: (r) => [r.lic] },
    { id: "acc", label: "Access", get: (r) => [r.gated ? "gated" : "open"], fixed: true },
  ];

  // Broadly multilingual repos (C4, Whisper...) dwarf everything by downloads, so the
  // default view shows Bangla-focused ones and offers the rest with one click.
  const DEFAULT_ROLES = ["primary", "multilingual_few"];
  let DATA = [], NAMES = {}, NOTE = "";
  const state = { q: "", sort: "downloads", shown: PAGE, sel: Object.fromEntries(GROUPS.map((g) => [g.id, new Set()])) };
  state.sel.role = new Set(DEFAULT_ROLES);
  const isDefaultRoles = () => state.sel.role.size === DEFAULT_ROLES.length && DEFAULT_ROLES.every((r) => state.sel.role.has(r));

  const fold = (s) => (s || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const reEsc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const num = (n) => n >= 1e6 ? (n / 1e6).toFixed(1).replace(/\.0$/, "") + "M"
    : n >= 1e3 ? (n / 1e3).toFixed(1).replace(/\.0$/, "") + "k" : String(n);
  const terms = () => ABN.parseTerms(state.q, fold);
  const allForms = (ts) => [...new Set(ts.flatMap((t) => t.forms))];

  function hl(text, ts) {
    const forms = allForms(ts);
    if (!forms.length || !text) return esc(text);
    const re = new RegExp(`(${forms.map(reEsc).sort((a, b) => b.length - a.length).join("|")})`, "gi");
    return String(text).split(re).map((p, i) => (i % 2 ? `<mark>${esc(p)}</mark>` : esc(p))).join("");
  }

  // Licence names on the Hub are free text; group the common ones.
  function licence(l) {
    l = (Array.isArray(l) ? l[0] : String(l || "")).toLowerCase();
    if (!l || l === "other" || l === "unknown") return "unknown";
    if (l.startsWith("cc-by-nc") || l.includes("nc-")) return "non-commercial";
    if (l.startsWith("cc") || l.startsWith("odc") || l === "pddl") return "creative-commons";
    if (/^(mit|apache|bsd|gpl|lgpl|agpl|mpl|openrail|bigscience|llama|gemma|afl|artistic|unlicense|wtfpl|ecl|epl)/.test(l)) return "software";
    return "unknown";
  }
  const LICENCES = { "creative-commons": "Creative Commons", software: "Open source software licence",
    "non-commercial": "Non-commercial only", unknown: "Not stated or other" };

  // ------------------------------------------------------------ URL state

  function readHash() {
    const h = new URLSearchParams(location.hash.slice(1));
    state.q = h.get("q") || "";
    state.sort = h.get("sort") || "downloads";
    for (const g of GROUPS) {
      const v = h.get(g.id);
      state.sel[g.id] = g.id === "role" && v === null ? new Set(DEFAULT_ROLES) : new Set((v || "").split(",").filter(Boolean));
    }
  }
  function writeHash() {
    const h = new URLSearchParams();
    if (state.q) h.set("q", state.q);
    if (state.sort !== "downloads") h.set("sort", state.sort);
    for (const g of GROUPS) {
      if (g.id === "role") { if (!isDefaultRoles()) h.set("role", [...state.sel.role].join(",")); }
      else if (state.sel[g.id].size) h.set(g.id, [...state.sel[g.id]].join(","));
    }
    const s = h.toString();
    history.replaceState(null, "", s ? `#${s}` : location.pathname + location.search);
  }

  // ------------------------------------------------------------ filtering

  const passes = (r, g) => !state.sel[g.id].size || g.get(r).some((v) => state.sel[g.id].has(v));

  function compute() {
    const ts = terms();
    const base = DATA.filter((r) => ts.every((t) => t.forms.some((f) => r._hay.includes(f))));
    const counts = {};
    for (const g of GROUPS) {
      const c = {};
      for (const r of base) if (GROUPS.every((o) => o === g || passes(r, o))) for (const v of g.get(r)) c[v] = (c[v] || 0) + 1;
      counts[g.id] = c;
    }
    const list = base.filter((r) => GROUPS.every((g) => passes(r, g)));
    const by = {
      downloads: (a, b) => b.downloads - a.downloads || b.likes - a.likes,
      likes: (a, b) => b.likes - a.likes || b.downloads - a.downloads,
      updated: (a, b) => (b.updated || "").localeCompare(a.updated || ""),
      name: (a, b) => a.id.localeCompare(b.id),
    }[state.sort] || ((a, b) => b.downloads - a.downloads);
    if (ts.length && state.sort === "downloads") {
      const forms = allForms(ts);
      list.sort((a, b) => (forms.some((f) => b._name.includes(f)) - forms.some((f) => a._name.includes(f))) || by(a, b));
    } else list.sort(by);
    return { ts, list, counts };
  }

  // ------------------------------------------------------------ rendering

  function names(gid) {
    return { task: NAMES.task, role: NAMES.role, mod: NAMES.mod, lic: LICENCES, acc: ACCESS }[gid] || {};
  }

  function renderFilters(counts) {
    els.filters.innerHTML = GROUPS.map((g) => {
      const nm = names(g.id);
      let vals = Object.keys(nm).filter((v) => counts[g.id][v] || state.sel[g.id].has(v));
      if (!g.fixed) vals.sort((a, b) => (counts[g.id][b] || 0) - (counts[g.id][a] || 0));
      if (!vals.length) return "";
      const opts = vals.map((v) => {
        const n = counts[g.id][v] || 0;
        const on = state.sel[g.id].has(v);
        return { on, html: `<label class="opt${n ? "" : " is-zero"}"><input type="checkbox" data-g="${g.id}" value="${esc(v)}"${on ? " checked" : ""}>
          <span>${esc(nm[v])}</span><span class="opt-count">${n.toLocaleString()}</span></label>` };
      });
      const active = g.id === "role" ? (isDefaultRoles() ? 0 : state.sel.role.size) : state.sel[g.id].size;
      return ABN.group(g.id, g.label, opts, active);
    }).join("");
    const active = GROUPS.reduce((n, g) => n + (g.id === "role" ? (isDefaultRoles() ? 0 : 1) : state.sel[g.id].size), 0);
    els.filterCount.textContent = active ? `(${active} on)` : "";
    els.reset.hidden = !active && !state.q;
    const chips = [];
    for (const g of GROUPS) {
      if (g.id === "role") { if (!isDefaultRoles()) chips.push({ g: "role", v: "", label: "Role of Bangla: " + [...state.sel.role].map((v) => names("role")[v] || v).join(", ") }); continue; }
      for (const v of state.sel[g.id]) chips.push({ g: g.id, v, label: names(g.id)[v] || v });
    }
    ABN.chips(document.getElementById("chips"), chips);
  }

  let POPULAR = [];
  function renderBars() {
    if (!POPULAR.length) {
      const c = {};
      for (const r of DATA) if (r.role !== "multilingual_many" && r.task !== "other") c[r.task] = (c[r.task] || 0) + 1;
      POPULAR = Object.entries(c).sort((a, b) => b[1] - a[1]).slice(0, 6).map(([t]) => [t, NAMES.task[t] || t]);
    }
    ABN.popular(state.sel.task, POPULAR);
  }

  function tag(group, value, extra = "") {
    const name = names(group)[value];
    if (!name) return "";
    const on = state.sel[group].has(value) && !(group === "role" && isDefaultRoles());
    return `<button type="button" class="tag ${extra}${on ? " is-on" : ""}" data-tag-g="${group}" data-tag-v="${esc(value)}" title="Show only: ${esc(name)}">${esc(name)}</button>`;
  }

  function item(r, ts) {
    const [owner, ...rest] = r.id.split("/");
    const tags = [
      r.task !== "other" ? tag("task", r.task, "tag-task") : "",
      r.role !== "primary" ? tag("role", r.role) : "",
      r.mod !== "text" ? tag("mod", r.mod) : "",
      r.gated ? tag("acc", "gated") : "",
    ].join("");
    const stats = [
      `<span>${num(r.downloads)} downloads</span>`,
      r.likes ? `<span>${num(r.likes)} likes</span>` : "",
      r.updated ? `<span>Updated ${esc(r.updated)}</span>` : "",
      r.license ? `<span>Licence ${esc(r.license)}</span>` : "",
      r.copies ? `<span>${r.copies} cop${r.copies === 1 ? "y" : "ies"} folded in</span>` : "",
    ].filter(Boolean).join("");
    const papers = (r.papers || []).map((p) =>
      `<a href="index.html#q=${encodeURIComponent('"' + p.t + '"')}">Paper in our list</a>`).join("");
    const arxiv = (r.arxiv || []).slice(0, 2).map((a) => `<a href="https://arxiv.org/abs/${esc(a)}">arXiv ${esc(a)}</a>`).join("");
    return `<li class="paper res">
      <h3 class="paper-title"><a href="${esc(r.url)}"><span class="res-owner">${hl(owner, ts)}/</span>${hl(rest.join("/"), ts)}</a></h3>
      ${r.desc ? `<p class="res-desc">${hl(r.desc, ts)}</p>` : ""}
      <p class="res-stats">${stats}</p>
      ${tags ? `<div class="tags">${tags}</div>` : ""}
      <div class="actions"><a href="${esc(r.url)}">Open on Hugging Face</a>${papers}${arxiv}</div>
    </li>`;
  }

  function render(keep = false) {
    if (!keep) state.shown = PAGE;
    const r = compute();
    renderFilters(r.counts);
    renderBars();
    const n = r.list.length;
    const noun = KIND === "datasets" ? "dataset" : "model";
    const hidden = state.sel.role.has("multilingual_many") ? 0 : (r.counts.role.multilingual_many || 0);
    els.note.innerHTML = (hidden
      ? `${hidden.toLocaleString()} broadly multilingual ${noun}${hidden === 1 ? "" : "s"} that also cover Bangla ${hidden === 1 ? "is" : "are"} hidden. <button type="button" class="link" data-show-many>Include ${hidden === 1 ? "it" : "them"}</button>. `
      : "") + esc(NOTE);
    els.count.textContent = `${n.toLocaleString()} ${noun}${n === 1 ? "" : "s"}`;
    els.empty.hidden = n > 0;
    els.results.setAttribute("aria-busy", "false");
    els.results.innerHTML = r.list.slice(0, state.shown).map((x) => item(x, r.ts)).join("");
    const left = n - state.shown;
    els.more.hidden = left <= 0;
    els.more.textContent = `Show ${Math.min(PAGE, left)} more of ${left.toLocaleString()}`;
    writeHash();
  }

  // ------------------------------------------------------------ events

  function toggle(g, v, on) {
    const s = state.sel[g];
    if (on === undefined) on = !s.has(v);
    on ? s.add(v) : s.delete(v);
  }

  function bind() {
    let t;
    els.q.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { state.q = els.q.value.trim(); render(); }, 120); });
    document.addEventListener("keydown", (e) => {
      if (e.key === "/" && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) { e.preventDefault(); els.q.focus(); }
      else if (e.key === "Escape" && document.activeElement === els.q && els.q.value) { els.q.value = ""; state.q = ""; render(); }
    });
    els.filters.addEventListener("change", (e) => {
      const cb = e.target.closest("input[data-g]");
      if (!cb) return;
      toggle(cb.dataset.g, cb.value, cb.checked);
      render();
      const again = els.filters.querySelector(`input[data-g="${cb.dataset.g}"][value="${CSS.escape(cb.value)}"]`);
      if (again) again.focus();
    });
    document.getElementById("popular").addEventListener("click", (e) => {
      const b = e.target.closest("[data-pop]");
      if (!b) return;
      toggle("task", b.dataset.pop);
      render();
      const again = document.querySelector(`[data-pop="${CSS.escape(b.dataset.pop)}"]`);
      if (again) again.focus();
    });
    ABN.bindGroups(els.filters, () => render(true));
    document.getElementById("chips").addEventListener("click", (e) => {
      const c = e.target.closest("[data-chip-g]");
      if (!c) return;
      if (c.dataset.chipG === "role") state.sel.role = new Set(DEFAULT_ROLES);
      else state.sel[c.dataset.chipG].delete(c.dataset.chipV);
      render();
      els.results.focus();
    });
    els.note.addEventListener("click", (e) => {
      if (!e.target.closest("[data-show-many]")) return;
      state.sel.role.add("multilingual_many");
      render();
    });
    els.results.addEventListener("click", (e) => {
      const b = e.target.closest("[data-tag-g]");
      if (!b) return;
      toggle(b.dataset.tagG, b.dataset.tagV);
      render();
      els.results.focus();
    });
    els.sort.addEventListener("change", () => { state.sort = els.sort.value; render(); });
    els.more.addEventListener("click", () => {
      const first = state.shown;
      state.shown += PAGE;
      render(true);
      const next = els.results.children[first];
      if (next) next.querySelector("a").focus({ preventScroll: true });
    });
    const reset = () => {
      state.q = ""; els.q.value = "";
      for (const g of GROUPS) state.sel[g.id] = new Set(g.id === "role" ? DEFAULT_ROLES : []);
      render();
    };
    els.reset.addEventListener("click", reset);
    els.emptyReset.addEventListener("click", reset);
    window.addEventListener("hashchange", () => { readHash(); els.q.value = state.q; els.sort.value = state.sort; render(); });
    const wide = matchMedia("(min-width: 64rem)");
    const sync = () => { els.filtersBox.open = wide.matches; };
    sync();
    wide.addEventListener("change", sync);
  }

  fetch(`${KIND}.json?v=${encodeURIComponent(V)}`)
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(({ meta, items }) => {
      NAMES = meta.names;
      DATA = items.map((r) => Object.assign(r, {
        lic: licence(r.license),
        _name: fold(r.id),
        _hay: fold([r.id, r.author, r.desc, NAMES.task[r.task], r.hub_task].join(" ")),
      }));
      const noun = KIND === "datasets" ? "datasets" : "models";
      const bangla = DATA.filter((r) => r.role === "primary").length;
      NOTE = KIND === "models"
        ? "Quantized versions of a model (GGUF, AWQ and similar) are folded into the model they were made from."
        : "Repositories with an identical card are folded into the most downloaded copy.";
      readHash();
      els.q.value = state.q;
      els.sort.value = state.sort;
      bind();
      render();
    })
    .catch(() => {
      els.results.setAttribute("aria-busy", "false");
      els.results.innerHTML = "";
      els.count.textContent = `The ${KIND} list did not load. Reload the page to try again.`;
    });
})();
