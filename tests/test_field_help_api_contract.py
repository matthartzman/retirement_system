"""Curated field help is served with the plan rows (``GET /api/config/rows`` -> ``field_help``).

The help panel reads it from there; the source of truth is ``reference_src/field_help.json``, which the
frozen executable ships (``retirement_planner.spec``).
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_field_help_file_is_well_formed():
    data = json.loads((ROOT / "reference_src" / "field_help.json").read_text(encoding="utf-8"))
    assert len(data) >= 479
    for key, entry in data.items():
        assert key == key.lower() and " " not in key, key
        assert set(entry) <= {"purpose", "impact", "consider"} and entry, key
        assert all(isinstance(v, str) and v.strip() for v in entry.values()), key


def test_field_help_key_drops_the_person_number():
    from src.field_help import field_help_key

    assert field_help_key("member_2_mortality_age") == "member_mortality_age"
    assert field_help_key(" Residence_State ") == "residence_state"


def test_rows_payload_carries_the_field_help():
    from src.server import app

    client = app.test_client()
    resp = client.get("/api/config/rows", headers={"X-User-Role": "admin"})
    assert resp.status_code == 200
    help_ = resp.get_json()["field_help"]
    assert help_["survivor_filing_status"]["purpose"].startswith("The filing status used after the first death")
    assert "member_nickname" in help_


def test_the_frozen_build_ships_the_file():
    spec = (ROOT / "retirement_planner.spec").read_text(encoding="utf-8")
    assert '("reference_src/field_help.json", "reference_src")' in spec
