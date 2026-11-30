"""The Simple / Complex Monte Carlo engine toggle: the plan row it edits, the choice labels the server sends, and
the engine keys the two values resolve to. The toggle's markup and its click handler are rendered and checked in
tests/frontend/mc_engine_toggle.test.mjs."""


def test_monte_carlo_engine_row_is_backfilled_into_plan_data():
    import src.server.app_core as ac

    assert ac.MONTE_CARLO_UI_PLAN_DATA_ROWS[0][:4] == ["Model Constants", "Monte Carlo", "mc_engine_mode", "quick_vectorized"]
    # A7 (Wave 3 item 3.12): the row set is wired into the declarative backfill table
    # (behavioural coverage of the backfill itself lives in tests/test_plan_data_backfill.py).
    assert any(entry.rows is ac.MONTE_CARLO_UI_PLAN_DATA_ROWS for entry in ac.PLAN_DATA_BACKFILL_ENTRIES)


def test_the_engine_choice_offers_simple_and_complex():
    import src.server.app_core as ac

    options = ac._choice_options_for_config_row("Model Constants", "Monte Carlo", "mc_engine_mode", "choice", "", {})
    assert [(o["value"], o["label"].split(" (")[0]) for o in options] == [
        ("quick_vectorized", "Simple — Quick Vectorized"),
        ("advanced_exact_scalar", "Complex — Advanced Exact Scalar"),
    ]


def test_engine_accepts_only_canonical_monte_carlo_modes():
    from src.data_io import _mc_engine_mode_from_plan_data

    def resolve(value):
        return _mc_engine_mode_from_plan_data({"Model Constants": {"Monte Carlo": {"mc_engine_mode": value}}})

    assert resolve("advanced_exact_scalar") == "exact_scalar"
    assert resolve("quick_vectorized") == "vectorized"
    assert resolve("") == "vectorized"  # blank is the default engine
    # the retired UI words are not aliases: they pass through unchanged, so a typo shows in diagnostics
    assert resolve("simple") == "simple"
    assert resolve("complex") == "complex"
