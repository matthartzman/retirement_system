# Portability setting and survivor benefit start (December 2026)

**What was wrong.** Turning federal portability off did not change the estate tax: the
survivor always kept both spouses' exemptions. And the survivor Social Security benefit
always started at the earliest age, reduced for life, with no option to take one's own
benefit first and switch to the full survivor benefit later.

**What changed.**

- With portability off, after the first death the survivor keeps only their own federal
  exemption, and a funded credit-shelter trust stays outside the survivor's estate. The
  Estate sheet shows the trust as a separate line when this applies.
- A new Social Security setting, `survivor_benefit_start`, offers three choices: earliest
  (the default and the prior behaviour), own benefit first with a switch at survivor full
  retirement age, or whichever pays more over the plan.
- Both were built ahead of the estate attorney's and benefits counselor's review, by
  owner decision. FINANCIAL_METHODS rows B2 and A27 record what is still to be confirmed.

**What you may notice.** Plans that keep portability on and the default survivor start do
not change. A plan with portability off and a survivor estate above one exemption (about
$15M) shows more federal estate tax: a $25M survivor estate goes from $0 to about $4.0M.
