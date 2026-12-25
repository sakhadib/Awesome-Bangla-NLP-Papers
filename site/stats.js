// Stats page: grow the era flow one stage at a time when it scrolls into view.
(() => {
  "use strict";
  const charts = document.querySelectorAll(".st-svg.grow");
  if (!charts.length || matchMedia("(prefers-reduced-motion: reduce)").matches || !("IntersectionObserver" in window)) return;
  charts.forEach((c) => c.classList.add("is-armed"));
  const io = new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (!e.isIntersecting) continue;
      e.target.classList.add("is-in");
      io.unobserve(e.target);
    }
  }, { threshold: 0.35 });
  charts.forEach((c) => io.observe(c));
})();
