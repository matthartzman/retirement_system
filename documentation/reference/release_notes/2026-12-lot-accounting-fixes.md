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

**Who sees different numbers.** Plans with holdings lots in a taxable account that hold more than one symbol
there. On the sample plan, lifetime tax falls $1,858 (0.2%) and ending net worth rises $3,383 (0.1%).
The reconciliation and death-transition fixes change no sample-plan figure.
