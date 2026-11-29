from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
ADMIN_HTML = ROOT / "admin_app" / "frontend" / "index.html"
ADMIN_CSS = ROOT / "frontend" / "css" / "settings_renderer.css"
ADMIN_JS = ROOT / "admin_app" / "frontend" / "admin.js"


def test_admin_accordion_uses_disclosure_triangles_and_help_buttons():
    """Disclosure triangles (▶▼) for section collapse, help buttons with data attributes."""
    html = ADMIN_HTML.read_text(encoding="utf-8") + "\n" + ADMIN_CSS.read_text(encoding="utf-8") + "\n" + ADMIN_JS.read_text(encoding="utf-8") + "\n" + (ROOT / "frontend" / "js" / "settings_renderer.js").read_text(encoding="utf-8")
    assert '.cfg-section>summary::before{content:"▶"' in html
    assert '.cfg-section[open]>summary::before{content:"▼"' in html
    assert 'class="section-help-btn"' in html
    assert 'onclick="showSectionHelp(event,this)"' in html
    assert 'data-help-note' in html
    assert '<span class="hint">' not in html


def test_admin_left_nav_has_non_clickable_intuitive_groups():
    """Left navigation uses group labels (non-clickable headers) with semantic names."""
    html = ADMIN_HTML.read_text(encoding="utf-8") + "\n" + ADMIN_CSS.read_text(encoding="utf-8") + "\n" + ADMIN_JS.read_text(encoding="utf-8") + "\n" + (ROOT / "frontend" / "js" / "settings_renderer.js").read_text(encoding="utf-8")
    assert 'nav-group-label' in html
    for group in [
        'Users & access',
        'System',
        'Market data',
        'Governance',
    ]:
        assert group in html
    assert re.search(r'group: "System"', html)


