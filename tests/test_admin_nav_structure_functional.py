"""Admin settings editor styling that only the stylesheet can show.

The navigation, the settings editor, the heading pager, handler wiring and acronym labels are run
against the real admin.js and settings_renderer.js in tests/frontend/admin_nav_structure.test.mjs.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETTINGS_CSS = ROOT / "frontend" / "css" / "settings_renderer.css"


def test_settings_sections_use_disclosure_triangles_and_a_fixed_save_bar():
    """Intentionally kept as text (W4-04): CSS rules have nothing to run."""
    css = SETTINGS_CSS.read_text(encoding="utf-8")
    assert '.cfg-section>summary::before{content:"▶"' in css
    assert '.cfg-section[open]>summary::before{content:"▼"' in css
    assert ".cfg-actions{position:fixed" in css
