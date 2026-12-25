// Shared by every page: theme toggle and the GitHub star count.
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const V = new URL(document.currentScript.src).searchParams.get("v") || "dev";

  const themeBtn = $("theme");
  const isDark = () => (document.documentElement.dataset.theme ||
    (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark";
  const labelTheme = () => themeBtn.setAttribute("aria-label", isDark() ? "Switch to light mode" : "Switch to dark mode");
  labelTheme();
  themeBtn.addEventListener("click", () => {
    const next = isDark() ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch {}
    labelTheme();
  });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", labelTheme);

  fetch("https://api.github.com/repos/sakhadib/Awesome-Bangla-NLP-Papers")
    .then((r) => (r.ok ? r.json() : null))
    .then((d) => {
      if (!d || !(d.stargazers_count > 0)) return;
      const el = $("star-count");
      el.textContent = d.stargazers_count.toLocaleString();
      el.hidden = false;
      $("star").setAttribute("aria-label", `Star on GitHub, ${d.stargazers_count} stars`);
    })
    .catch(() => {});


  // Footer status strip, from site/status.json written at each deploy.
  fetch(`status.json?v=${encodeURIComponent(V)}`)
    .then((r) => (r.ok ? r.json() : null))
    .then((st) => {
      if (!st || !$("ft-status")) return;
      const fmt = (d) => d.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
      const last = new Date(st.refreshed + "T00:00:00Z");
      const next = new Date(Date.UTC(last.getUTCFullYear(), last.getUTCMonth() + 1, 1));
      const days = (Date.now() - last) / 864e5;
      const fresh = days <= 40;
      $("ft-dot").classList.add(fresh ? "is-ok" : "is-late");
      $("ft-state").textContent = fresh ? "All sources up to date" : "Monthly update is late";
      const show = (id, text) => { const el = $(id); el.textContent = text; el.hidden = false; };
      show("ft-last", `Last refreshed ${fmt(last)}`);
      show("ft-next", `Next update ${fmt(next)}`);
      const total = (st.papers || 0) + (st.datasets || 0) + (st.models || 0);
      show("ft-count", `${total.toLocaleString()} entries indexed`);
    })
    .catch(() => {});
})();

// Shared by the papers, datasets and models pages: filter groups that fold,
// a short list per group, chips for active filters, and popular task buttons.
window.ABN = (() => {
  "use strict";
  const LIMIT = 5;
  const open = new Set(["task", "role"]);
  const more = new Set();
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const CHEVRON = '<svg class="group-chev" aria-hidden="true" viewBox="0 0 24 24" width="16" height="16"><path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';

  // opts: [{ html, on }] in display order. Checked options always stay visible.
  function group(id, label, opts, active) {
    const isOpen = open.has(id) || (active > 0 && !open.has("!" + id));
    const all = more.has(id);
    const shown = opts.filter((o, i) => all || i < LIMIT || o.on);
    const extra = opts.length - shown.length;
    const toggle = extra > 0
      ? `<button type="button" class="group-more" data-more="${id}">Show ${extra} more</button>`
      : all && opts.length > LIMIT ? `<button type="button" class="group-more" data-more="${id}">Show fewer</button>` : "";
    return `<div class="group${isOpen ? " is-open" : ""}">
      <h3 class="group-title"><button type="button" class="group-head" data-group="${id}" aria-expanded="${isOpen}">
        <span>${esc(label)}</span>${active ? `<span class="group-on">${active}</span>` : ""}${CHEVRON}</button></h3>
      <div class="group-body"${isOpen ? "" : " hidden"}>${shown.map((o) => o.html).join("")}${toggle}</div>
    </div>`;
  }

  function bindGroups(box, rerender) {
    box.addEventListener("click", (e) => {
      const h = e.target.closest("[data-group]");
      const m = e.target.closest("[data-more]");
      if (!h && !m) return;
      if (h) {
        const id = h.dataset.group;
        const was = h.getAttribute("aria-expanded") === "true";
        open.delete(id); open.delete("!" + id);
        open.add(was ? "!" + id : id);
      } else {
        const id = m.dataset.more;
        more.has(id) ? more.delete(id) : more.add(id);
      }
      rerender();
      const id = h ? h.dataset.group : m.dataset.more;
      const back = box.querySelector(h ? `[data-group="${id}"]` : `[data-more="${id}"]`) || box.querySelector(`[data-group="${id}"]`);
      if (back) back.focus();
    });
  }

  // chips: [{ g, v, label }]
  function chips(el, list) {
    if (!el) return;
    el.innerHTML = list.map((c) =>
      `<button type="button" class="chip" data-chip-g="${esc(c.g)}" data-chip-v="${esc(c.v)}" aria-label="Remove filter: ${esc(c.label)}">${esc(c.label)}<span aria-hidden="true">×</span></button>`).join("");
    el.hidden = !list.length;
  }

  // top: [[value, label]]
  function popular(sel, top) {
    const wrap = document.getElementById("popular-wrap");
    const el = document.getElementById("popular");
    if (!el) return;
    el.innerHTML = top.map(([v, label]) =>
      `<button type="button" class="pop" data-pop="${esc(v)}" aria-pressed="${sel.has(v)}">${esc(label)}</button>`).join("");
    wrap.hidden = !top.length;
  }

  const form = document.getElementById("search-form");
  if (form) form.addEventListener("submit", (e) => {
    e.preventDefault();
    document.getElementById("q").dispatchEvent(new Event("input"));
    const res = document.querySelector(".main");
    if (res) res.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
  });

  return { group, bindGroups, chips, popular };
})();
