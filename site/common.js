// Shared by every page: theme toggle and the GitHub star count.
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);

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

})();
