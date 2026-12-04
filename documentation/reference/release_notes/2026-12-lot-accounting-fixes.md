# Tax lot accounting fixes (December 2026)

**What was wrong.** Four gaps in how the projection tracked tax lots:

- When lots were chosen "highest cost first", the comparison used cost per share, which cannot compare a $10
  stock with a $100 one. The lot with the most basis per dollar sold is the right first choice.
- A sale from a lot worth less than its basis showed no loss, so losses never reduced the year's tax.
- At a death, the account's money moved to the surviving spouse's account but its lots stayed behind.
- The trading cost of a tax-loss or gain harvest left the account without appearing in the Account
  Reconciliation roll-forward, so it showed a false footing error.

**What changed.**

- Lots are ordered by basis per dollar of value (long-term first).
- A loss on an ordinary withdrawal is realized. It offsets gains, then up to $3,000 of ordinary income, and
  the rest carries forward. The tax saved lowers that year's cash need.
- Lots follow their account's money at a death, at the same value.
- Harvest trading costs are a column on the Account Reconciliation sheet and in the roll-forward check.

**Follow-up (same month): charitable lots and capital-loss character.**

- A gift of stock in kind now takes the lots with the most gain per dollar first. Before, it ranked by cost per
  share, which cannot compare a $10 stock with a $100 one, and ranked accounts by their total embedded gain, so a
  large, lightly appreciated account beat a small, heavily appreciated one.
- Capital losses and gains keep their holding period. Short-term losses offset short-term gains first,
  long-term losses long-term gains first, then the two net; the $3,000 ordinary-income offset uses short-term
  losses first, and the carryforward keeps its character. The net short-term gain is taxed as ordinary income;
  it was taxed at the long-term rate before.
- The Lifetime Tax sheet adds a `Short-Term Lot Gain Tax` column in a plan where a year has that tax (it is
  already inside Total Tax). The tax-loss-harvesting sheet note and the help for the tax-loss-harvesting setting
  now describe the netting by holding period.
- These two changes move no figure on the sample plan or the synthetic test plans. Plans that sell or harvest
  recently bought lots, or gift appreciated stock from several accounts, can see differences.

**Who sees different numbers.** Plans with holdings lots in a taxable account that hold more than one symbol
there. On the sample plan, lifetime tax falls $1,858 (0.2%) and ending net worth rises $3,383 (0.1%).
The reconciliation and death-transition fixes change no sample-plan figure.
