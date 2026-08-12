/* ============================================================
   Theme: light (default) / dark.

   Loaded BEFORE the stylesheet, synchronously, so the correct
   theme is on <html> before first paint. Deferring this makes
   every navigation flash the wrong colours, which reads as a
   broken site.

   A separate file rather than an inline <script> on purpose:
   the site ships a strict CSP with script-src 'self', which
   blocks inline script. Inlining this would silently kill the
   theme in production while still working over file://.
   ============================================================ */
(function () {
  "use strict";

  var KEY = "clockwork-theme";
  var root = document.documentElement;

  function stored() {
    try {
      var v = localStorage.getItem(KEY);
      return v === "light" || v === "dark" ? v : null;
    } catch (e) {
      // Private mode / storage disabled. Not fatal - fall back to the OS.
      return null;
    }
  }

  function systemTheme() {
    return window.matchMedia &&
      window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }

  function apply(theme) {
    root.setAttribute("data-theme", theme);

    // Keep the browser UI (address bar, form controls) in step. Without
    // color-scheme, native scrollbars stay light on a dark page.
    root.style.colorScheme = theme;

    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", theme === "dark" ? "#0b0f1a" : "#f7f8fc");

    // The dashboard paints SVG with fill/stroke attributes, which CSS
    // variables can't reach once written. Anything that caches a colour
    // listens for this and repaints.
    try {
      window.dispatchEvent(new CustomEvent("themechange", { detail: { theme: theme } }));
    } catch (e) {
      // CustomEvent constructor missing (very old browsers): the theme is
      // still applied, charts just keep their previous colours until reload.
    }
  }

  // An explicit choice wins; otherwise follow the OS.
  apply(stored() || systemTheme());

  // Follow the OS live, but only while the user hasn't chosen for themselves -
  // overriding a deliberate click because the sun went down would be wrong.
  if (window.matchMedia) {
    var mq = window.matchMedia("(prefers-color-scheme: dark)");
    var onChange = function (e) {
      if (!stored()) apply(e.matches ? "dark" : "light");
    };
    if (mq.addEventListener) mq.addEventListener("change", onChange);
    else if (mq.addListener) mq.addListener(onChange);
  }

  function label(btn, theme) {
    var next = theme === "dark" ? "light" : "dark";
    btn.setAttribute("aria-label", "Switch to " + next + " mode");
    btn.setAttribute("title", "Switch to " + next + " mode");
    // aria-pressed describes "is dark on", so a screen reader announces
    // state rather than just "button".
    btn.setAttribute("aria-pressed", theme === "dark" ? "true" : "false");
  }

  function wire() {
    var btns = document.querySelectorAll("[data-theme-toggle]");
    if (!btns.length) return;

    btns.forEach(function (btn) {
      label(btn, root.getAttribute("data-theme"));

      btn.addEventListener("click", function () {
        var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
        apply(next);
        try {
          localStorage.setItem(KEY, next);
        } catch (e) {
          // Can't persist - the toggle still works for this page view.
        }
        btns.forEach(function (b) { label(b, next); });
      });
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", wire);
  } else {
    wire();
  }
})();
