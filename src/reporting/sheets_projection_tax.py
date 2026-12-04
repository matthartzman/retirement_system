"""Lifetime Tax Projection sheet builder (Sheet 7).

Displays year-by-year tax analysis including:
- Filing status and age progression
- AGI, taxable income, and effective tax rates
- Federal, state, NIIT, payroll tax, and IRMAA components
- Lifetime tax totals and effective/marginal rate analysis
"""

from .workbook_common import (
    DGRAY,
    FMT_DOLLAR,
    FMT_INT,
    FMT_PCT,
    FMT_YEAR,
    NAVY,
    WHITE,
    deflate_to_present,
    get_column_letter,
    marginal_rate,
    qc,
    section_title,
    write_cell,
    write_hdr,
)


def build_sheet_lifetime_tax(ws, c, rows):
    """Lifetime Tax Projection"""
    ws.sheet_view.showGridLines = False
    # WP12.7: with Rental Properties on, two columns follow the historic 16: the Schedule E amount
    # the passive-loss limit lets into AGI, and the tax on a rental sale outside ordinary income
    # (already inside Total Tax). Off, the layout and the totals are unchanged.
    rental_on = any('rental_net_cash_flow' in x for x in rows)
    # An Other Asset sale (start-up equity, art ...) adds one column: the gain taxed that year and its tax
    # outside the named columns; the long-term part's federal tax is inside Total Tax via the LTCG line.
    other_sale_on = any(x.get('other_asset_sale_ltcg_gain') or x.get('other_asset_sale_collectible_gain')
                        or x.get('other_asset_sale_ordinary_gain') for x in rows)
    # A Note Receivable with installment-sale gain adds two more: the gain in that year's principal and the tax
    # on its short-term part (the long-term part's tax is inside Total Tax via the LTCG line).
    note_gain_on = any(x.get('note_gain_st') or x.get('note_gain_lt') for x in rows)
    # Net short-term gain on lots sold from taxable accounts is ordinary income: its federal tax is inside Total
    # Tax and gets one last column, so a reader adding the named tax columns can account for the difference.
    st_lot_on = any(x.get('st_gain_tax_from_lot_sales') for x in rows)
    n_cols = (18 if rental_on else 16) + (2 if other_sale_on else 0) + (2 if note_gain_on else 0) + (1 if st_lot_on else 0)
    section_title(ws, 1, 'LIFETIME TAX PROJECTION', n_cols)

    r = 2
    # Kept short deliberately: a long note merged across every column wraps
    # into an oversized row on a 16-column table. A longer version of this
    # note previously did exactly that.
    write_cell(ws, r, 1,
               '"Marginal Rate (bracket)" is the statutory bracket alone; "Effective Marginal Rate" '
               'is what one more $1,000 actually costs this household this year (Social Security '
               'inclusion + NIIT). It excludes IRMAA, which is set from income two years prior — see '
               '"Future IRMAA Impact" for that instead — and the ACA premium tax credit cliff.',
               align='left')
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=16)
    ws.row_dimensions[r].height = 30
    r += 2
    _n1 = str(c.get('h_nick') or c.get('h_name') or 'Member 1')
    _n2 = str(c.get('w_nick') or c.get('w_name') or 'Member 2')
    hdrs = ['Year',f'{_n1} Age',f'{_n2} Age','Filing','AGI','Taxable Income',
            'Fed Tax','State Tax','NIIT','Payroll Tax','IRMAA',
            'Total Tax','Effective Rate','Marginal Rate (bracket)',
            'Effective Marginal Rate','Future IRMAA Impact']
    if rental_on:
        hdrs += ['Rental Schedule E in AGI', 'Rental Sale Tax']
    if other_sale_on:
        hdrs += ['Other Asset Sale Gain', 'Collectible / Short-Term Gain Tax']
    if note_gain_on:
        hdrs += ['Note Installment Gain (ST + LT)', 'Note Short-Term Gain Tax']
    if st_lot_on:
        hdrs += ['Short-Term Lot Gain Tax']
    for i, h in enumerate(hdrs, 1):
        write_hdr(ws, r, i, h, NAVY, WHITE, size=9)
    r += 1

    lifetime_fed = 0; lifetime_state = 0; lifetime_niit = 0; lifetime_total = 0
    # C5: "Lifetime Total Tax" adds a 2026 dollar and a 2058 dollar together
    # with no inflation adjustment -- deflate_to_present() companions below
    # give a purchasing-power-comparable total alongside the nominal sum.
    lifetime_rental_agi = 0.0; lifetime_rental_sale_tax = 0.0
    lifetime_fed_pv = 0; lifetime_state_pv = 0; lifetime_niit_pv = 0; lifetime_total_pv = 0

    for row in rows:
        eff_rate = row['total_tax'] / row['agi'] if row['agi'] > 0 else 0
        # WI-023 / FIN-003: statutory ordinary bracket of the next ordinary dollar --
        # qualified dividends sit above the ordinary stack at 0/15/20%.
        _ord_taxable = max(0.0, float(row['taxable_inc'] or 0.0)
                           - min(max(0.0, float(row.get('portfolio_qualified_dividends') or 0.0)),
                                 max(0.0, float(row['taxable_inc'] or 0.0))))
        marg = marginal_rate(_ord_taxable, row['year'], row['filing'], c['brk_inf'])
        # What another $1,000 of ordinary income actually costs THIS year --
        # the Social Security torpedo and NIIT, on top of statutory tax.
        # Excludes IRMAA (see the note above this table for why) and the ACA
        # PTC cliff. Computed in the engine where the year's inputs are in
        # scope; see deterministic_engine's effective-marginal-rate block.
        emr = row.get('effective_marginal_rate')
        irmaa_flag = 'Yes — raises a future premium' if row.get('effective_marginal_rate_irmaa_cliff') else ''
        vals = [row['year'], row['h_age'], row['w_age'], row['filing'],
                row['agi'], row['taxable_inc'],
                row['fed_tax'], row['state_tax'], row['niit'],
                row['payroll_tax'], row['irmaa'],
                row['total_tax'], eff_rate, marg,
                emr if emr is not None else '', irmaa_flag]
        if rental_on:
            vals += [row.get('rental_schedule_e_to_agi', 0.0),
                     row.get('rental_sale_ltcg_tax', 0.0) + row.get('rental_tax_adjustment', 0.0)]
        if other_sale_on:
            vals += [row.get('other_asset_sale_ltcg_gain', 0.0) + row.get('other_asset_sale_collectible_gain', 0.0)
                     + row.get('other_asset_sale_ordinary_gain', 0.0),
                     row.get('other_asset_sale_stacked_tax', 0.0)]
        if note_gain_on:
            vals += [row.get('note_gain_st', 0.0) + row.get('note_gain_lt', 0.0),
                     row.get('note_gain_stacked_tax', 0.0)]
        if st_lot_on:
            vals += [row.get('st_gain_tax_from_lot_sales', 0.0)]
        for col_idx, val in enumerate(vals, 1):
            if col_idx == 1:
                fmt = FMT_YEAR
            elif col_idx in (2, 3):  # ages
                fmt = FMT_INT
            elif col_idx in (4, 16): # filing, IRMAA-impact flag
                fmt = None
            elif col_idx in (13, 14, 15):
                fmt = FMT_PCT
            else:
                fmt = FMT_DOLLAR
            write_cell(ws, r, col_idx, val, fmt=fmt,
                       align='right' if col_idx>4 else 'center')
        lifetime_rental_agi += row.get('rental_schedule_e_to_agi', 0.0)
        lifetime_rental_sale_tax += row.get('rental_sale_ltcg_tax', 0.0) + row.get('rental_tax_adjustment', 0.0)
        lifetime_fed   += row['fed_tax']
        lifetime_state += row['state_tax']
        lifetime_niit  += row['niit']
        lifetime_total += row['total_tax']
        lifetime_fed_pv   += deflate_to_present(row['fed_tax'], row['year'], c)
        lifetime_state_pv += deflate_to_present(row['state_tax'], row['year'], c)
        lifetime_niit_pv  += deflate_to_present(row['niit'], row['year'], c)
        lifetime_total_pv += deflate_to_present(row['total_tax'], row['year'], c)
        r += 1

    # Totals
    r += 1
    totals = [('Lifetime Federal Tax', lifetime_fed, lifetime_fed_pv),
              (f'Lifetime State Tax ({c["state"][:2]})',   lifetime_state, lifetime_state_pv),
              ('Lifetime NIIT',        lifetime_niit, lifetime_niit_pv),
              ('Lifetime Total Tax',   lifetime_total, lifetime_total_pv)]
    if rental_on:
        totals += [('Lifetime Rental Schedule E added to AGI (after the passive-loss limit)', lifetime_rental_agi, None),
                   ('Lifetime Tax on Rental Sales (outside ordinary income; included in Total Tax)',
                    lifetime_rental_sale_tax, None)]
    for label, val, val_pv in totals:
        write_cell(ws, r, 1, label, bold=True, bg=NAVY, fg=WHITE)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
        write_cell(ws, r, 7, val, fmt=FMT_DOLLAR, bold=True, bg=NAVY, fg=WHITE)
        r += 1
        if val_pv is None:
            continue
        write_cell(ws, r, 1, f"{label} (Today's $)", bg=DGRAY, fg=WHITE)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
        write_cell(ws, r, 7, val_pv, fmt=FMT_DOLLAR, bg=DGRAY, fg=WHITE)
        r += 1

    for col in range(1, n_cols - 1):
        ws.column_dimensions[get_column_letter(col)].width = 14

    qc('7. Lifetime Tax', 'Lifetime totals present', True,
       f"Total: ${lifetime_total:,.0f}")
