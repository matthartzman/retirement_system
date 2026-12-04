# Tax lot values now grow with the accounts (December 2026)

**What was wrong.** Projections valued every tax lot at today's price in every future year while account
balances grew. A later sale used up too much of a lot and showed too little gain, so lifetime taxes were
understated.

**What changed.**

- In taxable accounts a lot's value now follows its account's price return (the return less dividends and
  interest). Cost basis does not change. Cash and money-market positions keep their price.
- Reinvested dividends and money deposited into a taxable account become new lots at cost.
- Withdrawal gains, tax-loss and gain harvesting, in-kind charitable gifts and the end-of-plan deferred gain
  all use the grown values. With gain harvesting set to apply, lots can now be harvested again in later years,
  with the trading cost each time.
- The Draw Forecast limitation notice about flat lot prices is replaced: all holdings of one account are
  assumed to appreciate alike.

**Who sees different numbers.** Plans with holdings lots in a taxable account. On the sample plan, lifetime
tax rises $30,285 (3.6%) and ending net worth falls $43,804 (1.0%).

**Keeping the old behaviour.** Add the plan row `Withdrawal Policy,,lot_growth` with the value `flat`.
