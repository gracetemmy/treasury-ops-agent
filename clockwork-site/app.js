/* ============================================================
   Clockwork — pitch site behavior
   No dependencies. Motion is transform/opacity only.
   ============================================================ */
(function () {
  "use strict";

  var reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ── Audit data lives in dashboard.js ─────────────────────
     This file used to carry its own hand-written copy of the audit
     entries for a legacy table. Nothing rendered it any more, and a
     stale second copy of the trail — with invented gas figures and
     timestamps that didn't match audit_log.jsonl — is worse than no
     copy at all on a site whose whole claim is provenance.

     There is now exactly one source: audit_log.jsonl -> export_live.py
     -> the LIVE array in dashboard.js, kept honest by
     `python sync_dashboard.py --check`.
     ------------------------------------------------------- */

  /* ── Pipeline: light each node as the pulse reaches it ────
     The pulse animation is 6s; nodes sit at 0%, ~21%, ~42%, ~62%
     of the travel. We drive the class changes on the same clock
     so the SVG and the highlight never drift apart.
     ------------------------------------------------------- */
  function runPipeline() {
    var nodes = document.querySelectorAll(".pipeline .node");
    if (!nodes.length) return;

    if (reduced) {
      nodes.forEach(function (n) { n.classList.add("on"); });
      return;
    }

    var CYCLE = 6000;
    var AT = [0, 1290, 2560, 3760]; // ms into the cycle for each node

    function cycle() {
      nodes.forEach(function (n) { n.classList.remove("on"); });
      AT.forEach(function (t, i) {
        setTimeout(function () { nodes[i].classList.add("on"); }, t);
      });
    }

    cycle();
    setInterval(cycle, CYCLE);
  }

  /* ── Scroll reveal ───────────────────────────────────────── */
  function revealOnScroll() {
    var targets = document.querySelectorAll(".reveal");
    if (!targets.length) return;

    if (reduced || !("IntersectionObserver" in window)) {
      targets.forEach(function (t) { t.classList.add("in"); });
      return;
    }

    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        entry.target.classList.add("in");
        io.unobserve(entry.target); // reveal once; re-animating on scroll-up is noise
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });

    targets.forEach(function (t) { io.observe(t); });
  }

  /* ── Count-up for console stats ──────────────────────────── */
  function countUp() {
    var els = document.querySelectorAll("[data-count]");
    if (!els.length) return;

    els.forEach(function (el) {
      var target = parseInt(el.getAttribute("data-count"), 10);
      if (isNaN(target)) return;

      if (reduced) { el.textContent = target; return; }

      var started = false;
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (!entry.isIntersecting || started) return;
          started = true;
          io.disconnect();

          var n = 0;
          var step = function () {
            n += 1;
            el.textContent = n;
            if (n < target) setTimeout(step, 90);
          };
          step();
        });
      }, { threshold: 0.5 });

      io.observe(el);
    });
  }

  /* ── Repo link ───────────────────────────────────────────
     Single source for every [data-repo] link across the five
     pages, so the footer URL can't go stale on one of them.
     ------------------------------------------------------ */
  function wireRepoLinks() {
    var REPO = "https://github.com/gracetemmy/treasury-ops-agent";
    if (!REPO) return;
    document.querySelectorAll("[data-repo]").forEach(function (a) {
      a.href = REPO;
      a.target = "_blank";
      a.rel = "noopener";
    });
  }

  function init() {
    runPipeline();
    revealOnScroll();
    countUp();
    wireRepoLinks();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
