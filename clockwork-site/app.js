/* ============================================================
   Clockwork — pitch site behavior
   No dependencies. Motion is transform/opacity only.
   ============================================================ */
(function () {
  "use strict";

  var reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ── Real audit data ───────────────────────────────────────
     These are the actual entries produced by the agent, including
     the two failures and the aborted run. Showing the failures is
     deliberate: a log that only ever shows success isn't an audit
     trail, it's a highlight reel. Tx hashes are real and resolve
     on Base Sepolia.
     ------------------------------------------------------- */
  var EXPLORER = "https://sepolia.basescan.org/tx/";

  var ENTRIES = [
    {
      ts: "2026-08-05 11:18:02",
      trigger: "vendor-infra",
      outcome: "failed",
      state: "bad",
      tx: null,
      gas: null,
      block: null,
      note: "token_address rejected"
    },
    {
      ts: "2026-08-05 11:21:47",
      trigger: "vendor-infra",
      outcome: "failed",
      state: "bad",
      tx: null,
      gas: null,
      block: null,
      note: "token_address rejected"
    },
    {
      ts: "2026-08-05 11:26:19",
      trigger: "vendor-infra",
      outcome: "aborted",
      state: "warn",
      tx: null,
      gas: null,
      block: null,
      note: "simulation failed — not broadcast"
    },
    {
      ts: "2026-08-05 11:34:08",
      trigger: "vendor-infra",
      outcome: "completed",
      state: "ok",
      tx: "0xc2aad4ca397cf50f0aa2844f476508dc611c85fb50c771457dcaff96a3816aac",
      gas: "21000",
      block: "45080076"
    },
    {
      ts: "2026-08-05 11:47:31",
      trigger: "payroll-core-team",
      outcome: "completed",
      state: "ok",
      tx: "0x4deb969881a15de2795131bfae5cdf89475e9e3fdbdbd3d0301cc0626b17d733",
      gas: "21000",
      block: "45080432"
    },
    {
      ts: "2026-08-05 11:50:12",
      trigger: "grant-milestone-1",
      outcome: "completed",
      state: "ok",
      tx: "0x6ea6c402d3e9164fdf494fc67567b424c8c981071867f115bfb156ac69ce8da2",
      gas: "21000",
      block: "45080515"
    }
  ];

  function shortHash(h) {
    return h.slice(0, 10) + "…" + h.slice(-6);
  }

  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  /* ── Log table: newest first, staggered entry ─────────────
     dashboard.js now owns the audit table with filtering, sorting
     and charts. This simpler renderer stays for any page that opts
     in with [data-legacy-log], so the two can't fight over #logBody.
     ------------------------------------------------------- */
  function renderLog() {
    var body = document.querySelector("[data-legacy-log]");
    if (!body) return;


    var rows = ENTRIES.slice().reverse();

    rows.forEach(function (e, i) {
      var tr = document.createElement("tr");
      // Stagger so entries land like a log being tailed, not all at once.
      tr.style.animationDelay = reduced ? "0ms" : (i * 70) + "ms";

      var txCell = e.tx
        ? '<a href="' + EXPLORER + e.tx + '" target="_blank" rel="noopener" title="' + e.tx + '">' + shortHash(e.tx) + "</a>"
        : '<span class="dim">' + esc(e.note || "—") + "</span>";

      tr.innerHTML =
        "<td>" + esc(e.ts) + "</td>" +
        "<td>" + esc(e.trigger) + "</td>" +
        '<td><span class="st st-' + e.state + '">' + esc(e.outcome) + "</span></td>" +
        "<td>" + txCell + "</td>" +
        '<td class="ta-r">' + (e.gas ? esc(e.gas) : '<span class="dim">—</span>') + "</td>" +
        "<td>" + (e.block ? esc(e.block) : '<span class="dim">—</span>') + "</td>";

      body.appendChild(tr);
    });
  }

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
     Left as a placeholder rather than inventing a URL — point
     these at the real repo before submitting.
     ------------------------------------------------------ */
  function wireRepoLinks() {
    var REPO = ""; // e.g. "https://github.com/you/clockwork"
    if (!REPO) return;
    document.querySelectorAll("[data-repo]").forEach(function (a) {
      a.href = REPO;
      a.target = "_blank";
      a.rel = "noopener";
    });
  }

  function init() {
    renderLog();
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
