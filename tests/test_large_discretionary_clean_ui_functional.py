from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _load_app_core_without_flask():
    # W4-03: app_core is a package module (its relative imports have no direct-file fallback any more), and the
    # runtime is Flask-free, so it imports normally.
    from src.server import app_core

    return app_core


def test_canonical_large_discretionary_rows_are_visible_as_planned_spending(tmp_path):
    from tests.strategy_service_rows import service_over_rows
    mod = _load_app_core_without_flask()
    section = 'Cashflow'
    rows = [
        (section, 'Large Discretionary Expenses', 'extra_1_type', 'Weddings'),
        (section, 'Large Discretionary Expenses', 'extra_1_amount', '$100,000'),
        (section, 'Large Discretionary Expenses', 'extra_1_year', '2027'),
        (section, 'Large Discretionary Expenses', 'extra_2_type', 'Home Projects'),
        (section, 'Large Discretionary Expenses', 'extra_2_amount', '$25,000'),
        (section, 'Large Discretionary Expenses', 'extra_2_start_year', '2026'),
        (section, 'Large Discretionary Expenses', 'extra_2_end_year', '2030'),
    ]
    service, store, _events = service_over_rows(
        tmp_path, rows, normalize_large_discretionary_type=mod._normalize_large_discretionary_type)
    with store:
        payload, status = service.large_discretionary_payload()
    assert status == 200
    events = payload['events']
    assert [e['type'] for e in events] == ['Wedding', 'Other']
    assert events[0]['amount'] == '$100,000'
    assert events[1]['start_year'] == '2026'


def test_engine_reads_only_canonical_large_discretionary_section():
    src = (ROOT / 'src/data_io.py').read_text(encoding='utf-8') + (ROOT / 'src/parsing/client_sections.py').read_text(encoding='utf-8')
    assert "Large Discretionary Expenses" in src
    assert "Travel & Extras" not in src
