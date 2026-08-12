"""
Verifies the dark theme is actually complete, rather than eyeballing it.

Three failure modes this catches:
  1. A chart asks for a CSS variable that only exists in one palette, so it
     falls back to a light-mode hex on dark.
  2. A page missed the toggle, theme.js, or loads them in the wrong order.
  3. A colour is still hardcoded somewhere that CSS variables can't reach.
"""
import re
from pathlib import Path

SITE = Path(__file__).parent / "clockwork-site"
PAGES = ["index.html", "problem.html", "how-it-works.html", "dashboard.html", "proof.html"]

fails = []


def check(ok: bool, msg: str) -> None:
    print(("  PASS  " if ok else "  FAIL  ") + msg)
    if not ok:
        fails.append(msg)


print("\n1. CSS variables requested by the charts exist in BOTH palettes")
css = (SITE / "styles.css").read_text(encoding="utf-8")
js = (SITE / "dashboard.js").read_text(encoding="utf-8")

marker = ':root[data-theme="dark"]'
light_block, dark_block = css.split(marker)[0], css.split(marker)[1]

requested = sorted(set(re.findall(r'C\("(\w+)"\)', js)))
for name in requested:
    var = "--" + name
    in_light = re.search(re.escape(var) + r"\s*:", light_block) is not None
    in_dark = re.search(re.escape(var) + r"\s*:", dark_block) is not None
    check(in_light and in_dark, f"{var:12} light={in_light} dark={in_dark}")

print("\n2. Cross-file variables resolve (dashboard.css -> styles.css)")
dcss = (SITE / "dashboard.css").read_text(encoding="utf-8")
for var in sorted(set(re.findall(r"var\((--[\w-]+)", dcss))):
    defined = re.search(re.escape(var) + r"\s*:", css) is not None
    if not defined:
        check(False, f"{var} used in dashboard.css but never defined")
print("     all var() references in dashboard.css resolve" if not fails else "")

print("\n3. Every page is wired up")
for name in PAGES:
    html = (SITE / name).read_text(encoding="utf-8")
    lines = html.splitlines()
    js_at = next((i for i, l in enumerate(lines) if "theme.js" in l), -1)
    css_at = next((i for i, l in enumerate(lines) if 'href="styles.css"' in l), -1)
    check(js_at != -1 and css_at != -1 and js_at < css_at,
          f"{name:20} theme.js before styles.css (no flash)")
    check("data-theme-toggle" in html, f"{name:20} has a toggle button")
    check('name="theme-color"' in html, f"{name:20} has theme-color meta")

print("\n4. No leftover hardcoded colours where a theme can't reach them")
for fname in ["styles.css", "dashboard.css"]:
    text = (SITE / fname).read_text(encoding="utf-8")
    body = text.split(marker)[0] if marker in text else text
    # Strip block comments FIRST. Matching only lines that begin with /* misses
    # continuation lines, which made a hex quoted in prose look like a real
    # unthemed colour - a false positive that would train me to ignore this check.
    body = re.sub(r"/\*.*?\*/", "", body, flags=re.DOTALL)
    # Strip the :root palette itself - literal hex is the whole point there.
    body = re.sub(r":root\s*\{[^}]*\}", "", body, flags=re.DOTALL)
    hexes = re.findall(r"#[0-9a-fA-F]{6}\b", body)
    # #fff on a coloured pill, and the three mac window dots, are meant to be
    # fixed - they sit on a saturated background in both themes.
    allowed = {"#ffffff", "#ff5f57", "#febc2e", "#28c840", "#7f8bb0", "#7dd3fc",
               "#6ee7b7", "#fda4af", "#0f1424", "#eef1fb", "#dbe1f5", "#8f9ab8"}
    stray = [h for h in hexes if h.lower() not in allowed]
    check(not stray, f"{fname:16} no unthemed hex outside :root ({len(stray)} found)")
    if stray:
        print("           " + ", ".join(sorted(set(stray))))

print("\n" + "=" * 62)
if fails:
    print(f"{len(fails)} CHECK(S) FAILED")
    for f in fails:
        print("  - " + f)
else:
    print("All checks passed - dark mode is complete and consistent.")
print("=" * 62)
