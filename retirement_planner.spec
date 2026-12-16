# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for Retirement Plan System v11
# Build with:  pyinstaller retirement_planner.spec
# Output:      dist/retirement_planner/retirement_planner.exe  (onedir)
#
# The onedir layout is intentional: it avoids the slow extraction step of
# --onefile on every launch. Writable user data (input/, output/, local_state/)
# lives in a per-user workspace (%LOCALAPPDATA%\RetirementPlanner on Windows,
# see src/platform_runtime.py), NOT inside dist/, so rebuilds never delete it.

import sys
from PyInstaller.utils.hooks import collect_all, collect_submodules, collect_data_files, copy_metadata

# ---------------------------------------------------------------------------
# Collect everything from the complex third-party packages so their
# data files, hook-resolved binaries, and lazy imports are included.
# ---------------------------------------------------------------------------
datas_collected    = []
binaries_collected = []
hiddenimports_collected = []

# matplotlib, reportlab, PIL and cryptography were dropped (ARC-007 / WI-205):
# an import scan of src/, tools/, main.py and the sibling packages finds no
# import of any of them (see tests/test_frozen_build_spec_static.py).
for pkg in ("numpy", "scipy", "lxml", "openpyxl"):
    _d, _b, _h = collect_all(pkg)
    datas_collected    += _d
    binaries_collected += _b
    hiddenimports_collected += _h

# copy_metadata ensures importlib.metadata.version() works inside the frozen
# exe for packages that query their own version at startup.
for _meta_pkg in ("numpy", "scipy", "lxml", "openpyxl", "pywebview", "keyring", "jaraco.classes", "jaraco.context", "jaraco.functools"):
    try:
        datas_collected += copy_metadata(_meta_pkg)
    except Exception:
        pass

# ---------------------------------------------------------------------------
# Application source tree and static assets
# ---------------------------------------------------------------------------
# fmt: off
# Frontend pages with content-hashed script and style URLs (tools/stamp_asset_urls.py, system review 2026-11-28
# W3-04): the desktop exe loads frontend/index.html from disk in WebView2, so a changed file must get a new URL.
# The source pages carry no ?v= query; the stamped copies replace them in the bundle, everything else is copied as is.
sys.path.insert(0, SPECPATH)
from pathlib import Path as _Path
from tools.stamp_asset_urls import write_stamped as _write_stamped
_frontend_datas = [(str(p), "frontend") for p in _write_stamped(_Path(SPECPATH) / "build" / "stamped_html")]
for _p in sorted((_Path(SPECPATH) / "frontend").iterdir()):
    if _p.is_dir():
        _frontend_datas.append((str(_p), f"frontend/{_p.name}"))
    elif _p.suffix.lower() != ".html":
        _frontend_datas.append((str(_p), "frontend"))

app_datas = _frontend_datas + [
    # Tool scripts called via subprocess.Popen([sys.executable, script, ...])
    # main.py's script-runner mode executes these inside the frozen interpreter
    ("tools",           "tools"),
    # src package source — ensures all modules are present even if PyInstaller's
    # static analysis misses them (e.g. modules not reachable from main.py)
    # (includes src/reference/reference.db, the read-only shipped reference data, and
    # src/reference/demo_seed.rpx, the seed demo plan; the input/demo CSV folder is not bundled)
    ("src",             "src"),
    # Curated field help, served with the plan rows (src/field_help.py)
    ("reference_src/field_help.json", "reference_src"),
]
# fmt: on

all_datas = datas_collected + app_datas

# ---------------------------------------------------------------------------
# Hidden imports not caught by static analysis
# ---------------------------------------------------------------------------
hidden_imports = hiddenimports_collected + [
    # Local HTTP runtime is stdlib-only; no Flask/Werkzeug hidden imports.
    # numpy sub-packages accessed lazily (numpy itself is fully collected via collect_all)
    "numpy.core._multiarray_umath",
    "numpy.lib.npyio",
    # openpyxl lazy chart/drawing imports
    "openpyxl.chart",
    "openpyxl.drawing",
    "openpyxl.styles",
    "openpyxl.utils",
    # segno (multi-user gateway TOTP enrollment QR code, BSD-3-Clause): only src/gateway imports it,
    # and the gateway is not yet reached from main.py, so name it here for the frozen build.
    "segno",
    # pypdf (1099-B PDF import, BSD-3-Clause): imported lazily inside a function, so name it here (W4-01).
    "pypdf",
    # keyring (WP8.2): backends are discovered through entry points / importlib at runtime, so
    # static analysis misses them. Windows Credential Manager is the primary target.
    "keyring",
    "keyring.backends",
    "keyring.backends.Windows",
    "keyring.backends.macOS",
    "keyring.backends.SecretService",
    "keyring.backends.fail",
    "jaraco.classes",
    "jaraco.context",
    "jaraco.functools",
    # stdlib modules sometimes missed on Windows
    "sqlite3",
    "csv",
    "json",
    "zipfile",
    "xml.etree.ElementTree",
    # src package — collected below via collect_submodules but listed for safety
    "src",
    "src.server",
    "src.server.app_core",
    "src.server.base_routes",
    "src.server.workbook_routes",
    "src.server.admin_routes",
    # route modules split out of plan_routes / workbook_routes (R1128-ARC-02) and their registry
    "src.server.route_registry",
    "src.server.route_helpers",
    "src.server.runtime_routes",
    "src.server.holdings_routes",
    "src.server.pricing_routes",
    "src.server.plan_routes",
    "src.server.plan_config_routes",
    "src.server.rental_routes",
    "src.server.strategy_asset_routes",
    "src.server.housing_routes",
    "src.server.ytd_routes",
    "src.server.sales_routes",
    "src.server.cash_routes",
    "src.server.reconcile_routes",
    "src.server.attention_routes",
    "src.server.spending_routes",
    "src.server.plans_registry_routes",
    "src.server.import_export_routes",
    "src.server.monarch_routes",
    "src.server.draw_forecast_routes",
    "src.reporting",
    "src.reporting.workbook_builder",
    "src.reporting.dashboard",
]

# Collect every sub-module of the src package
hidden_imports += collect_submodules("src")

# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------
a = Analysis(
    ["main.py"],
    pathex=["."],          # project root on sys.path so "src" is importable
    binaries=binaries_collected,
    datas=all_datas,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Test infrastructure — not needed at runtime
        "pytest", "_pytest", "py",
        # IPython / Jupyter not used here
        "IPython", "ipykernel", "notebook",
        "tkinter",
        # Unused at runtime (ARC-007 import scan); keep them out even if
        # installed in the build environment.
        "matplotlib", "reportlab", "PIL", "cryptography",
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,      # onedir: binaries go in COLLECT, not embedded
    name="retirement_planner",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,                  # never UPX-pack: attested bytes are the bytes that run, and AV heuristics flag UPX
    console=True,               # keep console visible so server logs are readable
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="frontend/assets/retirement_planner.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,                  # never UPX-pack: attested bytes are the bytes that run, and AV heuristics flag UPX
    upx_exclude=[],
    name="retirement_planner",  # dist/retirement_planner/
)
