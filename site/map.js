// The co-author map and the "how are these two connected" finder.
(() => {
  "use strict";
  const V = new URL(document.currentScript.src).searchParams.get("v") || "dev";
  const $ = (id) => document.getElementById(id);
  const { esc, fold } = ABN;
  const COLORS = ["#5AB0FF", "#FFB84D", "#8B84FF", "#FF7FA8", "#FF6B5E", "#3DDC97", "#4DD6E0", "#E59BFF", "#C8D65A", "#B9B4FF", "#F2E066", "#FF9F6B"];
  const canvas = $("map"), box = $("map-box"), tip = $("map-tip"), ctx = canvas.getContext("2d");
  let N = [], T = [], E = [], adj = [], shown = [], W = 0, H = 0, dpr = 1;
  let view = { x: 0, y: 0, k: 1 }, hover = -1, picked = -1, topic = -1, path = [], raf = 0;

  // ------------------------------------------------------------ drawing
  const X = (n) => W / 2 + (n[7] - view.x) * view.k, Y = (n) => H / 2 + (n[8] - view.y) * view.k;
  const R = (n) => Math.max(1.6, (0.9 + 1.15 * Math.sqrt(n[2])) * Math.pow(view.k / fitK(), 0.45));
  const fitK = () => Math.min(W, H) / 2.7;
  const redraw = () => { if (!raf) raf = requestAnimationFrame(draw); };

  function draw() {
    raf = 0;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    const focus = hover >= 0 ? hover : picked;
    const near = new Set(focus >= 0 ? [focus, ...adj[focus].map((e) => e[0])] : path);
    const dim = near.size > 0 || topic >= 0;
    const lit = (i) => (near.size ? near.has(i) : topic < 0 || N[i][3] === topic);
    ctx.lineWidth = 0.7;
    ctx.strokeStyle = dim ? "rgba(185,180,255,0.05)" : "rgba(185,180,255,0.17)";
    ctx.beginPath();
    for (const [a, b] of E) {
      const p = N[a], q = N[b];
      ctx.moveTo(X(p), Y(p)); ctx.lineTo(X(q), Y(q));
    }
    ctx.stroke();
    if (focus >= 0) {
      ctx.strokeStyle = "rgba(185,180,255,0.6)";
      for (const [b, w] of adj[focus]) {
        if (N[b].length < 9 || N[focus].length < 9) continue;
        ctx.lineWidth = Math.min(4, 0.6 + w * 0.35);
        ctx.beginPath(); ctx.moveTo(X(N[focus]), Y(N[focus])); ctx.lineTo(X(N[b]), Y(N[b])); ctx.stroke();
      }
    }
    if (path.length > 1) {
      ctx.strokeStyle = "#FF5C93"; ctx.lineWidth = 3; ctx.lineJoin = "round";
      ctx.beginPath();
      let on = false;
      for (const i of path) {
        const n = N[i];
        if (n.length < 9) { on = false; continue; }
        on ? ctx.lineTo(X(n), Y(n)) : ctx.moveTo(X(n), Y(n));
        on = true;
      }
      ctx.stroke();
    }
    for (const i of shown) {
      const n = N[i], x = X(n), y = Y(n), r = R(n);
      if (x < -20 || y < -20 || x > W + 20 || y > H + 20) continue;
      ctx.globalAlpha = lit(i) ? 1 : 0.16;
      ctx.fillStyle = n[3] >= 0 ? COLORS[n[3]] : "#8B90B3";
      ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fill();
      if (i === focus || path.includes(i)) { ctx.strokeStyle = "#FFFFFF"; ctx.lineWidth = 2; ctx.stroke(); }
    }
    ctx.globalAlpha = 1;
    // Names: the largest first, each only where there is room.
    ctx.font = `500 ${W < 600 ? 12 : 13}px Hind, sans-serif`;
    ctx.textAlign = "center"; ctx.textBaseline = "top";
    const taken = [], cap = path.length || focus >= 0 ? 60 : Math.round((W < 600 ? 9 : 22) * Math.pow(view.k / fitK(), 1.3));
    const order = near.size ? [...near].filter((i) => N[i].length > 7) : shown.filter((i) => lit(i));
    if (path.length) order.sort((a, b) => path.includes(b) - path.includes(a));
    let count = 0;
    for (const i of order) {
      if (count >= cap) break;
      const n = N[i], x = X(n), y = Y(n) + R(n) + 3;
      if (x < 0 || y < 0 || x > W || y > H - 14) continue;
      const w = ctx.measureText(n[0]).width / 2 + 4;
      const b = [Math.min(Math.max(x, w), W - w), y];
      if (taken.some((t) => Math.abs(t[0] - b[0]) < t[2] + w && Math.abs(t[1] - b[1]) < 16)) continue;
      taken.push([b[0], b[1], w]); count++;
      ctx.lineWidth = 3.5; ctx.strokeStyle = "#0C0F22"; ctx.strokeText(n[0], b[0], b[1]);
      ctx.fillStyle = "#FFFFFF"; ctx.fillText(n[0], b[0], b[1]);
    }
  }

  function size() {
    W = box.clientWidth; H = box.clientHeight; dpr = Math.min(2, devicePixelRatio || 1);
    canvas.width = W * dpr; canvas.height = H * dpr;
    if (view.k === 1) fit(); else redraw();
  }
  function fit() { view = { x: 0, y: 0, k: fitK() }; redraw(); }
  function frame(ids) {
    const ps = ids.map((i) => N[i]).filter((n) => n.length > 7);
    if (!ps.length) return;
    const xs = ps.map((n) => n[7]), ys = ps.map((n) => n[8]);
    const span = Math.max(Math.max(...xs) - Math.min(...xs), (Math.max(...ys) - Math.min(...ys)) * (W / H), 0.35);
    view = { x: (Math.max(...xs) + Math.min(...xs)) / 2, y: (Math.max(...ys) + Math.min(...ys)) / 2, k: Math.min((W * 0.72) / span, fitK() * 5) };
    redraw();
  }
  function zoom(f, cx = W / 2, cy = H / 2) {
    const k = Math.min(fitK() * 14, Math.max(fitK() * 0.7, view.k * f));
    view.x += (cx - W / 2) * (1 / view.k - 1 / k);
    view.y += (cy - H / 2) * (1 / view.k - 1 / k);
    view.k = k; redraw();
  }

  // ------------------------------------------------------------ pointer
  function at(x, y, slack) {
    let best = -1, d0 = 1e9;
    for (const i of shown) {
      const n = N[i], d = Math.hypot(X(n) - x, Y(n) - y) - R(n);
      if (d < slack && d < d0) { d0 = d; best = i; }
    }
    return best;
  }
  function card(i) {
    if (i < 0) { tip.hidden = true; return; }
    const n = N[i];
    const best = [...adj[i]].sort((a, b) => b[1] - a[1]).slice(0, 3).map((e) => esc(N[e[0]][0]));
    tip.innerHTML = `<b>${esc(n[0])}</b><span>${n[2]} paper${n[2] === 1 ? "" : "s"}${n[4] ? `, ${n[4] === n[5] ? n[4] : `${n[4]} to ${n[5]}`}` : ""}</span>
      <span>${n[3] >= 0 ? `Mostly ${esc(T[n[3]].toLowerCase())}` : ""}</span>${best.length ? `<span>Writes most with ${best.join(", ")}</span>` : ""}
      ${i === picked ? `<span class="tip-a"><a href="author/${encodeURIComponent(n[1])}.html">Open page</a><button type="button" data-from="${i}">Start a connection here</button></span>` : ""}`;
    tip.hidden = false;
    const w = tip.offsetWidth, h = tip.offsetHeight, x = X(n), y = Y(n);
    tip.style.left = `${Math.min(Math.max(8, x + 14), W - w - 8)}px`;
    tip.style.top = `${Math.min(Math.max(8, y - h / 2), H - h - 8)}px`;
  }
  const pts = new Map();
  let moved = 0, pinch = 0;
  canvas.addEventListener("pointerdown", (e) => { canvas.setPointerCapture(e.pointerId); pts.set(e.pointerId, [e.offsetX, e.offsetY]); moved = 0; });
  canvas.addEventListener("pointermove", (e) => {
    if (!pts.has(e.pointerId)) {
      const h = at(e.offsetX, e.offsetY, 5);
      if (h !== hover) { hover = h; canvas.style.cursor = h >= 0 ? "pointer" : "grab"; card(h >= 0 ? h : picked); redraw(); }
      return;
    }
    const old = pts.get(e.pointerId);
    pts.set(e.pointerId, [e.offsetX, e.offsetY]);
    if (pts.size === 2) {
      const [a, b] = [...pts.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]);
      if (pinch) zoom(d / pinch, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2);
      pinch = d; moved = 99;
    } else {
      moved += Math.abs(e.offsetX - old[0]) + Math.abs(e.offsetY - old[1]);
      view.x -= (e.offsetX - old[0]) / view.k; view.y -= (e.offsetY - old[1]) / view.k;
      hover = -1; card(-1); redraw();
    }
  });
  const up = (e) => {
    if (pts.delete(e.pointerId) && moved < 6 && e.type === "pointerup") {
      picked = at(e.offsetX, e.offsetY, e.pointerType === "touch" ? 16 : 6);
      hover = -1; path = []; if (picked >= 0) $("route").innerHTML = "";
      card(picked); redraw();
    }
    if (pts.size < 2) pinch = 0;
  };
  canvas.addEventListener("pointerup", up);
  canvas.addEventListener("pointercancel", up);
  canvas.addEventListener("pointerleave", () => { if (!pts.size && hover >= 0) { hover = -1; card(picked); redraw(); } });
  // The page keeps scrolling normally until the map has been clicked.
  canvas.addEventListener("wheel", (e) => {
    if (document.activeElement !== canvas && !e.ctrlKey) return;
    e.preventDefault(); card(-1); zoom(Math.exp(-e.deltaY * 0.0016), e.offsetX, e.offsetY);
  }, { passive: false });
  canvas.addEventListener("keydown", (e) => {
    const s = 60 / view.k, m = { ArrowLeft: [-s, 0], ArrowRight: [s, 0], ArrowUp: [0, -s], ArrowDown: [0, s] }[e.key];
    if (m) { view.x += m[0]; view.y += m[1]; e.preventDefault(); redraw(); }
    if (e.key === "+" || e.key === "=") zoom(1.3);
    if (e.key === "-") zoom(1 / 1.3);
  });
  $("zin").addEventListener("click", () => zoom(1.5));
  $("zout").addEventListener("click", () => zoom(1 / 1.5));
  $("zfit").addEventListener("click", () => { path = []; picked = -1; card(-1); fit(); });
  tip.addEventListener("click", (e) => {
    const b = e.target.closest("[data-from]");
    if (b) { choose("fa", +b.dataset.from); $("fb").focus(); }
  });

  // ------------------------------------------------------------ finder
  const pick = { fa: -1, fb: -1 };
  function choose(id, i) {
    pick[id] = i;
    $(id).value = N[i][0];
    shut(id);
    if (pick.fa >= 0 && pick.fb >= 0) connect();
    else { picked = i; path = []; if (N[i].length > 7) { frame([i, ...adj[i].map((e) => e[0])]); card(i); } }
  }
  const shut = (id) => { $(`${id}-l`).hidden = true; $(id).setAttribute("aria-expanded", "false"); };
  for (const id of ["fa", "fb"]) {
    let opts = [], cur = 0;
    const inp = $(id), ul = $(`${id}-l`);
    const list = () => {
      const w = fold(inp.value).split(/\s+/).filter(Boolean);
      opts = w.length ? N.map((_, i) => i).filter((i) => w.every((x) => N[i]._f.includes(x))).slice(0, 7) : [];
      cur = 0;
      ul.innerHTML = opts.map((i, j) => `<li role="option" data-i="${i}" aria-selected="${j === cur}">${esc(N[i][0])}<small>${N[i][2]}</small></li>`).join("");
      ul.hidden = !opts.length; inp.setAttribute("aria-expanded", String(!!opts.length));
    };
    inp.addEventListener("input", () => { pick[id] = -1; list(); });
    inp.addEventListener("focus", () => { if (pick[id] >= 0) inp.select(); });
    inp.addEventListener("keydown", (e) => {
      if ((e.key === "ArrowDown" || e.key === "ArrowUp") && opts.length) {
        e.preventDefault(); cur = (cur + (e.key === "ArrowDown" ? 1 : opts.length - 1)) % opts.length;
        [...ul.children].forEach((li, j) => li.setAttribute("aria-selected", String(j === cur)));
      } else if (e.key === "Enter" && opts.length && !ul.hidden) { e.preventDefault(); choose(id, opts[cur]); }
      else if (e.key === "Escape") shut(id);
    });
    inp.addEventListener("blur", () => setTimeout(() => shut(id), 150));
    ul.addEventListener("pointerdown", (e) => { const li = e.target.closest("li"); if (li) { e.preventDefault(); choose(id, +li.dataset.i); } });
  }

  function route(a, b) {
    const prev = new Int32Array(N.length).fill(-2), q = [a];
    prev[a] = -1;
    for (let h = 0; h < q.length && prev[b] === -2; h++) for (const [j] of adj[q[h]]) if (prev[j] === -2) { prev[j] = q[h]; q.push(j); }
    if (prev[b] === -2) return null;
    const out = [];
    for (let i = b; i >= 0; i = prev[i]) out.unshift(i);
    return out;
  }
  let papers = null;
  const loadPapers = () => (papers ? Promise.resolve(papers) : fetch(`papers.json?v=${V}`).then((r) => r.json()).then((d) => (papers = d.papers)));
  const person = (i) => `<a href="author/${encodeURIComponent(N[i][1])}.html">${esc(N[i][0])}</a>`;

  function connect() {
    const { fa: a, fb: b } = pick, el = $("route");
    history.replaceState(null, "", `#a=${encodeURIComponent(N[a][1])}&b=${encodeURIComponent(N[b][1])}`);
    picked = -1; card(-1);
    if (a === b) { el.innerHTML = "<p>That is the same person.</p>"; path = []; redraw(); return; }
    const r = route(a, b);
    if (!r) { path = []; redraw(); el.innerHTML = `<p>${person(a)} and ${person(b)} are not connected yet: no chain of shared papers links them.</p>`; return; }
    path = r; frame(r);
    const steps = r.length - 1;
    el.innerHTML = `<p class="route-h">${steps === 1 ? "They have written a paper together." : `Connected in ${steps} steps.`}</p>
      <ol class="route-l">${r.map((i, j) => `<li>${j ? `<span class="route-p" data-hop="${j}">…</span>` : ""}${person(i)}</li>`).join("")}</ol>
      <button type="button" class="hb" id="route-share">Copy a link to this</button>`;
    $("route-share").addEventListener("click", async () => ABN.toast((await ABN.copy(location.href)) ? "Copied the link" : "Could not copy the link"));
    loadPapers().then((P) => {
      r.forEach((i, j) => {
        const s = el.querySelector(`[data-hop="${j}"]`);
        if (!s) return;
        const x = N[r[j - 1]][0], y = N[i][0];
        const both = P.filter((p) => p.role !== "passing" && p.a.length <= 40 && p.a.includes(x) && p.a.includes(y)).sort((p, q) => q.cited - p.cited);
        if (both.length) s.innerHTML = `wrote <a href="paper/${esc(both[0].k)}.html">${esc(both[0].t)}</a>${both.length > 1 ? ` and ${both.length - 1} more` : ""} with`;
      });
    });
  }

  $("frand").addEventListener("click", () => {
    const pool = N.map((n, i) => i).filter((i) => N[i].length > 7 && N[i][2] >= 4);
    for (let t = 0; t < 60; t++) {
      const a = pool[Math.floor(Math.random() * pool.length)], b = pool[Math.floor(Math.random() * pool.length)];
      const r = a !== b && route(a, b);
      if (r && r.length >= 4) { pick.fa = a; pick.fb = b; $("fa").value = N[a][0]; $("fb").value = N[b][0]; connect(); return; }
    }
  });

  // ------------------------------------------------------------ start
  fetch(`people.json?v=${V}`).then((r) => r.json()).then((d) => {
    N = d.nodes; T = d.topics;
    N.forEach((n) => { n._f = fold(n[0]); });
    adj = N.map(() => []);
    d.edges.forEach(([a, b, w]) => { adj[a].push([b, w]); adj[b].push([a, w]); });
    adj.forEach((l) => l.sort((x, y) => y[1] - x[1]));
    shown = N.map((_, i) => i).filter((i) => N[i].length > 7);
    E = d.edges.filter(([a, b]) => N[a].length > 7 && N[b].length > 7);
    $("map-legend").innerHTML = T.map((t, i) => `<button type="button" data-t="${i}" aria-pressed="false"><i style="background:${COLORS[i]}"></i>${esc(t)}</button>`).join("");
    $("map-legend").addEventListener("click", (e) => {
      const b = e.target.closest("[data-t]");
      if (!b) return;
      topic = topic === +b.dataset.t ? -1 : +b.dataset.t;
      document.querySelectorAll("#map-legend button").forEach((x) => x.setAttribute("aria-pressed", String(+x.dataset.t === topic)));
      path = []; picked = -1; card(-1); redraw();
    });
    new ResizeObserver(size).observe(box);
    size();
    if (document.fonts) document.fonts.ready.then(redraw);
    const h = new URLSearchParams(location.hash.slice(1)), find = (s) => N.findIndex((n) => n[1] === s);
    const a = find(h.get("a")), b = find(h.get("b"));
    if (a >= 0) choose("fa", a);
    if (b >= 0) choose("fb", b);
  }).catch(() => { $("route").innerHTML = "<p>The map did not load. Reload the page to try again.</p>"; });
})();
