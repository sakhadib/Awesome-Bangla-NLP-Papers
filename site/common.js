// Shared by every page: theme toggle and the GitHub star count.
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const V = new URL(document.currentScript.src).searchParams.get("v") || "dev";
  const HOME = new URL(".", document.currentScript.src);   // the site's root, also from paper/ and author/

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
  fetch(new URL(`status.json?v=${encodeURIComponent(V)}`, HOME))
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

  // ------------------------------------------------------------ names, copy, toast, my list

  const fold = (s) => String(s || "").toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g, "")
    .replace(/ı/g, "i").replace(/ł/g, "l").replace(/ø/g, "o").replace(/đ/g, "d").replace(/ß/g, "ss").replace(/æ/g, "ae");
  // Same rule as slug() in scripts/people.py.
  const slug = (name) => fold(name).split(/[^\p{L}\p{N}_]+/u).filter(Boolean).join("-") || "author";

  let toastTimer;
  function toast(msg, href, label) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    if (href) {
      const a = document.createElement("a");
      a.href = href; a.textContent = label;
      el.append(" ", a);
    }
    el.classList.add("is-on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("is-on"), href ? 3500 : 1800);
  }

  async function copy(text) {
    try { await navigator.clipboard.writeText(text); return true; } catch {
      const ta = document.createElement("textarea");
      ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
      document.body.append(ta); ta.select();
      const ok = document.execCommand("copy");
      ta.remove();
      return ok;
    }
  }

  function download(name, text) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type: "application/x-bibtex;charset=utf-8" }));
    a.download = name;
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  let memory = [];
  const saved = () => { try { return JSON.parse(localStorage.getItem("abn-list")) || []; } catch { return memory; } };
  function save(k, on) {
    const l = saved().filter((x) => x !== k);
    if (on) l.push(k);
    memory = l;
    try { localStorage.setItem("abn-list", JSON.stringify(l)); } catch {}
    badge();
  }
  const listLink = document.getElementById("mylist");
  function badge() {
    const l = saved();
    if (listLink) { listLink.hidden = !l.length; document.getElementById("mylist-n").textContent = l.length; }
    document.querySelectorAll("[data-save]").forEach((b) => {
      const on = l.includes(b.dataset.save);
      b.setAttribute("aria-pressed", String(on));
      b.textContent = on ? "Saved" : (b.classList.contains("act") ? "Save" : "Save to my list");
    });
  }
  document.addEventListener("click", async (e) => {
    const s = e.target.closest("[data-save]");
    if (s) {
      const on = s.getAttribute("aria-pressed") !== "true";
      save(s.dataset.save, on);
      if (on) toast("Saved.", listLink ? listLink.href : "list.html", "Open my list"); else toast("Removed from my list");
    }
    const c = e.target.closest("[data-copy]");
    if (c) toast((await copy(document.querySelector(c.dataset.copy).textContent)) ? "Copied" : "Could not copy. Select the text instead.");
  });
  badge();

  // On a phone the menu scrolls sideways, so bring the current page into view.
  const here = document.querySelector('.sections [aria-current="page"]');
  if (here) here.parentElement.scrollLeft = here.offsetLeft - here.parentElement.offsetLeft - 60;

  // Counts page views with GoatCounter: no cookies. Skipped on local copies and forks.
  if (location.hostname === "awesomebanglanlp.org") {
    const gc = document.createElement("script");
    gc.async = true;
    gc.src = "https://gc.zgo.at/count.js";
    gc.dataset.goatcounter = "https://awesomebanglanlp.goatcounter.com/count";
    document.head.append(gc);
    views();
  }

  // Shows how often this page was opened, under its heading, and the whole site's total in the footer.
  // GoatCounter answers 404 for a page nobody has opened before, so the reader is the first.
  function views() {
    const get = async (path) => {
      const r = await fetch(`https://awesomebanglanlp.goatcounter.com/counter/${encodeURIComponent(path)}.json`);
      if (r.status === 404) return 1;
      if (!r.ok) throw new Error(r.status);
      return Math.max(1, Number((await r.json()).count.replace(/\D/g, "")));
    };
    const canon = document.querySelector('link[rel="canonical"]');
    const under = document.querySelector(".hero .pg-where") || document.querySelector(".hero .hero-lede");
    if (canon && under) {
      const p = document.createElement("p");
      p.className = "views";
      under.after(p);
      get(new URL(canon.href).pathname).then((n) => {
        p.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12z"/><circle cx="12" cy="12" r="2.8"/></svg>';
        p.append(`${n.toLocaleString("en")} ${n === 1 ? "view" : "views"}`);
      }).catch(() => {});
    }
    const list = document.getElementById("ft-status");
    if (list) get("TOTAL").then((n) => {
      const li = document.createElement("li");
      li.textContent = `${n.toLocaleString("en")} site ${n === 1 ? "view" : "views"}`;
      list.append(li);
    }).catch(() => {});
  }

  // Treat Bangla, Bengali and বাংলা as equivalent search terms unless quoted.
  const BANGLA_TERMS = ["bangla", "bengali", "বাংলা"];
  const termForms = (t, exact = false) => (!exact && BANGLA_TERMS.includes(t) ? BANGLA_TERMS : [t]);
  function parseTerms(q, foldFn = fold) {
    const out = [];
    const re = /"([^"]+)"|(\S+)/g;
    let m;
    while ((m = re.exec(q || ""))) {
      const exact = m[1] !== undefined;
      const text = foldFn(exact ? m[1] : m[2]).trim();
      if (text) out.push({ text, exact, forms: termForms(text, exact) });
    }
    return out;
  }

  // The same display name can belong to multiple author profiles.
  function identifyPeople(data) {
    const counts = new Map();
    for (const n of data.nodes) counts.set(fold(n[0]), (counts.get(fold(n[0])) || 0) + 1);
    for (const n of data.nodes) {
      const p = data.profiles?.[n[1]] || {};
      if (p.unresolved) n._detail = "Unresolved name";
      else if (p.orcid) n._detail = `ORCID ${p.orcid}`;
      else if (p.openalex?.length) n._detail = `OpenAlex ${p.openalex.join(", ")}`;
      else n._detail = "Unresolved name";
      n._ambiguous = counts.get(fold(n[0])) > 1;
      const openalex = (p.openalex || []).join(" ");
      n._f = fold(`${n[0]} ${n._detail} ${openalex}`);
    }
  }
  return { group, bindGroups, chips, popular, esc, fold, slug, parseTerms, identifyPeople, toast, copy, download, saved, save, badge };
})();
