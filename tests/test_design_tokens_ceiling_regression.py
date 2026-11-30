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
HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")
SMALL_TEXT = re.compile(r"font-size:\s*(?:[0-9]|10(?:\.\d+)?)px")

# Measured 2026-11-29 after the W2-04 replacement pass (before: planner CSS 635, planner JS 219,
# inline style= 116, other apps 217). 2026-11-30: planner JS 219 -> 216 (the deleted fieldGuidance branches
# carried three "#219"-style ticket references the pattern counted).
PLANNER_CSS_HEX_CEILING = 46
PLANNER_JS_HEX_CEILING = 216
PLANNER_JS_INLINE_STYLE_CEILING = 116
OTHER_APPS_HEX_CEILING = 99


def _hexes(paths) -> int:
    return sum(len([h for h in HEX.findall(p.read_text(encoding="utf-8")) if len(h) in (4, 5, 7, 9)]) for p in paths)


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
