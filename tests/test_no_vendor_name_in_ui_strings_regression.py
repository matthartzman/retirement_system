"""Item 359: the third-party import is generic. The account-import feature never names its vendor.

The scan of user-visible strings for the vendor's name is in tools/check_ui_vocabulary.py, run by
tests/test_ui_vocabulary_lint_regression.py (W4-04: it reads string literals, not source lines).
"""
from __future__ import annotations


def test_nav_entry_is_generic_and_gated_by_the_plan_feature():
    from src import module_catalog as mc

    assert mc.step_gate_map()["monarch_reconciliation"] == "account_import"
    assert mc.CATALOG["account_import"].default_on is True
    assert "Monarch" not in mc.CATALOG["account_import"].name
    assert "Monarch" not in mc.CATALOG["account_import"].description
