"""Lot growth index (design documentation/archive/superpowers/plans/2026-12-03-lot-growth-index-design-and-plan.md).

A tax lot's value in a projection year is today's price times its account's index: the compounded price return
(account return less distribution yield) of the years before. Basis never moves with growth. Money that enters
a taxable account becomes a lot at cost. The index lives on the ``LotEngine`` so a deep copy carries it.
"""
from __future__ import annotations

from typing import Any, Mapping

_CASH_SYMBOLS = frozenset({"SGOV", "BIL"})


def is_cash_symbol(symbol: Any) -> bool:
    """Cash and money-market positions hold their price: they never carry a capital gain."""
    s = str(symbol or "").strip().upper()
    return s.startswith("CASH") or s in _CASH_SYMBOLS or (len(s) == 5 and s.endswith("XX"))


def lot_price(engine: Any, account: str, symbol: Any, year: int | None) -> float:
    """Today's price of ``symbol`` grown to ``year`` for ``account``; 0.0 when unknown."""
    prices = getattr(engine, "prices", None) or {}
    base = float(prices.get(str(symbol).strip().upper(), prices.get(symbol, 0.0)) or 0.0)
    index = getattr(engine, "growth_index", None)
    return base * index(account, symbol, year) if index else base


def record_growth(c: Mapping[str, Any], year: int, growth: Any, deposits: Mapping[str, float],
                  basis_free_deposits: Mapping[str, float]) -> None:
    """Move every taxable account's index by the price return ``apply_end_of_year_growth`` just used.

    ``deposits`` is the year's money into each account; the part also in ``basis_free_deposits`` is already
    gain-free and buys no lot. The ``flat`` setting records nothing, so lots stay at today's price.
    """
    engine = c.get("lot_engine")
    if c.get("lot_growth", "account") == "flat" or not hasattr(engine, "record_year_end"):
        return
    returns = getattr(growth, "price_returns", None) or {}
    reinvested = getattr(growth, "reinvested", None) or {}
    for account in c.get("taxable_ids") or []:
        if account in returns:
            new = float(deposits.get(account, 0.0) or 0.0) - float(basis_free_deposits.get(account, 0.0) or 0.0)
            engine.record_year_end(account, year, price_return=returns[account],
                                   reinvested=reinvested.get(account, 0.0), deposited=max(0.0, new))


class LotGrowth:
    """Mixin for ``LotEngine``: the per-account price index and the lots a projection buys."""

    lots: dict
    prices: dict

    def begin_run(self) -> None:
        """Start of a projection: forget the last run's index and remove the lots it bought."""
        for account, symbol, lot in getattr(self, "_bought", []):
            held = (self.lots.get(account) or {}).get(symbol)
            if held and lot in held:
                held.remove(lot)
        self._bought: list = []
        self._index: dict[str, dict[int, float]] = {}

    def growth_index(self, account: str, symbol: Any, year: int | None) -> float:
        years = getattr(self, "_index", {}).get(account)
        if year is None or not years or is_cash_symbol(symbol):
            return 1.0
        year = int(year)
        if year in years:
            return years[year]
        last = max(years)
        return years[last] if year > last else 1.0

    def price_for(self, account: str, symbol: Any, year: int | None = None) -> float:
        return float(self.prices.get(symbol, 0) or 0) * self.growth_index(account, symbol, year)

    def record_year_end(self, account: str, year: int, *, price_return: float,
                        reinvested: float = 0.0, deposited: float = 0.0) -> None:
        """Close ``year`` for ``account``: buy lots for the money that came in, then move the index.

        A deposit buys at the year's price, so it earns the year's return as the balance does; reinvested
        distributions buy at the year-end price. Both only in an account that holds a non-cash lot.
        """
        if not hasattr(self, "_index"):
            self.begin_run()
        symbol = self._buy_symbol(account, year)
        if symbol is not None:
            self._buy(account, symbol, year, deposited, self.price_for(account, symbol, year))
        years = self._index.setdefault(account, {})
        now = years.get(int(year), self.growth_index(account, None, year))
        years[int(year)] = now
        years[int(year) + 1] = now * max(0.0, 1.0 + float(price_return))
        if symbol is not None:
            self._buy(account, symbol, year, reinvested, self.price_for(account, symbol, int(year) + 1))

    def move_lots(self, src: str, dst: str, year: int | None) -> None:
        """Hand ``src``'s lots to ``dst`` when the account's money moves (a death transition).

        Basis and acquisition dates travel with the lot. A lot is worth today's price times its account's index,
        and the two accounts' indexes differ, so the quantity is rescaled to keep the lot worth what it was.
        """
        held = self.lots.get(src) or {}
        if src == dst or not any(held.values()):
            return
        target = self.lots.setdefault(dst, {})
        moved: dict[int, tuple[str, Any]] = {}
        for symbol, lots in held.items():
            into = self.growth_index(dst, symbol, year)
            scale = self.growth_index(src, symbol, year) / into if into > 0 else 1.0
            for lot in lots:
                lot.qty *= scale
                moved[id(lot)] = (dst, symbol)
            target.setdefault(symbol, []).extend(lots)
        held.clear()  # in place: ``lots`` is the same dict the config's ``lots_by_account`` names
        self._bought = [(*moved.get(id(lot), (account, symbol)), lot) for account, symbol, lot in self._bought]

    def _buy_symbol(self, account: str, year: int) -> str | None:
        """The account's largest non-cash holding. Which one does not change any gain: the index is per account."""
        held = {s: sum(lot.qty for lot in lots) * self.price_for(account, s, year)
                for s, lots in (self.lots.get(account) or {}).items() if lots and not is_cash_symbol(s)}
        priced = {s: v for s, v in held.items() if self.prices.get(s, 0)}
        return max(priced, key=lambda s: priced[s]) if priced else None

    def _buy(self, account: str, symbol: str, year: int, amount: float, price: float) -> None:
        amount = float(amount or 0.0)
        if amount <= 0.005 or price <= 0:
            return
        from .core import TaxLot
        lot = TaxLot(symbol, amount / price, amount, f"{int(year)}-01-01")
        self.lots[account][symbol].append(lot)
        self._bought.append((account, symbol, lot))
