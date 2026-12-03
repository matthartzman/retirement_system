# Account draw order now changes draws (December 2026)

**What was wrong.** The Withdrawal order editor said accounts nearer the top are
drawn first within their account type, but saving it changed no withdrawal. It only
changed which account received year-end surplus, sale proceeds and contributions.

**What changed.**

- Saved Account Order rows now decide which account of a tax type is drawn first
  (pre-tax, taxable, Roth, HSA). The lowest number drains first, accounts with equal
  numbers share the draw in proportion to balance, and accounts with no number are
  drawn last. When the first account runs out the rest comes from the next, so the
  amount drawn does not change.
- Automatic Roth conversions take their money from ranked pre-tax accounts first.
- RMD amounts stay per member and proportional.
- Deposits no longer follow the draw order; they use the account order as stored.
- The editor's default is now "no order" (a proportional split). Reset to default
  order removes the saved rows.

**Who sees different numbers.** Only plans with saved Account Order rows. Their
build shows a notice starting "Withdrawal order:". A plan without those rows builds
byte-identical output.
