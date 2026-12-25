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
