"""The ordinary-bracket table's value year is the year of the table in force for the run year.

W0-01 (2027 tax refresh): once a later dated table is on file (the next year's brackets, loaded in
December), the value year used to index brackets must still be the year of the table the engine
loaded, or every later projection year skips one year of indexing.
"""
from src import taxes
from src.tax_law import load_tax_law_dataset
from src.year_end import reference_rows_missing


def _bracket_year(reference_year: int) -> int:
    _engine, provenance, _source = taxes._load_federal_tax_law_tables(reference_year)
    return provenance['_ordinary_bracket_effective_year']['tax_year']


def test_bracket_value_year_matches_the_table_in_force():
    ds = load_tax_law_dataset()
    for year in (2026, 2027, 2030):
        table = ds.bracket_table('ordinary', year)
        assert _bracket_year(year) == table[0].effective_year


def test_a_later_table_on_file_does_not_relabel_the_run_year_table():
    later = max(b.effective_year for b in load_tax_law_dataset().brackets)
    earlier = later - 1
    engine, _prov, _src = taxes._load_federal_tax_law_tables(earlier)
    assert _bracket_year(earlier) == earlier
    assert engine['ordinary_brackets']['MFJ'] == [
        (b.lower, float('inf') if b.upper is None else b.upper, b.rate)
        for b in load_tax_law_dataset().bracket_table('ordinary', earlier)]


def test_module_constants_agree_for_the_frozen_reference_year():
    assert taxes.FEDERAL_BRACKETS_VALUE_YEAR == load_tax_law_dataset().bracket_table(
        'ordinary', taxes.TAX_REFERENCE_YEAR)[0].effective_year


def test_2027_published_tables_are_dated():
    assert reference_rows_missing(2027) == []


def test_2027_mfj_tax_at_a_published_bracket_edge():
    # Rev. Proc. 2026-35 sec. 3.01, Table 1: over 104,050 the tax is 11,974.00 plus 22% of the excess.
    engine, _prov, _src = taxes._load_federal_tax_law_tables(2027)
    tax = 0.0
    for lo, hi, rate in engine['ordinary_brackets']['MFJ']:
        if 104050 <= lo:
            break
        tax += (min(104050, hi) - lo) * rate
    assert round(tax, 2) == 11974.00
    assert engine['standard_deduction']['MFJ'] == 33200
