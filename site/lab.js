// The lab: a topic machine, an idea checker and a monthly forgotten paper.
(() => {
  "use strict";
  const V = new URL(document.currentScript.src).searchParams.get("v") || "dev";
  const $ = (id) => document.getElementById(id);
  const { esc, toast, copy } = ABN;
  const NEW = "https://github.com/sakhadib/Awesome-Bangla-NLP-Papers/issues/new?template=";
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const fmt = (n) => n.toLocaleString("en-US");
  const pick = (a) => a[Math.floor(Math.random() * a.length)];
  const see = (el) => el.scrollIntoView({ block: "start", behavior: calm ? "auto" : "smooth" });
  const home = location.href.split("#")[0];
  let L = null, last = "", current = null;

  const paperLi = ([k, t, y]) => `<li><a href="paper/${esc(k)}.html">${esc(t)}</a> <small>${y || ""}</small></li>`;
  const resLi = ([id, u, n]) => `<li><a href="${esc(u)}">${esc(id)}</a> <small>${fmt(n)} downloads</small></li>`;

  // ------------------------------------------------------------ topic machine
  function spin(el, names, final, ms) {
    const list = calm ? [final] : [el.lastElementChild.textContent, ...Array.from({ length: 14 }, () => pick(names)), final];
    el.style.transition = "none"; el.style.transform = "none";
    el.innerHTML = list.map((n) => `<span>${esc(n)}</span>`).join("");
    if (calm) return;
    el.offsetHeight;   // start from the top
    el.style.transition = `transform ${ms}ms cubic-bezier(.12,.7,.18,1)`;
    el.style.transform = `translateY(-${(list.length - 1) * el.firstElementChild.offsetHeight}px)`;
  }

  function show(i, move) {
    current = i;
    const t = L.topics[i.t], el = $("idea");
    const seen = new Set(i.data.map((d) => d[0]));
    const data = [...i.data, ...t.data.filter((d) => !seen.has(d[0]))].slice(0, 3);
    el.hidden = false;
    el.innerHTML = `<p class="idea-w">${esc(t.n)} × ${esc(L.angles[i.a].toLowerCase())}, ${i.have.length ? i.have.length > 1 ? `${i.have.length} papers in this list touch both` : "1 paper in this list touches both" : "no paper in this list touches both"}</p>
      <h2>${esc(i.h)}</h2><p class="idea-p">${esc(i.p)}</p>
      <div class="idea-a"><button type="button" class="btn btn-solid" id="i-check">Has it been done?</button>
        <button type="button" class="btn" id="i-copy">Copy the idea</button><button type="button" class="btn" id="i-again">Pull again</button></div>
      <div class="kit">
        <div><h3>Read first</h3><ul>${[...i.have, ...t.read].slice(0, 4).map(paperLi).join("")}</ul></div>
        <div><h3>Data that may help</h3><ul>${data.map(resLi).join("") || "<li>Nothing yet. Making it would be half the thesis.</li>"}</ul></div>
        <div><h3>Models to start from</h3><ul>${t.models.map(resLi).join("")}</ul></div>
        <div><h3>People working on ${esc(t.n.toLowerCase())}</h3><ul>${t.people.map(([a, s, n]) => `<li><a href="author/${encodeURIComponent(s)}.html">${esc(a)}</a> <small>${n} recent paper${n > 1 ? "s" : ""}</small></li>`).join("")}</ul></div>
      </div>`;
    history.replaceState(null, "", `#idea=${i.id}`);
    $("i-check").addEventListener("click", () => { $("dq").value = i.h; see($("done-inator")); check(i.h); });
    $("i-copy").addEventListener("click", async () => toast((await copy(`${i.h}\n${i.p}\n${home}#idea=${i.id}`)) ? "Copied, with a link" : "Could not copy. Select the text instead."));
    $("i-again").addEventListener("click", () => { see($("topic-inator")); pull(); });
    if (move) see(el);
  }

  let busy = false;
  function pull() {
    if (busy || !L) return;
    const t = $("ltopic").value;
    const pool = L.ideas.filter((i) => (t === "" || i.t === +t) && i.id !== last);
    if (!pool.length) { toast("Every corner of that topic has papers now. Try another."); return; }
    const i = pick(pool);
    last = i.id; busy = true;
    $("lever").classList.add("is-down");
    setTimeout(() => $("lever").classList.remove("is-down"), 420);
    spin($("r1"), L.topics.map((x) => x.n), L.topics[i.t].n, 1100);
    spin($("r2"), L.angles, L.angles[i.a], 1700);
    setTimeout(() => { busy = false; show(i, true); }, calm ? 0 : 2050);
  }
  $("lever").addEventListener("click", pull);

  // ------------------------------------------------------------ has it been done?
  const STOP = new Set(("a an and or the of in on for to with from by at as is are was were be been being it its this that these those we our you your i my me do does did how what why when who which where whether can could should would will may not no "
    + "than then them they their there into over under about between across using use used uses based towards toward via new novel approach approaches method methods methodology system systems study studies analysis analyzing analysing improve improving improved "
    + "automatic automatically detection detect detecting detector recognition recognize recognizing recognise recognising classification classify classifying classifier identify identifying identification model models modeling modelling learning machine deep neural network networks "
    + "language languages text texts word words sentence sentences natural processing nlp task tasks build building make making create creating find finding explore exploring evaluate evaluating evaluation evaluate compare comparing comparison low resource resources "
    + "bangla bengali bangladesh bangladeshi bengal people real first without every some any has have had if so more most less same different also want tell know read reading write writing written say says get gets one two three many much very small large local public user users "
    + "test testing tests support good better best well answer answers answering understand understanding ask asks asked asking question everyday early ordinary").split(/\s+/));
  const BN_STOP = /^(বাংলা|বাংলায়|বাংলার|ভাষা|ভাষায়|ভাষার|জন্য|থেকে|এবং|করা|করে|নিয়ে|মডেল|দিয়ে|কি|কী|না|এর|একটি|একটা|শনাক্ত|সনাক্ত|শনাক্তকরণ|বিশ্লেষণ|বিষয়ক|সম্পর্কিত)$/;
  const plain = (s) => String(s || "").toLowerCase().normalize("NFC").replace(/[{}\\]/g, "").replace(/[’‘]/g, "'");
  const stem = (w) => w.replace(/(?:ies)$/, "y").replace(/(?:'s|s)$/, "").replace(/(?:ing|ed)$/, (m, o) => (o > 3 ? "" : m)).replace(/e$/, "");
  let docs = null, concepts = [];
  const load = () => docs || (docs = fetch(`papers.json?v=${V}`).then((r) => r.json()).then((d) => {
    concepts = L.concepts.map(([label, w, rx, bn]) => ({ label, w, rx: new RegExp(`\\b(?:${rx})\\b`, "i"), rg: new RegExp(`\\b(?:${rx})\\b`, "gi"), bn: bn.filter(Boolean) }));
    return d.papers.filter((p) => p.role !== "passing").map((p) => {
      const t = plain(p.t), ab = plain(p.ab);
      const words = (s) => new Set((s.match(/[\p{L}\p{M}\p{N}]+/gu) || []).map(stem));
      return { p, t, ab, tw: words(t), aw: words(ab), c: concepts.map((c) => (c.rx.test(t) || c.bn.some((b) => t.includes(b)) ? 1 : c.rx.test(ab) || c.bn.some((b) => ab.includes(b)) ? 0.6 : 0)) };
    });
  }).catch((e) => { docs = null; throw e; }));

  function parts(q, D) {
    const s = plain(q), out = [];
    let rest = s;   // a group takes its words, so "hate speech" is not also counted as speech
    concepts.forEach((c, i) => {
      const bn = c.bn.filter((b) => s.includes(b));
      if (!c.rx.test(rest) && !bn.length) return;
      out.push({ label: c.label, w: c.w, hit: (d) => d.c[i] });
      rest = rest.replace(c.rg, " ");
      bn.forEach((b) => { rest = rest.replace(new RegExp(`${b}[\\p{L}\\p{M}]*`, "gu"), " "); });
    });
    // The wider group adds nothing when a narrower one is there.
    const drop = (big, small) => { if (out.some((x) => small.includes(x.label))) { const i = out.findIndex((x) => x.label === big); if (i >= 0) out.splice(i, 1); } };
    drop("speech", ["speech recognition", "speech synthesis", "speaker"]);
    drop("vision and language", ["memes", "image captions", "sign language", "OCR"]);
    for (const w of new Set(rest.match(/[\p{L}\p{M}\p{N}]+/gu) || [])) {
      if (w.length < 3 || STOP.has(w) || BN_STOP.test(w) || /^\d+$/.test(w)) continue;
      const k = stem(w);
      if (STOP.has(k)) continue;
      const df = D.reduce((n, d) => n + (d.tw.has(k) || d.aw.has(k)), 0);
      if (df > 220) continue;
      out.push({ label: w, word: true, w: df ? 0.45 : 0.35, df, hit: (d) => (d.tw.has(k) ? 1 : d.aw.has(k) ? 0.6 : 0) });
    }
    return out;
  }

  function judge(q, D) {
    const P = parts(q, D), core = P.filter((x) => !x.word && x.w >= 0.7);
    const main = core.length ? core : P;
    const sum = main.reduce((n, x) => n + x.w, 0) || 1, all = P.reduce((n, x) => n + x.w, 0) || 1;
    const R = D.map((d) => {
      const m = P.map((x) => x.hit(d));
      let cov = 0, s = 0;
      P.forEach((x, i) => { s += x.w * m[i]; if (main.includes(x) && m[i]) cov += x.w; });
      return { d, m, cov: cov / sum, s: s / all };
    }).filter((r) => r.s > 0).sort((a, b) => b.s - a.s || b.d.p.cited - a.d.p.cited);
    // "Done" means the parts are what the paper is about: mostly in its title, not one passing mention in the abstract.
    const about = (r) => main.reduce((n, x) => n + x.w * r.m[P.indexOf(x)], 0) / sum;
    const all_in = R.filter((r) => r.cov > 0.99), solid = all_in.filter((r) => about(r) >= (main.length > 1 ? 0.79 : 0.99));
    // A rare word nobody covering the idea uses (such as "rickshaw") is what makes it new.
    const rare = P.filter((x) => x.word && core.length && x.df < 25);
    const full = solid.filter((r) => rare.every((x) => r.m[P.indexOf(x)]));
    return { P, main, R, all_in, solid, rare, full };
  }

  const names = (p) => (p.a.length > 2 ? `${p.a[0]} and others` : p.a.join(" and ")) || "someone";
  const join = (a) => (a.length < 2 ? a[0] : `${a.slice(0, -1).join(", ")} and ${a[a.length - 1]}`);
  async function check(q) {
    q = q.trim();
    const out = $("verdict");
    if (q.length < 6) { out.innerHTML = `<p class="pg-note">Type a few more words about your idea.</p>`; return; }
    out.innerHTML = `<p class="pg-note">Reading ${fmt(L.papers)} papers…</p>`;
    let D;
    try { D = await load(); } catch { out.innerHTML = `<p class="pg-note">The papers did not load. Check your connection and try again.</p>`; return; }
    const { P, main, R, all_in, solid, rare, full } = judge(q, D);
    const gs = `<a href="https://scholar.google.com/scholar?q=${encodeURIComponent(/bangla|bengali/i.test(q) ? q : `Bangla ${q}`)}">Google Scholar</a>`;
    if (!P.length || !R.length) { out.innerHTML = `<h3 class="vd is-none">I could not match that</h3><p class="pg-note">Name the task and the kind of text, such as “fake news in Bangla headlines”.</p>`; return; }
    const tellMore = main.length < 2 && !P.some((x) => x.word);
    const best = R.reduce((a, b) => (b.cov > a.cov ? b : a), R[0]), labels = main.map((x) => x.label);
    let h, cls, t;
    if (full.length) {
      const first = [...full].sort((a, b) => (a.d.p.y || 9999) - (b.d.p.y || 9999))[0].d.p;
      cls = "is-done"; h = main.length < 2 ? `${fmt(full.length)} papers already work on this` : full.length === 1 ? "Somebody did this" : `Done, ${fmt(full.length)} times`;
      if (main.length < 2 && full.length === 1) h = "One paper works on this";
      t = `The earliest here is from ${first.y}, by ${esc(names(first))}: <a href="paper/${esc(first.k)}.html">${esc(first.t)}</a>. ${tellMore || main.length < 2 ? "Your description is broad. Add a domain, a dialect or a kind of text to narrow it." : "Read the closest ones and look for what they left out. That is where your version starts."}`;
    } else if (all_in.length) {
      const f = solid[0] || all_in[0], odd = solid.length ? rare.filter((x) => !solid.some((r) => r.m[P.indexOf(x)])).map((x) => `“${x.label}”`) : [];
      cls = "is-part"; h = solid.length ? "The main parts are done" : "Touched, but not taken";
      t = solid.length ? `${solid.length === 1 ? "One paper covers" : `${fmt(solid.length)} papers cover`} ${esc(join(labels))}, starting with <a href="paper/${esc(f.d.p.k)}.html">${esc(f.d.p.t)}</a>. ${odd.length ? `None of them mentions ${esc(join(odd))}, so that may be your new part. ` : "None of them has every detail you typed. "}`
        : `${all_in.length === 1 ? "One paper mentions" : `${fmt(all_in.length)} papers mention`} ${esc(join(labels))} together, but none seems to be mainly about that. Read ${all_in.length === 1 ? "it" : "them"} before you decide. `;
      t += `Then check ${gs}.`;
    } else {
      const missing = main.filter((x) => !best.m[P.indexOf(x)]).map((x) => x.label);
      const pairs = [];
      for (let i = 0; i < main.length; i++) for (let j = i + 1; j < main.length; j++) if (!D.some((d) => main[i].hit(d) && main[j].hit(d))) pairs.push([main[i].label, main[j].label]);
      const open = best.cov < 0.5 || pairs.length;
      cls = open ? "is-open" : "is-part"; h = open ? "Looks open" : "Partly done";
      t = pairs.length ? `No paper in this list brings together ${esc(join(pairs[0]))}. `
        : `No paper in this list covers ${esc(join(labels))} together. The closest one leaves out ${esc(join(missing))}. `;
      t += `Check ${gs} before you celebrate: this list knows titles and abstracts, not everything.`;
    }
    const counts = P.map((x) => [x, D.reduce((n, d) => n + (x.hit(d) > 0), 0)]);
    out.innerHTML = `<h3 class="vd ${cls}">${h}</h3><p class="vd-t">${t}</p>
      <ul class="vd-c" aria-label="What I understood">${counts.map(([x, n]) => `<li>${esc(x.label)} <b>${fmt(n)}</b></li>`).join("")}</ul>
      <p class="pg-note">What I understood, and how many papers mention each.${cls === "is-done" ? ` Not what you meant? Reword it, or try ${gs}.` : ""}</p>
      <h4>Closest papers</h4><ul class="minis">${R.slice(0, 6).map(({ d: { p }, m }) => `<li class="mini"><a class="mini-t" href="paper/${esc(p.k)}.html">${esc(p.t)}</a>
        <span class="mini-m">${esc(names(p))}, ${p.y || ""}${p.cited ? `<span class="mini-c">cited by ${p.cited} here</span>` : ""}</span>
        <span class="mini-m">Matches ${esc(join(P.filter((_, i) => m[i]).map((x) => x.label)))}</span></li>`).join("")}</ul>
      <button type="button" class="btn" id="v-link">Copy a link to this check</button>`;
    $("v-link").addEventListener("click", async () => toast((await copy(`${home}#check=${encodeURIComponent(q)}`)) ? "Copied the link" : "Could not copy the link"));
  }
  $("doneform").addEventListener("submit", (e) => { e.preventDefault(); if (L) check($("dq").value); });
  $("dq").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (L) check($("dq").value); } });
  $("dq").addEventListener("focus", () => { if (L) load().catch(() => {}); }, { once: true });

  // ------------------------------------------------------------ forgotten papers
  const MONTHS = "January February March April May June July August September October November December".split(" ");
  function raise(i, thisMonth) {
    const r = L.raised[i], page = `${home.replace(/lab\.html.*$/, "")}paper/${encodeURIComponent(r.k)}.html`;
    const d = new Date();
    $("raised").innerHTML = `<div class="rz"><div class="rz-l"><p class="rz-m">${thisMonth ? `Raised for ${MONTHS[d.getMonth()]} ${d.getFullYear()}` : "Raised by you"}</p>
        <h3><a href="paper/${esc(r.k)}.html">${esc(r.t)}</a></h3>
        <p class="rz-a">${r.a.slice(0, 4).map((a) => `<a href="author/${encodeURIComponent(ABN.slug(a))}.html">${esc(a)}</a>`).join(", ")}${r.a.length > 4 ? ` and ${r.a.length - 4} more` : ""}, ${r.y}</p>
        <p class="rz-t">${esc(r.task)}</p>
        <p class="pg-note">${r.cited ? `Cited by ${r.cited} here now, so it is coming back to life.` : `We found no paper in this list that cites it${r.n ? `, and only ${r.n} anywhere else` : ", or anywhere else"}.`}</p></div>
      <div class="rz-s"><span>Score to beat, from ${r.y}</span><b>${esc(r.score)}</b><span>${esc(r.what)}</span></div></div>
      <div class="idea-a"><a class="btn btn-solid" href="${NEW}challenge.yml&title=${encodeURIComponent(`Challenge: ${r.t}`)}&paper=${encodeURIComponent(page)}">Report your score</a>
        <a class="btn" href="https://github.com/sakhadib/Awesome-Bangla-NLP-Papers/issues?q=label%3Achallenge">See attempts</a>
        <button type="button" class="btn" id="rz-next">Raise another</button></div>
      <div class="rz-h"><h4>Keep the fight fair</h4><p>Ask the authors for the original test set first. If it is gone, use another set for the same task and say so, because the two scores are then not directly comparable. Losing to a ${r.y} paper is a result worth reporting too.</p>
        ${r.data.length ? `<p>Open data on ${esc((r.tn || "the topic").toLowerCase())}: ${r.data.map(([id, u]) => `<a href="${esc(u)}">${esc(id)}</a>`).join(", ")}. <a href="datasets.html#task=${esc(r.topic)}">See all</a>.</p>` : ""}</div>`;
    $("rz-next").addEventListener("click", () => { raise((i + 1) % L.raised.length, false); });
  }

  fetch(`lab.json?v=${V}`).then((r) => r.json()).then((d) => {
    L = d;
    const now = new Date(), m = (now.getFullYear() - 2026) * 12 + now.getMonth() - 11;
    raise(((m % L.raised.length) + L.raised.length) % L.raised.length, true);
    const h = location.hash;
    if (h.startsWith("#idea=")) {
      const i = L.ideas.find((x) => x.id === h.slice(6));
      if (i) { last = i.id; $("r1").innerHTML = `<span>${esc(L.topics[i.t].n)}</span>`; $("r2").innerHTML = `<span>${esc(L.angles[i.a])}</span>`; show(i, true); }
      else toast("That corner has papers now. Pull the lever for another.");
    } else if (h.startsWith("#check=")) {
      let q = ""; try { q = decodeURIComponent(h.slice(7)); } catch {}
      $("dq").value = q; see($("done-inator")); check(q);
    } else if (h && $(h.slice(1))) $(h.slice(1)).scrollIntoView();
  }).catch(() => { $("raised").innerHTML = `<p class="pg-note">The lab did not load. Reload the page to try again.</p>`; });

  window.LAB = { load, judge: (q) => load().then((D) => judge(q, D)) };
})();
