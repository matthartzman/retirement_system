"""One token file for four apps, and falling ceilings on colors written outside it (system review
2026-11-28, section 8.4; W2-04).

``frontend/shared/tokens.css`` holds every color (light and dark), the type scale, spacing and radius. The
Planner links it, and the Admin app, Financial Insights and the gateway each serve that one file. App
styles use its variables; hex color literals and inline ``style=`` attributes written elsewhere are
counted, and each count may only fall. When a change removes some, lower the ceiling to the new count in
the same change. The checks here are structural counts and served responses, not text pins.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOKENS = ROOT / "frontend" / "shared" / "tokens.css"
HEX = re.compile(r"(?<!&)#[0-9a-fA-F]{3,8}\b")  # not an HTML entity such as &#215;
# Comments are not colours: "#330"-style item numbers in JS comments matched the pattern and filled the count.
JS_COMMENTS = re.compile(r"/\*.*?\*/|(?<![:\w\"'`/\\])//[^\n]*", re.S)
SMALL_TEXT = re.compile(r"font-size:\s*(?:[0-9]|10(?:\.\d+)?)px")

# Measured 2026-11-29 after the W2-04 replacement pass (before: planner CSS 635, planner JS 219,
# inline style= 116, other apps 217). 2026-11-30: planner JS 219 -> 216 (the deleted fieldGuidance branches
# carried three "#219"-style ticket references the pattern counted).
# 2026-11-30 (Wave 5 item 15): planner JS 216 -> 8. The count now skips JS comments and HTML entities (208 were
# "#330"-style item numbers and "&#215;" entities), and the remaining stroke and banner colours became tokens; the
# 8 left are the colour-blind-safe chart palette in reports_ui.js. Inline style= 116 -> 102 (utility classes
# .field-row-inline, .empty-cell, .u-nowrap in dashboard.css, and colours .small already gives).
PLANNER_CSS_HEX_CEILING = 46
PLANNER_JS_HEX_CEILING = 8
PLANNER_JS_INLINE_STYLE_CEILING = 102
# 2026-12-15 (W3-02): Financial Insight greys #777/#888 became var(--muted): 95 -> 86.
OTHER_APPS_HEX_CEILING = 86


def _hexes(paths) -> int:
    def text(p):
        t = p.read_text(encoding="utf-8")
        return JS_COMMENTS.sub("", t) if p.suffix == ".js" else t
    return sum(len([h for h in HEX.findall(text(p)) if len(h) in (4, 5, 7, 9)]) for p in paths)


def _files(*folder_patterns):
    out = []
    for folder, pattern in folder_patterns:
        out += sorted((ROOT / folder).glob(pattern))
    return out


def counts() -> dict[str, int]:
    scripts = _files(("frontend/js", "*.js"))
    other = _files(("admin_app/frontend", "*.css"), ("src/gateway/pages", "*.css"),
                   ("financial_trends_reporter/frontend", "*.html"))
    return {
        "planner CSS hex literals": _hexes(_files(("frontend/css", "*.css"))),
        "planner JS hex literals": _hexes(scripts),
        "planner JS inline style= attributes": sum(p.read_text(encoding="utf-8").count("style=") for p in scripts),
        "other apps' hex literals": _hexes(other),
    }


def test_color_and_inline_style_counts_only_fall():
    ceilings = {"planner CSS hex literals": PLANNER_CSS_HEX_CEILING, "planner JS hex literals": PLANNER_JS_HEX_CEILING,
                "planner JS inline style= attributes": PLANNER_JS_INLINE_STYLE_CEILING,
                "other apps' hex literals": OTHER_APPS_HEX_CEILING}
    for name, n in counts().items():
        assert n <= ceilings[name], f"{n} {name} (ceiling {ceilings[name]}): use a token from frontend/shared/tokens.css"
        assert n == ceilings[name], f"{name} fell to {n}: lower its ceiling from {ceilings[name]}"


def test_no_text_smaller_than_eleven_pixels_in_any_app_stylesheet():
    sheets = _files(("frontend/css", "*.css"), ("admin_app/frontend", "*.css"), ("src/gateway/pages", "*.css"),
                    ("financial_trends_reporter/frontend", "index.*"))
    offenders = {p.name: len(SMALL_TEXT.findall(p.read_text(encoding="utf-8"))) for p in sheets}
    assert not {k: v for k, v in offenders.items() if v}, offenders


def test_both_themes_define_every_color():
    text = TOKENS.read_text(encoding="utf-8")
    light = text[text.index(":root {"):text.index("@media")]
    dark_media = text[text.index("@media"):text.index(':root[data-theme="dark"]')]
    dark = text[text.index(':root[data-theme="dark"]'):]

    def names(block: str) -> set[str]:
        return set(re.findall(r"--([\w-]+): #", block))

    assert names(light) and names(light) == names(dark) == names(dark_media)


def test_the_planner_serves_the_tokens_and_its_pages_load_them():
    from src.server import create_app

    client = create_app().test_client()
    assert client.get("/frontend/shared/tokens.css").status_code == 200
    for page in ("/frontend/index.html", "/frontend/plan_assumptions.html", "/frontend/concepts.html"):
        body = client.get(page).get_data(as_text=True)
        assert re.search(r'<link rel="stylesheet" href="shared/tokens\.css', body), page


def test_the_admin_app_and_gateway_serve_the_one_shared_file():
    from admin_app import main as admin_main
    from src.gateway import app as gateway_app

    assert admin_main.PAGES["/tokens.css"][0].resolve() == TOKENS.resolve()
    assert gateway_app.TOKENS_CSS.resolve() == TOKENS.resolve()
    assert gateway_app.STATIC["tokens.css"].startswith("text/css")


def test_token_muted_meets_aa_on_both_surfaces():
    t = TOKENS.read_text(encoding="utf-8")
    light = t[t.index(":root {"):t.index("@media")]
    dark = t[t.index("@media"):t.index(':root[data-theme="dark"]')]
    for block in (light, dark):
        get = lambda name: re.search(rf"--{name}:\s*(#[0-9a-fA-F]{{6}})", block).group(1)
        assert _contrast(get("muted"), get("surface")) >= 4.5
        assert _contrast(get("muted"), get("surface-2")) >= 4.5


def _contrast(fg: str, bg: str) -> float:
    def lum(h):
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    a, b = sorted((lum(fg), lum(bg)), reverse=True)
    return (a + 0.05) / (b + 0.05)
