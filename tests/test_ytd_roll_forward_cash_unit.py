"""Year-End Transition, "Start tracking": rolling the account setup forward also rolls Prior Year End Cash, so last
year's figure never feeds the Insights Snapshot's new year-to-date Cash Start."""
from pathlib import Path
from types import SimpleNamespace

from src import ytd_tracking
from src.server_services.ytd_service import YtdService, YtdServiceContext


def _service(tmp_path, rows, holdings_cash, current):
    ctx = YtdServiceContext(base_dir=tmp_path, plan_data_path=lambda *a, **k: Path(tmp_path) / "x.csv",
                            path_roots_from_config=lambda: [], server_path_allowed=lambda p: (True, ""), audit=lambda *a: None)
    svc = YtdService(ctx)
    saved = {}
    svc.ytd = SimpleNamespace(
        GROWTH_ROLES=ytd_tracking.GROWTH_ROLES, parse_money=ytd_tracking.parse_money,
        ytd_summary=lambda *_a, **_k: {"investment_balance": {"account_growth_rows": [
            {"account": a, "current_value": v} for a, v in current.items()]}},
        read_account_setup=lambda _d: saved.get("rows", rows),
        write_account_setup=lambda _d, r: saved.update(rows=r))
    svc._holdings_cash = lambda: holdings_cash
    return svc, saved


def _row(account, mapped, cash="9999.00", role="Investment"):
    return {"Account": account, "Role": role, "Mapped Investment Account": mapped, "Prior Year End Cash": cash,
            "Prior Year End Balance": "1", "Prior Year End Date": "2025-12-31"}


def test_roll_forward_replaces_prior_year_end_cash_with_the_holdings_cash(tmp_path):
    svc, saved = _service(tmp_path, [_row("IRA at Fidelity", "Member_1_IRA")], {"Member_1_IRA": 1234.5}, {"IRA at Fidelity": 50000})
    svc.roll_forward_account_setup()
    assert saved["rows"][0]["Prior Year End Cash"] == "1234.50"
    assert saved["rows"][0]["Prior Year End Balance"] == "50000.00"


def test_roll_forward_clears_a_stale_cash_figure_when_there_is_no_holdings_cash(tmp_path):
    svc, saved = _service(tmp_path, [_row("IRA at Fidelity", "Member_1_IRA")], {}, {"IRA at Fidelity": 50000})
    svc.roll_forward_account_setup()
    assert saved["rows"][0]["Prior Year End Cash"] == ""


def test_roll_forward_leaves_other_roles_cash_alone(tmp_path):
    row = _row("Pension", "", cash="", role="Annuity")
    svc, saved = _service(tmp_path, [row], {"": 5.0}, {"Pension": 100})
    svc.roll_forward_account_setup()
    assert saved["rows"][0]["Prior Year End Cash"] == ""
