// People directory: search, filter by topic, sort.
(() => {
  "use strict";
  const V = new URL(document.currentScript.src).searchParams.get("v") || "dev";
  const $ = (id) => document.getElementById(id);
  const PAGE = 60;
  const { esc, fold } = ABN;
  let N = [], T = [], shown = PAGE;

  const sorts = {
    n: (a, b) => b[2] - a[2] || b[5] - a[5] || a[0].localeCompare(b[0]),
    f: (a, b) => b[6] - a[6] || b[2] - a[2],
    r: (a, b) => b[5] - a[5] || b[2] - a[2],
    a: (a, b) => a[0].localeCompare(b[0]),
  };

  function render() {
    const words = fold($("pq").value).split(/\s+/).filter(Boolean);
    const t = $("ptopic").value;
    const by = $("psort").value;
    const list = N.filter((x) => (t === "" || x[3] === +t) && words.every((w) => x._f.includes(w))).sort(sorts[by]);
    $("pcount").textContent = `${list.length.toLocaleString()} ${list.length === 1 ? "person" : "people"}`;
    const top = by === "f" ? Math.max(1, ...list.map((x) => x[6])) : Math.max(1, ...list.map((x) => x[2]));
    $("plist").innerHTML = list.slice(0, shown).map((x) => {
      const n = by === "f" ? x[6] : x[2];
      const yrs = x[4] ? (x[4] === x[5] ? x[4] : `${x[4]} to ${x[5]}`) : "";
      return `<li><a href="author/${encodeURIComponent(x[1])}.html"><span class="pl-n">${esc(x[0])}</span>
        <span class="pl-t">${x[3] >= 0 ? esc(T[x[3]]) : ""}</span><span class="pl-y">${yrs}</span>
        <span class="pl-b"><i style="width:${(100 * n) / top}%"></i></span><span class="pl-c">${n}</span></a></li>`;
    }).join("");
    const left = list.length - shown;
    $("pmore").hidden = left <= 0;
    $("pmore").textContent = `Show ${Math.min(PAGE, left)} more of ${left.toLocaleString()}`;
  }

  fetch(`people.json?v=${V}`).then((r) => r.json()).then((d) => {
    N = d.nodes; T = d.topics;
    N.forEach((x) => { x._f = fold(x[0]); });
    $("ptopic").insertAdjacentHTML("beforeend", T.map((t, i) => `<option value="${i}">${esc(t)}</option>`).join(""));
    const reset = () => { shown = PAGE; render(); };
    $("pq").addEventListener("input", reset);
    $("ptopic").addEventListener("change", reset);
    $("psort").addEventListener("change", reset);
    $("pmore").addEventListener("click", () => { shown += PAGE; render(); });
    render();
  }).catch(() => { $("pcount").textContent = "The list did not load. Reload the page to try again."; });
})();