def test_admin_click_handlers_still_have_backing_functions_after_refinement():
    """Every data-on-* call list names declared functions or allowed builtins."""
    html = ADMIN_HTML.read_text(encoding="utf-8") + "\n" + ADMIN_CSS.read_text(encoding="utf-8") + "\n" + ADMIN_JS.read_text(encoding="utf-8") + "\n" + (ROOT / "frontend" / "js" / "settings_renderer.js").read_text(encoding="utf-8")
    functions = set(re.findall(r"\b(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(", html))
    functions.update(re.findall(r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>", html))
    allowed = {"location", "document", "querySelectorAll", "forEach", "Math", "JSON", "encodeURIComponent", "esc"}
    missing = []
    for onclick in re.findall(r'data-on-[a-z]+="([^"]+)"', html):
        if onclick == "${it.action}":
            continue
        for name in re.findall(r"\b([A-Za-z_$][\w$]*)\s*\(", onclick):
            if name not in functions and name not in allowed:
                missing.append((onclick, name))
    assert not missing


def test_system_config_pages_split_into_left_nav_with_correct_labels():
    """System configuration is split into left nav pages, specific labels present."""
    html = ADMIN_HTML.read_text(encoding="utf-8") + "\n" + ADMIN_CSS.read_text(encoding="utf-8") + "\n" + ADMIN_JS.read_text(encoding="utf-8") + "\n" + (ROOT / "frontend" / "js" / "settings_renderer.js").read_text(encoding="utf-8")
    assert "SYSTEM_CONFIG_PAGES" in html
    for label in [
        "Runtime & files",
        "Dashboard & security",
        "Build timeout",
        "Refresh & drift",
    ]:
        assert label in html
    # Older labels removed in refactor
    pages_block = html.split("const SYSTEM_CONFIG_PAGES = [", 1)[1].split("];", 1)[0]
    assert "Pricing & market data" not in pages_block
    assert "All settings" not in pages_block


def test_collapsible_headings_closed_by_default_with_subsection_split():
    """Collapsible section headings grouped by subsection, closed by default, split to left nav."""
    html = ADMIN_HTML.read_text(encoding="utf-8") + "\n" + ADMIN_CSS.read_text(encoding="utf-8") + "\n" + ADMIN_JS.read_text(encoding="utf-8") + "\n" + (ROOT / "frontend" / "js" / "settings_renderer.js").read_text(encoding="utf-8")
    assert "collapseBySubsection" in html
    assert "headingIndex === 0" not in html  # not starting with first index open
    assert "single-section" in html
    assert "details.length <= 8" in html  # max details per page
    assert "editorHeadingNavPages" in html
    assert "Additional collapsible heading page in the left navigation" in html
    assert "showEditorHeadingPage" in html
    assert "applyEditorHeadingPage(Math.floor((idx + 1) / 8), false)" in html
    assert "headings split into" not in html


def test_save_bar_fixed_and_pricing_page_has_no_diagnostics_shortcut():
    """Save/cancel buttons fixed at bottom; pricing page excludes diagnostic links."""
    html = ADMIN_HTML.read_text(encoding="utf-8") + "\n" + ADMIN_CSS.read_text(encoding="utf-8") + "\n" + ADMIN_JS.read_text(encoding="utf-8") + "\n" + (ROOT / "frontend" / "js" / "settings_renderer.js").read_text(encoding="utf-8")
    assert ".cfg-actions{position:fixed" in html
    pricing_block = html.split("async function openPricingControls", 1)[1].split("function renderPricingSymbolTester", 1)[0]
    assert "showDiagnostics()" not in pricing_block
    assert "Pricing diagnostics" not in pricing_block
    assert "Back</button>" not in html


def test_admin_left_nav_matches_user_ui_step_model_without_top_level_groups():
    """Left nav uses step navigation model (adminSteps) matching main dashboard."""
    html = ADMIN_HTML.read_text(encoding="utf-8") + "\n" + ADMIN_JS.read_text(encoding="utf-8") + "\n" + (ROOT / "frontend" / "js" / "settings_renderer.js").read_text(encoding="utf-8")
    assert 'placeholder="Search navigation' in html and 'id="adminSteps"' in html
    assert '<div class="nav-section-title">' not in html
    assert 'function adminNavItems' in html
    assert 'renderAdminNav' in html


def test_focused_pages_use_left_step_navigation_not_nested_card_nav():
    """Page navigation uses left adminSteps list, not nested card/accordion nav."""
    html = ADMIN_HTML.read_text(encoding="utf-8") + "\n" + ADMIN_CSS.read_text(encoding="utf-8") + "\n" + ADMIN_JS.read_text(encoding="utf-8") + "\n" + (ROOT / "frontend" / "js" / "settings_renderer.js").read_text(encoding="utf-8")
    assert 'id="adminSteps"' in html
    assert "function adminNavItems" in html
    assert "openPricingControls" in html
    assert "openAreaFile" not in html and "openSecurityMaster" not in html  # WP9.4
    assert "Admin console" not in html


def test_admin_title_case_preserves_common_acronyms():
    """Field labels preserve uppercase for financial acronyms (LTCG, STCG, IRA, RMD, HSA, etc.)."""
    html = ADMIN_HTML.read_text(encoding="utf-8") + "\n" + ADMIN_JS.read_text(encoding="utf-8") + "\n" + (ROOT / "frontend" / "js" / "settings_renderer.js").read_text(encoding="utf-8")
    for acronym in ["LTCG", "STCG", "PDIA", "ETF", "NIIT", "IRA", "RMD", "HSA", "CMA"]:
        assert acronym in html
    for mixed in ["Ltcg", "Stcg", "Pdia", "Niit", "Etf", "Ira", "Rmd", "Hsa", "Cma"]:
        assert mixed not in html


def test_system_config_compact_editor_uses_syscfg_prefix():
    """System config fields use syscfg_ namespace/prefix."""
    html = ADMIN_HTML.read_text(encoding="utf-8") + "\n" + ADMIN_JS.read_text(encoding="utf-8") + "\n" + (ROOT / "frontend" / "js" / "settings_renderer.js").read_text(encoding="utf-8")
    assert "syscfg_" in html


def _nav_groups():
    """Evaluate adminNavItems() in node and return {group: [titles]} in nav order."""
    import json
    import shutil
    import subprocess

    node = shutil.which("node")
    assert node, "node is required"
    src = ADMIN_JS.read_text(encoding="utf-8") + "\n" + (ROOT / "frontend" / "js" / "settings_renderer.js").read_text(encoding="utf-8")
    users_start = src.index("const USER_PAGES = [")
    users_block = src[users_start:src.index("];", users_start) + 2]
    pages_start = src.index("const SYSTEM_CONFIG_PAGES = [")
    nav_end = src.index("function renderAdminNav()")
    code = users_block + chr(10) + src[pages_start:nav_end] + "\nconsole.log(JSON.stringify(adminNavItems().map(i=>[i.group,i.title,i.id])));"
    out = subprocess.run([node, "-e", code], capture_output=True, text=True, check=True).stdout
    groups = {}
    for g, t, _id in json.loads(out):
        groups.setdefault(g, []).append(t)
    return groups, [i for _, _, i in json.loads(out)]


def test_admin_nav_rationalized_groups_and_placement():
    groups, ids = _nav_groups()
    assert list(groups) == ["Users & access", "System", "Market data", "Governance"]
    assert len(ids) == len(set(ids)), "duplicate nav ids"
    titles = [t for ts in groups.values() for t in ts]
    assert len(titles) == len(set(titles)), f"duplicate nav titles: {titles}"
    assert groups["Users & access"] == ["Users", "Activity", "Admin audit"]
    for t in ("App settings", "Runtime & files", "Dashboard & security", "Build timeout"):
        assert t in groups["System"]
    for t in ("Pricing controls", "Refresh & drift"):
        assert t in groups["Market data"]
    assert groups["Governance"] == ["Tax-law update dashboard"]
    # engine settings are per plan now: none of them is an Admin page
    for t in ("Capital market assumptions", "Asset correlations", "Tax modeling", "Global rebalancing controls", "Annuity calibration"):
        assert not any(t in ts for ts in groups.values())
    assert not any("Plan Chat" in t for t in titles)
