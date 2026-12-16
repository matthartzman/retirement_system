"""Identical rows inside one transactions file are separate purchases in "Add without replacing" (R1214-QA-03, W4-04).

Owner decision W0-05 (2026-12-16): incoming rows are checked only against the rows stored before the import, as
"Replace all" and the Monarch merge already treat them. The preview counts what the import will do.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from src import ytd_tracking as ytd
from src.import_preview import preview_ytd_transactions_import
from tests.plan_fixture import plan_dataset_rows, write_plan_dataset

HEADER = "Date,Merchant,Category,Account,Original Statement,Notes,Amount,Tags,Owner\n"
COFFEE = "2026-03-02,Cafe,Coffee,Checking,,, -4.50,,Household\n"
TODAY = date(2026, 6, 26)


def _root(tmp_path: Path, stored: str = "") -> Path:
    root = tmp_path / "input"
    root.mkdir()
    write_plan_dataset(tmp_path, "ytd_transactions.csv", HEADER + stored)
    return root


def test_two_identical_charges_in_one_file_are_both_kept_like_replace_mode(tmp_path):
    root = _root(tmp_path)
    text = HEADER + COFFEE + COFFEE
    preview = preview_ytd_transactions_import(root, text, mode="incremental", today=TODAY)
    out = ytd.import_transactions(root, text, mode="incremental", today=TODAY)
    assert out["success"] is True
    assert len(plan_dataset_rows(tmp_path, "ytd_transactions.csv")) == 2
    assert preview["rows_added"] == 2 and preview["total_after"] == 2
    assert preview["duplicate_candidates"]["within_upload_rows"] == 1
    assert any("kept as separate purchases" in w for w in preview["warnings"])


def test_rows_already_stored_are_still_skipped_however_often_the_file_repeats_them(tmp_path):
    root = _root(tmp_path, stored="2026-01-05,Grocer,Groceries,Checking,,, -40.00,,Household\n")
    text = HEADER + "2026-01-05,Grocer,Groceries,Checking,,, -40.00,,Household\n" * 2 + COFFEE + COFFEE
    preview = preview_ytd_transactions_import(root, text, mode="incremental", today=TODAY)
    ytd.import_transactions(root, text, mode="incremental", today=TODAY)
    rows = plan_dataset_rows(tmp_path, "ytd_transactions.csv")
    assert len(rows) == 3  # the stored grocery row once, both coffees
    assert preview["rows_added"] == 2 and preview["total_after"] == 3
    assert any("match transactions already stored and will be skipped" in w for w in preview["warnings"])
