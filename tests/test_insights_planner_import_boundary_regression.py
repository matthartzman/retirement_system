"""W4-03 (R1214-ARC-08): the planner modules Financial Insight may import, declared in one place.

Financial Insight reaches into the planner package (``src``). A new dependency, or a new reach into a private
(underscore) name, must be added here on purpose, so a planner refactor cannot break Financial Insight silently.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FI = ROOT / "financial_trends_reporter"

ALLOWED_MODULES = frozenset({
    "src.access_core", "src.active_plan", "src.after_tax", "src.app_state", "src.balance_guard", "src.core",
    "src.data_io", "src.http_runtime", "src.http_runtime.hardened_server", "src.http_runtime.host_guard",
    "src.http_runtime.local_token_gate", "src.http_runtime.server", "src.http_runtime.wsgi_facade", "src.identity",
    "src.identity.store", "src.market_data", "src.monarch_autoupdate", "src.onedrive_guard", "src.other_asset_tax",
    "src.parsing.client_sections", "src.person_labels", "src.plan_datasets", "src.plan_file_io", "src.plan_registry",
    "src.platform_runtime", "src.portfolio_analytics", "src.realized_income_stack", "src.realized_tax", "src.reconcile",
    "src.sales_confirm", "src.sales_ledger", "src.secrets_store", "src.server_services", "src.spending_tracker",
    "src.stores", "src.workspace_context", "src.ytd_tracking",
})
# Private planner names Financial Insight uses today. Prefer a public name over adding to this list.
ALLOWED_PRIVATE = frozenset({
    "src.portfolio_analytics._is_cash_symbol",
    "src.core._infer_type",
    "src.http_runtime.server._configured_token",
})


def _planner_imports() -> tuple[dict[str, str], dict[str, str]]:
    modules: dict[str, str] = {}
    private: dict[str, str] = {}
    for f in sorted(FI.rglob("*.py")):
        where = str(f.relative_to(ROOT))
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module and node.module.split(".")[0] == "src":
                for alias in node.names:
                    modules.setdefault(node.module if node.module != "src" else f"src.{alias.name}", where)
                    if alias.name.startswith("_"):
                        private.setdefault(f"{node.module}.{alias.name}", where)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".")[0] == "src":
                        modules.setdefault(alias.name, where)
    return modules, private


def test_financial_insight_imports_only_declared_planner_modules():
    modules, _ = _planner_imports()
    new = {m: where for m, where in modules.items() if m not in ALLOWED_MODULES}
    assert not new, f"Financial Insight imports undeclared planner modules (add them to ALLOWED_MODULES on purpose): {new}"


def test_financial_insight_uses_no_new_private_planner_names():
    _, private = _planner_imports()
    new = {name: where for name, where in private.items() if name not in ALLOWED_PRIVATE}
    assert not new, f"Financial Insight imports private planner names: {new}"


def test_the_allowlists_hold_no_stale_entries():
    modules, private = _planner_imports()
    assert ALLOWED_MODULES <= set(modules), sorted(ALLOWED_MODULES - set(modules))
    assert ALLOWED_PRIVATE <= set(private), sorted(ALLOWED_PRIVATE - set(private))


def test_server_modules_have_no_direct_file_loading_fallbacks():
    """The route and service modules are package modules; ``except ImportError`` around an import was dead code."""
    offenders = []
    for folder in ("src/server", "src/server_services"):
        for f in sorted((ROOT / folder).glob("*.py")):
            for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Try) and all(isinstance(b, (ast.Import, ast.ImportFrom)) for b in node.body) and any(
                        isinstance(h.type, ast.Name) and h.type.id == "ImportError" for h in node.handlers):
                    offenders.append(f"{f.relative_to(ROOT)}:{node.lineno}")
    assert not offenders, offenders
