// Reading list: from the link (#k=a,b,c) if there is one, else from this browser.
(() => {
  "use strict";
  const V = new URL(document.currentScript.src).searchParams.get("v") || "dev";
  const $ = (id) => document.getElementById(id);
  const { esc } = ABN;
  fetch(`papers.json?v=${V}`).then((r) => r.json()).then(({ papers }) => {
    const by = new Map();
    papers.forEach((p) => { by.set(p.k, p); (p.also || []).forEach((q) => by.set(q.k, p)); });
    let shared = null;
    const read = () => {
      const m = location.hash.match(/k=([^&]+)/);
      shared = m ? decodeURIComponent(m[1]).split(",").filter((k) => by.has(k)) : null;
    };
    const items = () => (shared || ABN.saved()).map((k) => by.get(k)).filter(Boolean);
    const draw = () => {
      const ps = items();
      $("l-items").innerHTML = ps.map((p) => `<li class="mini"><a class="mini-t" href="paper/${esc(p.k)}.html">${esc(p.t)}</a>
        <span class="mini-m">${esc(p.a.slice(0, 4).join(", "))}${p.a.length > 4 ? ` and ${p.a.length - 4} more` : ""}</span>
        <span class="mini-m">${esc([p.v, p.y].filter(Boolean).join(", "))}</span>
        ${shared ? "" : `<button type="button" class="act" data-drop="${esc(p.k)}">Remove</button>`}</li>`).join("");
      $("l-empty").hidden = ps.length > 0;
      ["l-share", "l-bib"].forEach((i) => { $(i).disabled = !ps.length; });
      $("l-clear").hidden = !!shared || !ps.length;
      $("l-add").hidden = !shared;
      if (shared) $("list-lede").textContent = `Someone shared this list of ${ps.length} paper${ps.length === 1 ? "" : "s"} with you.`;
    };
    $("l-items").addEventListener("click", (e) => {
      const b = e.target.closest("[data-drop]");
      if (b) { ABN.save(b.dataset.drop, false); draw(); }
    });
    $("l-share").addEventListener("click", async () => {
      const u = `${location.origin}${location.pathname}#k=${items().map((p) => p.k).join(",")}`;
      ABN.toast((await ABN.copy(u)) ? "Copied the link" : "Could not copy the link");
    });
    $("l-bib").addEventListener("click", () => ABN.download("bangla-nlp-list.bib", items().map((p) => p.bib).join("\n\n") + "\n"));
    $("l-add").addEventListener("click", () => { shared.forEach((k) => ABN.save(k, true)); location.hash = ""; });
    $("l-clear").addEventListener("click", () => { ABN.saved().forEach((k) => ABN.save(k, false)); draw(); });
    window.addEventListener("hashchange", () => { if (!location.hash.includes("k=")) location.replace("list.html"); read(); draw(); });
    read(); draw();
  });
})();
