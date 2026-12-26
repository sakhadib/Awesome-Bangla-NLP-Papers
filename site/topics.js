// Gap map: show the papers behind a square.
(() => {
  "use strict";
  const V = new URL(document.currentScript.src).searchParams.get("v") || "dev";
  const out = document.getElementById("gap-out");
  const { esc } = ABN;
  let G = null;
  const load = () => (G ? Promise.resolve(G) : fetch(`gaps.json?v=${V}`).then((r) => r.json()).then((d) => (G = d)));
  document.querySelector(".gap").addEventListener("click", (e) => {
    const b = e.target.closest(".gc");
    if (!b) return;
    document.querySelectorAll(".gc[aria-pressed]").forEach((x) => x.removeAttribute("aria-pressed"));
    b.setAttribute("aria-pressed", "true");
    load().then((g) => {
      const t = +b.dataset.t, a = +b.dataset.a, ks = g.cells[t][a];
      const name = `${g.topics[t]}, ${g.angles[a].toLowerCase()}`;
      out.innerHTML = ks.length
        ? `<h3>${esc(name)}: ${ks.length} paper${ks.length === 1 ? "" : "s"}</h3><ul class="minis">${ks.slice(0, 40).map((k) => {
            const p = g.papers[k];
            return `<li class="mini"><a class="mini-t" href="paper/${esc(k)}.html">${esc(p[0])}</a><span class="mini-m">${esc(p[1])}, ${p[2] || ""}</span></li>`;
          }).join("")}</ul>${ks.length > 40 ? `<p class="pg-note">Showing the newest 40.</p>` : ""}`
        : `<h3>${esc(name)}: no papers yet</h3><p class="pg-note">No title or abstract in this list mentions it. If you know of one, <a href="https://github.com/sakhadib/Awesome-Bangla-NLP-Papers/issues/new?template=add-paper.yml">add it</a>. If not, this could be yours.</p>`;
      out.scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    });
  });
})();
