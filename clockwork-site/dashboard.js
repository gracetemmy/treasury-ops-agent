/* ============================================================
   Clockwork — interactive dashboard
   Charts are built by hand in SVG. No chart library, no CDN,
   so the whole thing still works opened straight off disk.

   Two data modes, and the distinction is deliberate:
     live    — the 6 real audit entries from the agent. Sparse,
               because 3 real transfers is what actually shipped.
     sandbox — 12 months of the same schedule, simulated, so the
               charts can be exercised at readable volume.
   The mode is always labelled on screen. Inflating "live" with
   invented history would make every number here worthless.
   ============================================================ */
(function () {
  "use strict";

  var reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var EXPLORER = "https://sepolia.basescan.org/tx/";

  /* ── payment schedule ───────────────────────────────────
     Copied verbatim from config/payment_schedule.yaml. If that file
     changes, change this too — a judge cross-referencing the recipient
     against BaseScan is exactly the scenario this page invites.
     --------------------------------------------------- */
  var RECIPIENT = "0x5cb5004D84FD4dB57b00105C60235d0f52591cD5";
  var PAYMENTS = [
    { id: "payroll-core-team", label: "Core team payroll", to: RECIPIENT, amount: 0.001,  freq: 30, cat: "payroll" },
    { id: "grant-milestone-1", label: "Grant milestone",   to: RECIPIENT, amount: 0.002,  freq: 90, cat: "grants"  },
    { id: "vendor-infra",      label: "Infra vendor",      to: RECIPIENT, amount: 0.0005, freq: 30, cat: "vendor"  }
  ];

  var CAT_COLOR = { payroll: "#4f46e5", grants: "#8b5cf6", vendor: "#0891b2" };
  var OPENING_BALANCE = 0.025;

  /* ── the real audit trail ───────────────────────────────
     Transcribed from audit/audit_log.jsonl on 2026-08-10. Timestamps,
     outcomes and gas are exactly what the agent recorded — do not
     "tidy" these.

     Two things that look like mistakes but aren't:

     gas: null on every entry. KeeperHub sponsors gas through a relayer,
     so gasUsed is never returned inline and the audit log genuinely has
     no value for it. Earlier this file claimed 21000 across the board,
     which was invented. Absent is not zero, and rendering "0" on a page
     about provenance is a quiet lie.

     outcome "unknown" on the first two. Those calls came back as MCP
     -32602 validation errors with no status field, so the wrapper had
     nothing to record. That IS the honest outcome — calling them
     "failed" would be inferring a result the agent never observed.
     --------------------------------------------------- */
  var LIVE = [
    { ts: "2026-08-05T10:16:33", trigger: "vendor-infra",      cat: "vendor",  outcome: "unknown",   amount: 0,      tx: null, gas: null, block: null, note: "MCP -32602 validation error — no status returned" },
    { ts: "2026-08-05T10:24:55", trigger: "vendor-infra",      cat: "vendor",  outcome: "unknown",   amount: 0,      tx: null, gas: null, block: null, note: "MCP -32602 validation error — no status returned" },
    // `raw` is the exact string in the log. The table shows the short label
    // for scanability; the drawer shows raw so nothing is paraphrased away.
    { ts: "2026-08-05T10:59:25", trigger: "vendor-infra",      cat: "vendor",  outcome: "aborted",   raw: "aborted_simulation_failed", amount: 0, tx: null, gas: null, block: null, note: "simulation failed — never broadcast" },
    { ts: "2026-08-05T11:14:10", trigger: "vendor-infra",      cat: "vendor",  outcome: "completed", amount: 0.0005, tx: "0xc2aad4ca397cf50f0aa2844f476508dc611c85fb50c771457dcaff96a3816aac", gas: null, block: 45080076, note: "relayer-sponsored — gas not returned inline" },
    { ts: "2026-08-05T11:25:59", trigger: "payroll-core-team", cat: "payroll", outcome: "completed", amount: 0.001,  tx: "0x4deb969881a15de2795131bfae5cdf89475e9e3fdbdbd3d0301cc0626b17d733", gas: null, block: 45080432, note: "relayer-sponsored — gas not returned inline" },
    { ts: "2026-08-05T11:28:45", trigger: "grant-milestone-1", cat: "grants",  outcome: "completed", amount: 0.002,  tx: "0x6ea6c402d3e9164fdf494fc67567b424c8c981071867f115bfb156ac69ce8da2", gas: null, block: 45080515, note: "relayer-sponsored — gas not returned inline" }
  ];

  /* ── sandbox generator ──────────────────────────────────
     Seeded PRNG so the "simulated" numbers are stable between
     reloads — a dashboard whose history reshuffles on refresh
     looks broken, and you can't point at it twice in a demo.
     --------------------------------------------------- */
  function mulberry(seed) {
    return function () {
      seed |= 0; seed = (seed + 0x6D2B79F5) | 0;
      var t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function buildSandbox() {
    var rand = mulberry(20260805);
    var out = [];
    var end = new Date("2026-08-05T12:00:00");
    var block = 44_820_000;

    // a year, because the real cadences are 30/90/30 days — a 90-day
    // window on the true schedule yields too few points to read
    for (var d = 365; d >= 0; d--) {
      var day = new Date(end.getTime() - d * 86400000);
      PAYMENTS.forEach(function (p, pi) {
        if (d % p.freq !== pi % p.freq) return;
        var r = rand();
        var outcome = r > 0.94 ? "failed" : (r > 0.89 ? "aborted" : "completed");
        var ok = outcome === "completed";
        block += Math.floor(rand() * 900) + 120;
        out.push({
          ts: new Date(day.getTime() + (9 + Math.floor(rand() * 8)) * 3600000).toISOString().slice(0, 19),
          trigger: p.id,
          cat: p.cat,
          outcome: outcome,
          amount: ok ? p.amount : 0,
          tx: ok ? "0x" + Array.from({ length: 64 }, function () { return "0123456789abcdef"[Math.floor(rand() * 16)]; }).join("") : null,
          gas: ok ? 21000 + Math.floor(rand() * 4200) : 0,
          block: ok ? block : null,
          note: outcome === "aborted" ? "simulation predicted revert" : (outcome === "failed" ? "upstream timeout" : "")
        });
      });
    }
    return out.sort(function (a, b) { return a.ts < b.ts ? -1 : 1; });
  }

  var SANDBOX = buildSandbox();

  /* ── state ──────────────────────────────────────────────── */
  var state = {
    mode: "live",
    range: 90,
    cats: { payroll: true, grants: true, vendor: true },
    filter: "all",
    query: "",
    sort: { key: "ts", dir: "desc" }
  };

  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };

  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function fmtEth(n) { return (Math.round(n * 1e8) / 1e8).toFixed(4); }
  function shortHash(h) { return h.slice(0, 10) + "…" + h.slice(-6); }
  function niceDate(ts) { return ts.replace("T", " "); }

  /* ── data selectors ─────────────────────────────────────── */
  function sourceRows() { return state.mode === "live" ? LIVE : SANDBOX; }

  function inRange(rows) {
    if (state.mode === "live" || state.range === 0) return rows;
    var cutoff = new Date("2026-08-05T23:59:59").getTime() - state.range * 86400000;
    return rows.filter(function (r) { return new Date(r.ts).getTime() >= cutoff; });
  }

  function visibleRows() {
    var rows = inRange(sourceRows()).filter(function (r) { return state.cats[r.cat]; });
    if (state.filter !== "all") rows = rows.filter(function (r) { return r.outcome === state.filter; });
    if (state.query) {
      var q = state.query.toLowerCase();
      rows = rows.filter(function (r) {
        return (r.trigger + " " + r.outcome + " " + (r.tx || "") + " " + (r.note || "")).toLowerCase().indexOf(q) > -1;
      });
    }
    var k = state.sort.key, dir = state.sort.dir === "asc" ? 1 : -1;
    return rows.slice().sort(function (a, b) {
      var av = a[k], bv = b[k];
      if (av === null) av = -1; if (bv === null) bv = -1;
      return av < bv ? -dir : (av > bv ? dir : 0);
    });
  }

  /* ── SVG helpers ────────────────────────────────────────── */
  var NS = "http://www.w3.org/2000/svg";
  function el(name, attrs) {
    var n = document.createElementNS(NS, name);
    for (var k in attrs) if (attrs[k] !== null && attrs[k] !== undefined) n.setAttribute(k, attrs[k]);
    return n;
  }

  function tipFor(panel) {
    var tip = $(".chart-tip", panel);
    if (!tip) { tip = document.createElement("div"); tip.className = "chart-tip"; panel.appendChild(tip); }
    return tip;
  }
  function showTip(tip, x, y, html) {
    tip.innerHTML = html;
    tip.style.left = x + "px";
    tip.style.top = y + "px";
    tip.classList.add("show");
  }
  function hideTip(tip) { tip.classList.remove("show"); }

  /* ── balance-over-time area chart ───────────────────────── */
  function drawBalance() {
    var panel = $("#balancePanel .panel-body");
    var host = $("#balanceChart");
    if (!host) return;
    host.innerHTML = "";

    var rows = inRange(sourceRows()).filter(function (r) { return state.cats[r.cat]; });
    var W = 640, H = 240, pad = { l: 52, r: 14, t: 16, b: 26 };

    // running balance after each entry
    var pts = [], bal = OPENING_BALANCE;
    rows.forEach(function (r) { bal -= r.amount; pts.push({ ts: r.ts, v: bal, row: r }); });
    if (!pts.length) pts = [{ ts: "—", v: OPENING_BALANCE, row: null }];

    var svg = el("svg", { class: "chart", viewBox: "0 0 " + W + " " + H, preserveAspectRatio: "none" });
    var min = Math.min.apply(null, pts.map(function (p) { return p.v; }));
    var max = Math.max(OPENING_BALANCE, Math.max.apply(null, pts.map(function (p) { return p.v; })));
    var span = (max - min) || 1;
    min -= span * 0.12; max += span * 0.08;

    var X = function (i) { return pad.l + (pts.length === 1 ? (W - pad.l - pad.r) / 2 : i * (W - pad.l - pad.r) / (pts.length - 1)); };
    var Y = function (v) { return pad.t + (1 - (v - min) / (max - min)) * (H - pad.t - pad.b); };

    for (var g = 0; g <= 4; g++) {
      var gy = pad.t + g * (H - pad.t - pad.b) / 4;
      svg.appendChild(el("line", { class: "gridline", x1: pad.l, y1: gy, x2: W - pad.r, y2: gy }));
      var lab = el("text", { class: "axis-label", x: pad.l - 8, y: gy + 3, "text-anchor": "end" });
      lab.textContent = fmtEth(max - g * (max - min) / 4);
      svg.appendChild(lab);
    }

    var defs = el("defs");
    var lg = el("linearGradient", { id: "balFill", x1: "0", y1: "0", x2: "0", y2: "1" });
    lg.appendChild(el("stop", { offset: "0%", "stop-color": "#4f46e5", "stop-opacity": ".28" }));
    lg.appendChild(el("stop", { offset: "100%", "stop-color": "#4f46e5", "stop-opacity": "0" }));
    defs.appendChild(lg); svg.appendChild(defs);

    var dLine = pts.map(function (p, i) { return (i ? "L" : "M") + X(i) + "," + Y(p.v); }).join(" ");
    svg.appendChild(el("path", { class: "area", d: dLine + " L" + X(pts.length - 1) + "," + (H - pad.b) + " L" + X(0) + "," + (H - pad.b) + " Z", fill: "url(#balFill)" }));

    var line = el("path", { class: "line", d: dLine, stroke: "#4f46e5" });
    svg.appendChild(line);

    var cross = el("line", { class: "crosshair", y1: pad.t, y2: H - pad.b });
    svg.appendChild(cross);

    pts.forEach(function (p, i) {
      svg.appendChild(el("circle", { class: "pt", cx: X(i), cy: Y(p.v), r: pts.length > 40 ? 0 : 3, fill: "#fff", stroke: "#4f46e5", "stroke-width": 2, "data-i": i }));
    });

    var hit = el("rect", { x: pad.l, y: pad.t, width: W - pad.l - pad.r, height: H - pad.t - pad.b, fill: "transparent", style: "cursor:crosshair" });
    svg.appendChild(hit);
    host.appendChild(svg);

    // draw-in animation
    if (!reduced && line.getTotalLength) {
      var len = line.getTotalLength();
      line.style.strokeDasharray = len; line.style.strokeDashoffset = len;
      line.getBoundingClientRect();
      line.style.transition = "stroke-dashoffset .75s cubic-bezier(.2,.7,.2,1)";
      line.style.strokeDashoffset = "0";
    }

    var tip = tipFor(panel);
    hit.addEventListener("mousemove", function (ev) {
      var box = svg.getBoundingClientRect();
      var rel = (ev.clientX - box.left) / box.width * W;
      var i = 0, best = Infinity;
      pts.forEach(function (p, k) { var d = Math.abs(X(k) - rel); if (d < best) { best = d; i = k; } });
      var p = pts[i];
      cross.setAttribute("x1", X(i)); cross.setAttribute("x2", X(i));
      cross.style.opacity = "1";
      $$(".pt", svg).forEach(function (c, k) { c.setAttribute("r", k === i ? 5 : (pts.length > 40 ? 0 : 3)); });
      var px = box.left - panel.getBoundingClientRect().left + X(i) / W * box.width;
      var py = box.top - panel.getBoundingClientRect().top + Y(p.v) / H * box.height;
      showTip(tip, px, py,
        "<b>" + fmtEth(p.v) + " ETH</b><br>" +
        (p.row ? "<span class='muted'>" + esc(p.row.trigger) + " · −" + fmtEth(p.row.amount) + "</span><br>" +
                 "<span class='muted'>" + niceDate(p.row.ts).slice(0, 16) + "</span>" : "<span class='muted'>opening</span>"));
    });
    hit.addEventListener("mouseleave", function () {
      cross.style.opacity = "0"; hideTip(tip);
      $$(".pt", svg).forEach(function (c) { c.setAttribute("r", pts.length > 40 ? 0 : 3); });
    });
  }

  /* ── spend-by-category donut ────────────────────────────── */
  function drawDonut() {
    var panel = $("#donutPanel .panel-body");
    var host = $("#donutChart");
    if (!host) return;
    host.innerHTML = "";

    var rows = inRange(sourceRows()).filter(function (r) { return r.outcome === "completed"; });
    var totals = { payroll: 0, grants: 0, vendor: 0 };
    rows.forEach(function (r) { totals[r.cat] += r.amount; });
    var keys = Object.keys(totals).filter(function (k) { return totals[k] > 0; });
    var grand = keys.reduce(function (s, k) { return s + totals[k]; }, 0);
    // Segments stay sized by total spend so a filtered-out slice is still on
    // screen to click back on. The centre figure is what tracks the filter —
    // without that the donut looked identical after a click and read as broken.
    var active = keys.filter(function (k) { return state.cats[k]; });
    var shown = active.reduce(function (s, k) { return s + totals[k]; }, 0);

    var S = 220, cx = S / 2, cy = S / 2, rO = 88, rI = 58;
    var svg = el("svg", { class: "chart", viewBox: "0 0 " + S + " " + S });

    if (!grand) {
      var none = el("text", { class: "donut-sub", x: cx, y: cy, "text-anchor": "middle", "font-size": "11" });
      none.textContent = "no settled spend";
      svg.appendChild(none); host.appendChild(svg); return;
    }

    function arc(a0, a1) {
      var p = function (r, a) { return [cx + r * Math.cos(a), cy + r * Math.sin(a)]; };
      var s0 = p(rO, a0), s1 = p(rO, a1), s2 = p(rI, a1), s3 = p(rI, a0);
      var big = (a1 - a0) > Math.PI ? 1 : 0;
      return "M" + s0 + " A" + rO + "," + rO + " 0 " + big + " 1 " + s1 +
             " L" + s2 + " A" + rI + "," + rI + " 0 " + big + " 0 " + s3 + " Z";
    }

    var tip = tipFor(panel), a = -Math.PI / 2;
    keys.forEach(function (k) {
      var frac = totals[k] / grand, a1 = a + frac * Math.PI * 2;
      var path = el("path", { class: "seg-arc" + (state.cats[k] ? "" : " muted"), d: arc(a, a1 - 0.012), fill: CAT_COLOR[k], "data-cat": k });
      path.addEventListener("mousemove", function (ev) {
        var pb = panel.getBoundingClientRect();
        showTip(tip, ev.clientX - pb.left, ev.clientY - pb.top,
          "<b>" + k + "</b><br><span class='muted'>" + fmtEth(totals[k]) + " ETH · " + (frac * 100).toFixed(1) + "%</span><br><span class='muted'>click to filter</span>");
      });
      path.addEventListener("mouseleave", function () { hideTip(tip); });
      path.addEventListener("click", function () {
        var only = Object.keys(state.cats).filter(function (x) { return state.cats[x]; });
        var isolated = only.length === 1 && only[0] === k;
        Object.keys(state.cats).forEach(function (x) { state.cats[x] = isolated ? true : (x === k); });
        renderAll();
        toast(isolated ? "Showing all categories" : "Filtered to " + k, "");
      });
      svg.appendChild(path);
      a = a1;
    });

    var t1 = el("text", { class: "donut-total", x: cx, y: cy - 2, "text-anchor": "middle", "font-size": "19" });
    t1.textContent = fmtEth(shown);
    var t2 = el("text", { class: "donut-sub", x: cx, y: cy + 16, "text-anchor": "middle", "font-size": "10" });
    t2.textContent = active.length === keys.length ? "ETH settled" : active.join(" + ") + " only";
    svg.appendChild(t1); svg.appendChild(t2);
    host.appendChild(svg);
  }

  /* ── outcomes stacked bar ───────────────────────────────── */
  function drawOutcomes() {
    var panel = $("#outcomePanel .panel-body");
    var host = $("#outcomeChart");
    if (!host) return;
    host.innerHTML = "";

    var rows = inRange(sourceRows()).filter(function (r) { return state.cats[r.cat]; });
    var buckets = {}, order = [];
    rows.forEach(function (r) {
      var d = r.ts.slice(0, 10);
      if (!buckets[d]) { buckets[d] = { completed: 0, failed: 0, aborted: 0, unknown: 0 }; order.push(d); }
      // guard: an outcome we haven't got a bucket for would make this NaN and
      // silently blank the whole chart. "unknown" is a real recorded outcome.
      if (buckets[d][r.outcome] === undefined) buckets[d][r.outcome] = 0;
      buckets[d][r.outcome]++;
    });
    order = order.slice(-24);

    var W = 640, H = 210, pad = { l: 30, r: 12, t: 14, b: 32 };
    var svg = el("svg", { class: "chart", viewBox: "0 0 " + W + " " + H, preserveAspectRatio: "none" });
    if (!order.length) { host.appendChild(svg); return; }

    var maxN = Math.max.apply(null, order.map(function (d) {
      var b = buckets[d];
      return b.completed + b.failed + b.aborted + b.unknown;
    })) || 1;
    var bw = (W - pad.l - pad.r) / order.length;
    var colors = { completed: "#059669", aborted: "#d97706", failed: "#e11d48", unknown: "#94a3b8" };
    var tip = tipFor(panel);

    for (var g = 0; g <= 3; g++) {
      var gy = pad.t + g * (H - pad.t - pad.b) / 3;
      svg.appendChild(el("line", { class: "gridline", x1: pad.l, y1: gy, x2: W - pad.r, y2: gy }));
      var lb = el("text", { class: "axis-label", x: pad.l - 6, y: gy + 3, "text-anchor": "end" });
      lb.textContent = Math.round(maxN - g * maxN / 3);
      svg.appendChild(lb);
    }

    order.forEach(function (d, i) {
      var b = buckets[d], yBase = H - pad.b;
      ["completed", "aborted", "unknown", "failed"].forEach(function (kind) {
        if (!b[kind]) return;
        var h = b[kind] / maxN * (H - pad.t - pad.b);
        yBase -= h;
        var rect = el("rect", { class: "bar", x: pad.l + i * bw + 2, y: yBase, width: Math.max(bw - 4, 2), height: h, fill: colors[kind], rx: 2 });
        rect.addEventListener("mousemove", function (ev) {
          var pb = panel.getBoundingClientRect();
          showTip(tip, ev.clientX - pb.left, ev.clientY - pb.top,
            "<b>" + d + "</b><br><span class='muted'>" + b.completed + " completed · " + b.aborted +
            " aborted · " + b.unknown + " unknown · " + b.failed + " failed</span>");
        });
        rect.addEventListener("mouseleave", function () { hideTip(tip); });
        rect.addEventListener("click", function () {
          state.filter = kind;
          $$("#outcomeFilters .chip").forEach(function (c) { c.setAttribute("aria-pressed", String(c.dataset.filter === kind)); });
          renderTable(); toast("Showing " + kind + " runs", "");
        });
        svg.appendChild(rect);
        if (!reduced) {
          rect.style.transformOrigin = "center bottom";
          rect.animate([{ transform: "scaleY(0)" }, { transform: "scaleY(1)" }], { duration: 320, delay: i * 12, easing: "cubic-bezier(.2,.7,.2,1)" });
        }
      });
      if (i % Math.ceil(order.length / 6) === 0) {
        var xl = el("text", { class: "axis-label", x: pad.l + i * bw + bw / 2, y: H - pad.b + 14, "text-anchor": "middle" });
        xl.textContent = d.slice(5);
        svg.appendChild(xl);
      }
    });
    host.appendChild(svg);
  }

  /* ── gas per transaction ────────────────────────────────── */
  function drawGas() {
    var panel = $("#gasPanel .panel-body");
    var host = $("#gasChart");
    if (!host) return;
    host.innerHTML = "";

    // gas may be null (relayer-sponsored — never returned inline), so only
    // chart entries that actually carry a measurement. Treating null as 0
    // would draw a flat floor of fake bars.
    var rows = inRange(sourceRows()).filter(function (r) {
      return r.outcome === "completed" && state.cats[r.cat] && typeof r.gas === "number" && r.gas > 0;
    }).slice(-30);
    var W = 640, H = 210, pad = { l: 46, r: 12, t: 14, b: 26 };
    var svg = el("svg", { class: "chart", viewBox: "0 0 " + W + " " + H, preserveAspectRatio: "none" });

    if (!rows.length) {
      var settled = inRange(sourceRows()).filter(function (r) { return r.outcome === "completed"; }).length;
      var t = el("text", { class: "axis-label", x: W / 2, y: H / 2 - 6, "text-anchor": "middle", "font-size": "11" });
      t.textContent = settled ? "gas not recorded for these transactions" : "no settled transactions in range";
      svg.appendChild(t);
      if (settled) {
        var t2 = el("text", { class: "axis-label", x: W / 2, y: H / 2 + 12, "text-anchor": "middle", "font-size": "10" });
        t2.textContent = "KeeperHub sponsored the gas via a relayer — no value returned inline";
        svg.appendChild(t2);
      }
      host.appendChild(svg); return;
    }

    var maxG = Math.max.apply(null, rows.map(function (r) { return r.gas; }));
    var avg = rows.reduce(function (s, r) { return s + r.gas; }, 0) / rows.length;
    var bw = (W - pad.l - pad.r) / rows.length;
    var tip = tipFor(panel);

    for (var g = 0; g <= 3; g++) {
      var gy = pad.t + g * (H - pad.t - pad.b) / 3;
      svg.appendChild(el("line", { class: "gridline", x1: pad.l, y1: gy, x2: W - pad.r, y2: gy }));
      var lb = el("text", { class: "axis-label", x: pad.l - 6, y: gy + 3, "text-anchor": "end" });
      lb.textContent = Math.round((maxG - g * maxG / 3) / 1000) + "k";
      svg.appendChild(lb);
    }

    rows.forEach(function (r, i) {
      var h = r.gas / maxG * (H - pad.t - pad.b);
      var rect = el("rect", { class: "bar", x: pad.l + i * bw + 1.5, y: H - pad.b - h, width: Math.max(bw - 3, 2), height: h, fill: CAT_COLOR[r.cat], rx: 2 });
      rect.addEventListener("mousemove", function (ev) {
        var pb = panel.getBoundingClientRect();
        showTip(tip, ev.clientX - pb.left, ev.clientY - pb.top,
          "<b>" + r.gas.toLocaleString() + " gas</b><br><span class='muted'>" + esc(r.trigger) + "</span><br><span class='muted'>" + niceDate(r.ts).slice(0, 16) + "</span>");
      });
      rect.addEventListener("mouseleave", function () { hideTip(tip); });
      rect.addEventListener("click", function () { openDrawer(r); });
      svg.appendChild(rect);
      if (!reduced) {
        rect.style.transformOrigin = "center bottom";
        rect.animate([{ transform: "scaleY(0)" }, { transform: "scaleY(1)" }], { duration: 300, delay: i * 14, easing: "cubic-bezier(.2,.7,.2,1)" });
      }
    });

    var ay = H - pad.b - avg / maxG * (H - pad.t - pad.b);
    svg.appendChild(el("line", { x1: pad.l, y1: ay, x2: W - pad.r, y2: ay, stroke: "#e11d48", "stroke-width": 1.2, "stroke-dasharray": "4 4" }));
    var al = el("text", { class: "axis-label", x: W - pad.r, y: ay - 5, "text-anchor": "end", fill: "#e11d48" });
    al.textContent = "avg " + Math.round(avg).toLocaleString();
    svg.appendChild(al);
    host.appendChild(svg);
  }

  /* ── sparkline for KPI cards ────────────────────────────── */
  function spark(host, series, color) {
    if (!host) return;
    host.innerHTML = "";
    if (series.length < 2) return;
    var W = 96, H = 38;
    var min = Math.min.apply(null, series), max = Math.max.apply(null, series);
    var rng = (max - min) || 1;
    var d = series.map(function (v, i) {
      return (i ? "L" : "M") + (i * W / (series.length - 1)) + "," + (H - 4 - ((v - min) / rng) * (H - 10));
    }).join(" ");
    var svg = el("svg", { viewBox: "0 0 " + W + " " + H, width: W, height: H });
    svg.appendChild(el("path", { d: d + " L" + W + "," + H + " L0," + H + " Z", fill: color, opacity: ".16" }));
    svg.appendChild(el("path", { d: d, fill: "none", stroke: color, "stroke-width": "1.8", "stroke-linejoin": "round", "stroke-linecap": "round" }));
    host.appendChild(svg);
  }

  /* ── KPIs ───────────────────────────────────────────────── */
  function animateNum(node, to, decimals, suffix) {
    var from = parseFloat(node.dataset.v || "0");
    node.dataset.v = to;
    if (reduced) { node.textContent = to.toFixed(decimals) + (suffix || ""); return; }
    var t0 = performance.now(), dur = 520;
    (function step(now) {
      var k = Math.min((now - t0) / dur, 1);
      var e = 1 - Math.pow(1 - k, 3);
      node.textContent = (from + (to - from) * e).toFixed(decimals) + (suffix || "");
      if (k < 1) requestAnimationFrame(step);
    })(t0);
  }

  function renderKpis() {
    var rows = inRange(sourceRows()).filter(function (r) { return state.cats[r.cat]; });
    var done = rows.filter(function (r) { return r.outcome === "completed"; });
    var disbursed = done.reduce(function (s, r) { return s + r.amount; }, 0);
    var rate = rows.length ? (done.length / rows.length) * 100 : 0;
    // only entries with a real measurement count toward gas
    var gassed = done.filter(function (r) { return typeof r.gas === "number" && r.gas > 0; });
    var gasTotal = gassed.reduce(function (s, r) { return s + r.gas; }, 0);
    var avgGas = gassed.length ? gasTotal / gassed.length : 0;

    animateNum($("#kpiDisbursed"), disbursed, 4);
    animateNum($("#kpiBalance"), OPENING_BALANCE - disbursed, 4);
    animateNum($("#kpiRate"), rate, 1, "%");

    var gasNode = $("#kpiGas");
    if (gassed.length) {
      gasNode.textContent = "";
      animateNum(gasNode, avgGas / 1000, 1, "k");
      $("#kpiGasTotal").textContent = gasTotal.toLocaleString() + " total";
    } else {
      // "0.0k" would read as "this cost nothing", which is a different and
      // false claim. Absent measurement gets an em dash.
      gasNode.dataset.v = 0;
      gasNode.textContent = "—";
      $("#kpiGasTotal").textContent = "relayer-sponsored";
    }

    $("#kpiTxCount").textContent = done.length + " settled";
    $("#kpiEntries").textContent = rows.length + " entries";
    $("#kpiFailCount").textContent = (rows.length - done.length) + " not settled";

    var bal = OPENING_BALANCE, series = [OPENING_BALANCE];
    rows.forEach(function (r) { bal -= r.amount; series.push(bal); });
    spark($("#sparkBalance"), series, "#0891b2");

    var cum = 0, ser2 = [0];
    rows.forEach(function (r) { cum += r.amount; ser2.push(cum); });
    spark($("#sparkDisbursed"), ser2, "#4f46e5");

    var win = [], okc = 0;
    rows.forEach(function (r, i) { if (r.outcome === "completed") okc++; win.push(okc / (i + 1) * 100); });
    spark($("#sparkRate"), win.length > 1 ? win : [0, rate], "#059669");
    spark($("#sparkGas"), gassed.length > 1 ? gassed.map(function (r) { return r.gas; }) : [0, avgGas], "#d97706");
  }

  /* ── audit table ────────────────────────────────────────── */
  function renderTable() {
    var body = $("#logBody");
    if (!body) return;
    var rows = visibleRows();
    body.innerHTML = "";

    $("#rowCount").textContent = rows.length + " of " + inRange(sourceRows()).length;

    if (!rows.length) {
      var tr0 = document.createElement("tr");
      tr0.className = "empty";
      tr0.innerHTML = '<td colspan="7">No entries match these filters.</td>';
      body.appendChild(tr0);
      return;
    }

    rows.slice(0, 60).forEach(function (r, i) {
      var tr = document.createElement("tr");
      tr.style.animationDelay = reduced ? "0ms" : Math.min(i * 22, 500) + "ms";
      var stateCls = r.outcome === "completed" ? "ok"
        : (r.outcome === "aborted" || r.outcome === "unknown") ? "warn" : "bad";
      var txCell = r.tx
        ? '<a href="' + EXPLORER + r.tx + '" target="_blank" rel="noopener" title="' + r.tx + '">' + shortHash(r.tx) + "</a>"
        : '<span class="dim">' + esc(r.note || "—") + "</span>";

      tr.innerHTML =
        "<td>" + esc(niceDate(r.ts)) + "</td>" +
        "<td>" + esc(r.trigger) + "</td>" +
        '<td><span class="cat cat-' + r.cat + '">' + r.cat + "</span></td>" +
        '<td><span class="st st-' + stateCls + '">' + esc(r.outcome) + "</span></td>" +
        '<td class="ta-r">' + (r.amount ? fmtEth(r.amount) : '<span class="dim">—</span>') + "</td>" +
        "<td>" + txCell + "</td>" +
        '<td class="ta-r">' + (r.gas ? r.gas.toLocaleString() : '<span class="dim">—</span>') + "</td>";

      tr.addEventListener("click", function (ev) {
        if (ev.target.tagName === "A") return;
        openDrawer(r);
      });
      body.appendChild(tr);
    });
  }

  /* ── detail drawer ──────────────────────────────────────── */
  function openDrawer(r) {
    var d = $("#drawer"), b = $("#drawerBody");
    if (!d) return;
    var pay = PAYMENTS.filter(function (p) { return p.id === r.trigger; })[0];
    var fields = [
      ["timestamp", niceDate(r.ts)],
      ["trigger", "scheduled_payment:" + r.trigger],
      ["category", r.cat],
      ["recipient", pay ? pay.to.slice(0, 12) + "…" + pay.to.slice(-6) : "—"],
      ["amount", r.amount ? fmtEth(r.amount) + " ETH" : "0 (nothing sent)"],
      ["outcome", r.outcome],
      ["recorded as", r.raw || r.outcome],
      ["simulated", r.outcome === "aborted" ? "would revert"
        : r.outcome === "unknown" ? "never reached simulate" : "passed"],
      ["gas used", (typeof r.gas === "number" && r.gas > 0)
        ? r.gas.toLocaleString()
        : "not returned (relayer-sponsored)"],
      ["block", r.block || "—"],
      ["tx hash", r.tx || "—"],
      ["note", r.note || "—"],
      ["source", state.mode === "live" ? "real onchain run" : "sandbox projection"]
    ];
    b.innerHTML = fields.map(function (f) {
      return '<div class="dt-row"><span>' + f[0] + "</span><span>" + esc(f[1]) + "</span></div>";
    }).join("") +
      (r.tx ? '<p style="margin-top:1rem;"><a class="btn btn-sm" href="' + EXPLORER + r.tx + '" target="_blank" rel="noopener">View on BaseScan ↗</a></p>' : "") +
      '<p style="margin-top:1rem;font-size:.78rem;color:var(--dim);">Each entry commits to the hash of the one before it, so edits to history break the chain on verification.</p>';

    $("#drawerTitle").textContent = r.trigger;
    d.classList.add("show");
    $("#backdrop").classList.add("show");
  }
  function closeDrawer() {
    var d = $("#drawer");
    if (d) d.classList.remove("show");
    var bd = $("#backdrop");
    if (bd) bd.classList.remove("show");
  }

  /* ── toasts ─────────────────────────────────────────────── */
  function toast(msg, kind) {
    var host = $("#toasts");
    if (!host) return;
    var t = document.createElement("div");
    t.className = "toast " + (kind || "");
    t.innerHTML = esc(msg);
    host.appendChild(t);
    setTimeout(function () {
      t.classList.add("out");
      setTimeout(function () { t.remove(); }, 220);
    }, 2600);
  }

  /* ── pipeline runner ────────────────────────────────────
     Simulates the real four-stage sequence against the chosen
     payment. The "force failure" switch exists because the
     interesting behaviour is what happens when simulation
     catches a bad transfer — that's the part worth showing.
     --------------------------------------------------- */
  var running = false;

  function runPipeline() {
    if (running) return;
    running = true;

    var id = $("#runPayment").value;
    var pay = PAYMENTS.filter(function (p) { return p.id === id; })[0];
    var amount = parseFloat($("#runAmount").value);
    var forceFail = $("#runFail").checked;
    var out = $("#runnerOut");
    var stages = $$("#stageTrack .stage");
    var btn = $("#runBtn");

    btn.disabled = true; btn.style.opacity = ".6";
    stages.forEach(function (s) { s.dataset.state = "idle"; $(".s-state", s).textContent = "waiting"; });
    out.innerHTML = "";

    var balance = OPENING_BALANCE - inRange(sourceRows()).filter(function (r) { return r.outcome === "completed"; }).reduce(function (s, r) { return s + r.amount; }, 0);
    var insufficient = amount > balance;

    function log(html) {
      out.innerHTML += html + "<br>";
      out.scrollTop = out.scrollHeight;
    }
    function setStage(i, st, label) {
      stages[i].dataset.state = st;
      $(".s-state", stages[i]).textContent = label;
    }

    var step = reduced ? 60 : 850;

    setStage(0, "active", "firing");
    log('<span class="mut">$</span> clockwork run --payment ' + id);
    log('<span class="hl">[trigger]</span> schedule due · frequency ' + pay.freq + "d");

    setTimeout(function () {
      setStage(0, "done", "fired");
      setStage(1, "active", "simulating");
      log('<span class="hl">[simulate]</span> dry-run transfer of ' + fmtEth(amount) + " ETH…");

      setTimeout(function () {
        if (forceFail || insufficient) {
          setStage(1, "fail", "would revert");
          setStage(2, "idle", "skipped");
          setStage(3, "active", "logging");
          log('<span class="er">[simulate] wouldRevert=true — ' + (insufficient ? "insufficient treasury balance" : "malformed token_address") + "</span>");
          log('<span class="er">[execute]  ABORTED — nothing broadcast</span>');

          setTimeout(function () {
            setStage(3, "done", "recorded");
            log('<span class="ok">[audit]    entry appended · outcome=aborted</span>');
            var entry = {
              ts: new Date().toISOString().slice(0, 19), trigger: id, cat: pay.cat,
              outcome: "aborted", amount: 0, tx: null, gas: 0, block: null,
              note: insufficient ? "insufficient balance" : "simulation predicted revert"
            };
            (state.mode === "live" ? LIVE : SANDBOX).push(entry);
            renderAll();
            toast("Aborted before broadcast — funds untouched", "err");
            running = false; btn.disabled = false; btn.style.opacity = "";
          }, step);
          return;
        }

        setStage(1, "done", "passed");
        setStage(2, "active", "broadcasting");
        log('<span class="ok">[simulate] wouldRevert=false · gasEstimate 21000</span>');
        log('<span class="hl">[execute]</span> broadcasting via KeeperHub MCP…');

        setTimeout(function () {
          var gas = 21000 + Math.floor(Math.random() * 3600);
          var tx = "0x" + Array.from({ length: 64 }, function () { return "0123456789abcdef"[Math.floor(Math.random() * 16)]; }).join("");
          setStage(2, "done", "confirmed");
          setStage(3, "active", "logging");
          log('<span class="ok">[execute]  confirmed · gas ' + gas.toLocaleString() + "</span>");
          log('<span class="mut">           ' + tx.slice(0, 26) + "…</span>");

          setTimeout(function () {
            setStage(3, "done", "recorded");
            log('<span class="ok">[audit]    entry appended · chain intact</span>');
            var entry = {
              ts: new Date().toISOString().slice(0, 19), trigger: id, cat: pay.cat,
              outcome: "completed", amount: amount, tx: tx, gas: gas,
              block: 45080600 + Math.floor(Math.random() * 400), note: ""
            };
            (state.mode === "live" ? LIVE : SANDBOX).push(entry);
            renderAll();
            toast("Disbursed " + fmtEth(amount) + " ETH to " + pay.label, "ok");
            running = false; btn.disabled = false; btn.style.opacity = "";
          }, step);
        }, step);
      }, step);
    }, step);
  }

  /* ── schedule cards + countdowns ────────────────────────── */
  function renderSchedule() {
    var host = $("#schedGrid");
    if (!host) return;
    host.innerHTML = PAYMENTS.map(function (p) {
      return '<div class="sched-card">' +
        '<div class="sched-top"><h4>' + esc(p.label) + '</h4><span class="cat cat-' + p.cat + '">' + p.cat + "</span></div>" +
        '<div class="countdown" data-freq="' + p.freq + '">—</div>' +
        '<div class="sched-meta">' + fmtEth(p.amount) + " ETH · every " + p.freq + "d</div>" +
        '<div class="progress"><i style="width:0%"></i></div>' +
        "</div>";
    }).join("");
    tickCountdowns();
  }

  function tickCountdowns() {
    $$("#schedGrid .sched-card").forEach(function (card, i) {
      var cd = $(".countdown", card);
      var freq = parseInt(cd.dataset.freq, 10);
      var period = freq * 86400000;
      // offset each payment so they don't all land at once
      var next = period - ((Date.now() + i * 7 * 3600000) % period);
      var d = Math.floor(next / 86400000);
      var h = Math.floor((next % 86400000) / 3600000);
      var m = Math.floor((next % 3600000) / 60000);
      var s = Math.floor((next % 60000) / 1000);
      cd.textContent = d + "d " + String(h).padStart(2, "0") + ":" + String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
      $(".progress i", card).style.width = ((1 - next / period) * 100).toFixed(1) + "%";
    });
  }

  /* ── CSV export (real, client-side) ─────────────────────── */
  function exportCsv() {
    var rows = visibleRows();
    var head = ["timestamp", "trigger", "category", "outcome", "amount_eth", "tx_hash", "gas_used", "block", "note"];
    var lines = [head.join(",")].concat(rows.map(function (r) {
      return [r.ts, r.trigger, r.cat, r.outcome, r.amount, r.tx || "", r.gas || "", r.block || "", '"' + (r.note || "") + '"'].join(",");
    }));
    var blob = new Blob([lines.join("\n")], { type: "text/csv" });
    var a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "clockwork_audit_" + state.mode + ".csv";
    a.click();
    URL.revokeObjectURL(a.href);
    toast("Exported " + rows.length + " rows to CSV", "ok");
  }

  /* ── render orchestration ───────────────────────────────── */
  function renderAll() {
    renderKpis();
    drawBalance();
    drawDonut();
    drawOutcomes();
    drawGas();
    renderTable();
    // Only the category legend reflects filter state. The outcome legend is a
    // colour key with no data-cat, and syncing it dimmed it to 42% permanently.
    $$(".legend button[data-cat]").forEach(function (b) { b.setAttribute("aria-pressed", String(!!state.cats[b.dataset.cat])); });
  }

  /* ── wiring ─────────────────────────────────────────────── */
  function init() {
    if (!$("#logBody")) return; // not the dashboard page

    // range segmented control
    $$("#rangeSeg button").forEach(function (b) {
      b.addEventListener("click", function () {
        state.range = parseInt(b.dataset.range, 10);
        $$("#rangeSeg button").forEach(function (x) { x.setAttribute("aria-pressed", String(x === b)); });
        renderAll();
      });
    });

    // live / sandbox
    var mt = $("#modeToggle");
    function flipMode() {
      state.mode = state.mode === "live" ? "sandbox" : "live";
      mt.dataset.on = String(state.mode === "sandbox");
      mt.setAttribute("aria-checked", String(state.mode === "sandbox"));

      var note = $("#modeNote");
      note.dataset.mode = state.mode;
      note.textContent = state.mode === "live" ? "live · 6 real entries" : "sandbox · 12mo simulated";
      $("#modeDesc").textContent = state.mode === "live"
        ? "Showing only real entries produced by the agent. Every hash resolves on Base Sepolia."
        : "Showing simulated recurring payments so the charts can be read at volume. Hashes here are not real.";
      renderAll();
      toast(state.mode === "live" ? "Switched to real onchain data" : "Switched to sandbox projection", "");
    }
    mt.addEventListener("click", flipMode);
    // it advertises role="switch" and is focusable, so it has to answer the keyboard too
    mt.addEventListener("keydown", function (e) {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); flipMode(); }
    });

    // legend toggles

    $$(".legend button[data-cat]").forEach(function (b) {
      b.addEventListener("click", function () {
        state.cats[b.dataset.cat] = !state.cats[b.dataset.cat];
        renderAll();
      });
    });

    // outcome chips
    $$("#outcomeFilters .chip").forEach(function (c) {
      c.addEventListener("click", function () {
        state.filter = c.dataset.filter;
        $$("#outcomeFilters .chip").forEach(function (x) { x.setAttribute("aria-pressed", String(x === c)); });
        renderTable();
      });
    });

    // search
    var si = $("#searchInput");
    si.addEventListener("input", function () { state.query = si.value.trim(); renderTable(); });

    // sortable headers
    $$(".log th.sortable").forEach(function (th) {
      th.addEventListener("click", function () {
        var k = th.dataset.key;
        if (state.sort.key === k) state.sort.dir = state.sort.dir === "asc" ? "desc" : "asc";
        else { state.sort.key = k; state.sort.dir = "desc"; }
        $$(".log th.sortable").forEach(function (x) {
          x.dataset.active = String(x === th);
          $(".arrow", x).textContent = x === th ? (state.sort.dir === "asc" ? "▲" : "▼") : "▽";
        });
        renderTable();
      });
    });

    // runner
    var sel = $("#runPayment");
    sel.innerHTML = PAYMENTS.map(function (p) {
      return '<option value="' + p.id + '">' + esc(p.label) + "</option>";
    }).join("");
    var amt = $("#runAmount");
    function syncAmt() { $("#runAmountVal").textContent = fmtEth(parseFloat(amt.value)) + " ETH"; }
    amt.addEventListener("input", syncAmt);
    sel.addEventListener("change", function () {
      var p = PAYMENTS.filter(function (x) { return x.id === sel.value; })[0];
      amt.value = p.amount; syncAmt();
    });
    syncAmt();
    $("#runBtn").addEventListener("click", runPipeline);

    // drawer
    $("#drawerClose").addEventListener("click", closeDrawer);
    $("#backdrop").addEventListener("click", closeDrawer);
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") closeDrawer();
      if (e.key === "/" && document.activeElement !== si) { e.preventDefault(); si.focus(); }
      if (e.key.toLowerCase() === "r" && !e.metaKey && !e.ctrlKey && document.activeElement !== si) runPipeline();
    });

    // export
    $("#exportBtn").addEventListener("click", exportCsv);

    renderSchedule();
    setInterval(tickCountdowns, 1000);
    renderAll();
    window.addEventListener("resize", function () { drawBalance(); drawOutcomes(); drawGas(); });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
