from __future__ import annotations

"""Current Snapshot view: live (delayed) valuation of liquid holdings plus the balance-sheet roll-up.

Step 2 pieces: the NYSE session calendar, the quote cache every /api/live-snapshot request
shares, and the prior year-end ("Start Value") prices. Design:
documentation/archive/superpowers/plans/2026-10-27-live-snapshot-design.md.
"""

import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time as dtime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import Any, Callable, Iterable

_APP_ROOT = Path(__file__).resolve().parent
_REPO_ROOT = _APP_ROOT.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from . import realized_tax_line  # noqa: E402
from src.portfolio_analytics import _fixed_income_subclass, _is_cash_symbol, classify_symbol  # noqa: E402,F401  (ARC-002: moved to src; re-exported)


def _nth_sunday(year: int, month: int, n: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(6 - first.weekday()) % 7 + 7 * (n - 1))


class _UsEastern(tzinfo):
    """America/New_York without zoneinfo: Windows has no system time-zone database, so
    ZoneInfo needs the tzdata package, which is not a dependency (and absent on CI). US rule
    since 2007: daylight time from 2:00 on the second Sunday of March to 2:00 on the first
    Sunday of November. The hour around each change is approximate; markets are shut then."""

    def utcoffset(self, dt):
        return timedelta(hours=-5) + self.dst(dt)

    def dst(self, dt):
        if dt is None:
            return timedelta(0)
        naive = dt.replace(tzinfo=None)
        start = datetime.combine(_nth_sunday(naive.year, 3, 2), dtime(2, 0))
        end = datetime.combine(_nth_sunday(naive.year, 11, 1), dtime(2, 0))
        return timedelta(hours=1) if start <= naive < end else timedelta(0)

    def tzname(self, dt):
        return "EDT" if self.dst(dt) else "EST"


EASTERN = _UsEastern()

# NYSE full-day closures and 1 pm early closes. Static per year (design 4.2: a full exchange
# calendar is a v2 item); add the next year's dates each December.
NYSE_HOLIDAYS = frozenset(date.fromisoformat(d) for d in (
    "2025-01-01", "2025-01-09", "2025-01-20", "2025-02-17", "2025-04-18", "2025-05-26", "2025-06-19",
    "2025-07-04", "2025-09-01", "2025-11-27", "2025-12-25",
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03",
    "2026-09-07", "2026-11-26", "2026-12-25",
    "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18", "2027-07-05",
    "2027-09-06", "2027-11-25", "2027-12-24",
))
NYSE_EARLY_CLOSES = frozenset(date.fromisoformat(d) for d in (
    "2025-07-03", "2025-11-28", "2025-12-24", "2026-11-27", "2026-12-24", "2027-11-26",
))

PRE_MARKET_OPEN = dtime(4, 0)
REGULAR_OPEN = dtime(9, 30)
REGULAR_CLOSE = dtime(16, 0)
EARLY_CLOSE = dtime(13, 0)
POST_MARKET_CLOSE = dtime(20, 0)


# ---- market calendar ----

def is_trading_day(d: date) -> bool:
    return d.weekday() < 5 and d not in NYSE_HOLIDAYS


def last_trading_day_on_or_before(d: date) -> date:
    while not is_trading_day(d):
        d -= timedelta(days=1)
    return d


def previous_trading_day(d: date) -> date:
    return last_trading_day_on_or_before(d - timedelta(days=1))


def next_trading_day_after(d: date) -> date:
    d += timedelta(days=1)
    while not is_trading_day(d):
        d += timedelta(days=1)
    return d


def _session_close_time(d: date) -> dtime:
    return EARLY_CLOSE if d in NYSE_EARLY_CLOSES else REGULAR_CLOSE


def session_open_utc(d: date) -> datetime:
    return datetime.combine(d, REGULAR_OPEN, tzinfo=EASTERN).astimezone(timezone.utc)


def session_close_utc(d: date) -> datetime:
    return datetime.combine(d, _session_close_time(d), tzinfo=EASTERN).astimezone(timezone.utc)


def market_status(now: datetime | None = None) -> dict[str, Any]:
    """``state``: pre (4:00-9:30 ET), open, post (to 20:00 ET) or closed; weekends and holidays closed."""
    local = (now or datetime.now(timezone.utc)).astimezone(EASTERN)
    d, t = local.date(), local.time()
    early = d in NYSE_EARLY_CLOSES
    if not is_trading_day(d) or t < PRE_MARKET_OPEN or t >= POST_MARKET_CLOSE:
        state = "closed"
    elif t < REGULAR_OPEN:
        state = "pre"
    elif t < _session_close_time(d):
        state = "open"
    else:
        state = "post"
    return {"state": state, "early_close": early, "trading_day": is_trading_day(d)}


def _sql_utc(dt: datetime) -> str:
    """The price_snapshots.as_of format (SQLite CURRENT_TIMESTAMP, UTC)."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


# ---- shared quote cache ----

def _default_fetch(symbols: Iterable[str]) -> dict[str, dict[str, Any]]:
    from src import market_data
    return market_data.quote_details(symbols)


class LiveQuoteCache:
    """Per-symbol quotes kept ``ttl`` seconds and shared by every request, so several tabs or a
    Refresh-now click never multiply provider calls. One lock: concurrent requests wait for the
    fetch in flight instead of starting their own. ``force`` (Refresh now) still refetches at
    most once per ``min_force_interval`` seconds. A fetch that outlives ``deadline`` seconds (a slow or
    stuck provider: the provider's own timeouts add up per symbol) is abandoned in the background and
    the last known quotes are returned, so the page never hangs behind it."""

    def __init__(self, fetch: Callable[[Iterable[str]], dict] = _default_fetch, *, ttl: float = 30.0,
                 min_force_interval: float = 10.0, clock: Callable[[], float] = time.monotonic,
                 deadline: float = 25.0):
        self._fetch = fetch
        self._ttl = ttl
        self._min_force_interval = min_force_interval
        self._clock = clock
        self._deadline = deadline
        self._lock = threading.Lock()
        self._quotes: dict[str, tuple[float, dict[str, Any]]] = {}
        self._pending: tuple[threading.Thread, dict[str, Any]] | None = None   # an abandoned, still-running fetch
        self.last_fetch_timed_out = False

    def _fetch_with_deadline(self, stale: list[str]) -> dict | None:
        """Quotes for ``stale``, or None if the provider didn't answer in time (it keeps running; its
        late answer is picked up by the next call instead of starting a second fetch on top of it)."""
        if self._pending is None:
            box: dict[str, Any] = {}

            def work() -> None:
                try:
                    box["quotes"] = self._fetch(stale) or {}
                except BaseException as exc:  # noqa: BLE001 - re-raised on the caller's thread
                    box["error"] = exc

            thread = threading.Thread(target=work, name="live-quote-fetch", daemon=True)
            thread.start()
            self._pending = (thread, box)
        thread, box = self._pending
        thread.join(self._deadline)
        if thread.is_alive():
            return None
        self._pending = None
        if "error" in box:
            raise box["error"]
        return box.get("quotes") or {}

    def get(self, symbols: Iterable[str], *, force: bool = False) -> dict[str, dict[str, Any]]:
        wanted = sorted({str(s).strip().upper() for s in symbols if str(s).strip()})
        with self._lock:
            now = self._clock()
            limit = self._min_force_interval if force else self._ttl
            stale = [s for s in wanted if s not in self._quotes or now - self._quotes[s][0] >= limit]
            self.last_fetch_timed_out = False
            if stale:
                fetched = self._fetch_with_deadline(stale)
                if fetched is None:
                    self.last_fetch_timed_out = True
                else:
                    for sym, quote in fetched.items():
                        self._quotes[str(sym).upper()] = (now, quote)
            return {s: self._quotes[s][1] for s in wanted if s in self._quotes}

    def age_seconds(self, symbols: Iterable[str]) -> float | None:
        """Age of the oldest cached quote among ``symbols`` (None when none is cached)."""
        with self._lock:
            times = [self._quotes[s][0] for s in (str(x).upper() for x in symbols) if s in self._quotes]
            return (self._clock() - min(times)) if times else None


# ---- prior year-end ("Start Value") and previous-close prices ----

def _default_snapshots(symbols: list[str], after_utc: str, before_utc: str) -> dict[str, float]:
    from src import portfolio_analytics
    return portfolio_analytics.snapshot_prices_between(symbols, after_utc, before_utc)


def _default_closes(symbol: str, start: date, end: date) -> dict[str, float]:
    from src import market_data
    return market_data.daily_closes(symbol, start, end)


def _safe(fn, *args, default):
    try:
        return fn(*args) or default
    except Exception:  # noqa: BLE001 - an offline provider or locked DB just leaves symbols missing
        return default


HISTORY_WORKERS = 8


def _history_closes(symbols: list[str], day: date, closes: Callable) -> dict[str, float]:
    """{symbol: close on or before ``day``} from daily history, one provider call per symbol run concurrently.
    Serially, a non-YTD Time scope (every held and sold symbol, ~2 s each) ran past the page's 60 s timeout."""
    if not symbols:
        return {}

    def one(sym: str) -> float | None:
        history = _safe(closes, sym, day - timedelta(days=10), day + timedelta(days=1), default={})
        on_or_before = sorted((d, px) for d, px in history.items() if d <= day.isoformat() and px and float(px) > 0)
        return float(on_or_before[-1][1]) if on_or_before else None

    with ThreadPoolExecutor(max_workers=min(HISTORY_WORKERS, len(symbols))) as ex:
        return {sym: px for sym, px in zip(symbols, ex.map(one, symbols)) if px is not None}


def _between_sessions(d: date) -> tuple[str, str]:
    """(after, before) UTC bounds in which a stored snapshot equals ``d``'s closing price."""
    return _sql_utc(session_close_utc(d)), _sql_utc(session_open_utc(next_trading_day_after(d)))


def baseline_date(year: int) -> date:
    """Start Value date for ``year``: the prior year's last trading day."""
    return last_trading_day_on_or_before(date(year - 1, 12, 31))


def start_day_for(scope_from: Any, today: date) -> date:
    """Start Value date for the page's Time scope: the close before its first day (so YTD, from 1/1, is the
    12/31 close). A missing, unreadable or not-yet-past first day means year to date."""
    try:
        first = date.fromisoformat(str(scope_from or "").strip()[:10])
    except ValueError:
        return baseline_date(today.year)
    if first >= today:
        return baseline_date(today.year)
    return last_trading_day_on_or_before(first - timedelta(days=1))


def scope_prices(symbols: Iterable[str], day: date, *, closes_on_day: Callable) -> dict[str, Any]:
    """``baseline_prices``' shape for any other start day, from that day's closes (kept in memory)."""
    wanted = sorted({str(s).strip().upper() for s in symbols if str(s).strip()})
    found = _safe(closes_on_day, wanted, day, default={})
    prices = {s: {"price": float(found[s]), "source": "close"} for s in wanted if found.get(s)}
    return {"baseline_date": day.isoformat(), "prices": prices, "missing": [s for s in wanted if s not in prices]}


def baseline_prices(symbols: Iterable[str], year: int, data_dir: str | Path, *,
                    snapshots: Callable = _default_snapshots, closes: Callable = _default_closes) -> dict[str, Any]:
    """Closing prices on ``baseline_date(year)``.

    Order per symbol: the on-disk cache (``baseline_prices_<year>.json``, kept for good), a stored
    price snapshot taken between that close and the next open, then Yahoo daily history. Symbols
    found nowhere are listed in ``missing`` and retried on the next call. Never raises.
    """
    day = baseline_date(year)
    path = Path(data_dir) / f"baseline_prices_{year}.json"
    cached: dict[str, dict[str, Any]] = {}
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved.get("baseline_date") == day.isoformat():
            cached = {k: v for k, v in (saved.get("prices") or {}).items() if isinstance(v, dict) and v.get("price")}
    except (OSError, ValueError, AttributeError):
        cached = {}

    wanted = sorted({str(s).strip().upper() for s in symbols if str(s).strip()})
    prices = {s: cached[s] for s in wanted if s in cached}
    if "CASH" in wanted:
        prices["CASH"] = {"price": 1.0, "source": "cash"}
    todo = [s for s in wanted if s not in prices]
    found_new = False

    if todo:
        after, before = _between_sessions(day)
        for sym, px in _safe(snapshots, todo, after, before, default={}).items():
            sym = str(sym).upper()
            if sym in todo and px and float(px) > 0:
                prices[sym] = {"price": float(px), "source": "price_snapshot"}
                found_new = True
        for sym, px in _history_closes([s for s in todo if s not in prices], day, closes).items():
            prices[sym] = {"price": px, "source": "yahoo_history"}
            found_new = True

    if found_new:
        keep = {**cached, **{k: v for k, v in prices.items() if k != "CASH"}}
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"baseline_date": day.isoformat(), "prices": keep}, indent=1, sort_keys=True), encoding="utf-8")
            tmp.replace(path)
        except OSError:
            pass  # a read-only data dir only costs a refetch next time

    return {"baseline_date": day.isoformat(), "prices": prices, "missing": [s for s in wanted if s not in prices]}


def previous_closes(symbols: Iterable[str], today: date, *, snapshots: Callable = _default_snapshots) -> dict[str, float]:
    """Previous-session closes from stored snapshots, for symbols whose live quote came without
    one (every provider but Yahoo). Empty when no snapshot fell between that close and today's open."""
    wanted = sorted({str(s).strip().upper() for s in symbols if str(s).strip()})
    if not wanted:
        return {}
    # The latest session's previous close: on a weekend, Friday's price compares with Thursday's
    # close, as Yahoo's previousClose does.
    prior = previous_trading_day(last_trading_day_on_or_before(today))
    after, before = _between_sessions(prior)
    found = _safe(snapshots, wanted, after, before, default={})
    return {str(k).upper(): float(v) for k, v in found.items() if v and float(v) > 0}


_CLOSES_ON: dict[tuple[str, str], tuple[float, float | None]] = {}
CLOSES_MISS_RETRY_SECONDS = 600


def closes_on(symbols: Iterable[str], day: date, *, snapshots: Callable = _default_snapshots,
              closes: Callable = _default_closes, clock: Callable = time.monotonic) -> dict[str, float]:
    """Closing prices on trading day ``day`` (an imported balance's own date): a stored snapshot taken
    between that close and the next open, else daily history. Kept in memory; a miss is retried after
    ``CLOSES_MISS_RETRY_SECONDS`` so the 60 s poll doesn't refetch it."""
    wanted = sorted({str(s).strip().upper() for s in symbols if str(s).strip()} - {""})
    key_day, now = day.isoformat(), clock()
    out: dict[str, float] = {}
    todo = []
    for sym in wanted:
        hit = _CLOSES_ON.get((sym, key_day))
        if hit and (hit[1] is not None or now - hit[0] < CLOSES_MISS_RETRY_SECONDS):
            if hit[1] is not None:
                out[sym] = hit[1]
        else:
            todo.append(sym)
    if todo:
        after, before = _between_sessions(day)
        found = {str(k).upper(): float(v) for k, v in _safe(snapshots, todo, after, before, default={}).items() if v and float(v) > 0}
        found.update(_history_closes([t for t in todo if t not in found], day, closes))
        for sym in todo:
            _CLOSES_ON[(sym, key_day)] = (now, found.get(sym))
        out.update(found)
    return out


def imported_balance_days(monarch: dict | None, today: date) -> list[date]:
    """Trading days whose closes the reconciliation needs: an imported liquid balance older than the
    previous session, which today's day move can't back out."""
    prior = previous_trading_day(last_trading_day_on_or_before(today))
    out = set()
    for r in (monarch or {}).get("by_account") or []:
        if str(r.get("type") or "") in MONARCH_LIQUID_TYPES and r.get("as_of"):
            d = last_trading_day_on_or_before(date.fromisoformat(str(r["as_of"])))
            if d < prior:
                out.add(d)
    return sorted(out)


# ---- valuation, grouping, returns, tax, roll-up (pure: every input is passed in) ----

KIND_ORDER = ("Equity", "Fixed Income", "Real Estate", "Commodities", "Alternatives", "Cash")
MONARCH_LIQUID_TYPES = frozenset({"Retirement", "Investment", "HSA"})
MONARCH_DEBT_TYPES = frozenset({"Loan", "Credit card"})
RECONCILE_FLAG_PCT = 0.01
RECONCILE_ACCOUNT_FLAG_USD = 100.0
RECONCILE_MATCH_PCT = 0.05
ANNUALIZE_MIN_DAYS = 90


def _num(value: Any) -> float:
    try:
        return float(str(value).replace("$", "").replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


def account_tax_type(account: str) -> str:
    """pre_tax / roth / taxable / hsa / cash / tax_free / unknown, from the plan's account naming."""
    from src.core import ACCOUNT_TYPES, _infer_type
    try:
        return ACCOUNT_TYPES[_infer_type(account)]["tax"]
    except (ValueError, KeyError):
        return "unknown"


def _ratio(numerator: float | None, denominator: float | None) -> float | None:
    return None if numerator is None or not denominator else numerator / denominator


def _annualized(return_pct: float | None, days: int) -> float | None:
    if return_pct is None or days < ANNUALIZE_MIN_DAYS or return_pct <= -1:
        return None
    return (1 + return_pct) ** (365 / days) - 1


def _positions(lots, quotes, baseline, security_master, baseline_day: date, today: date):
    """One valued row per lot in a liquid (non-checking) account, plus the symbols priced from a fallback.

    Modified Dietz over the lots: a lot held at the baseline contributes its baseline value to
    ``start``; one bought since is ``new_money`` (shares x purchase price) on its purchase date,
    time-weighted into ``weighted``; a reinvested dividend is neither, so all of it is gain."""
    base_prices = {k: _num(v.get("price")) for k, v in (baseline.get("prices") or {}).items()}
    period = (today - baseline_day).days or 1
    out, stale = [], set()
    for lot in lots:
        account = str(lot.get("account") or "").strip()
        symbol = str(lot.get("symbol") or lot.get("ticker") or "").strip().upper()
        shares = _num(lot.get("shares"))
        tax = account_tax_type(account)
        if not symbol or not shares or tax == "cash":
            continue
        purchase_price = _num(lot.get("purchase_price"))
        try:
            bought = date.fromisoformat(str(lot.get("purchase_date") or "").strip())
        except ValueError:
            bought = None
        held_at_baseline = bought is None or bought <= baseline_day
        if _is_cash_symbol(symbol):
            price, previous, base = 1.0, 1.0, 1.0
        else:
            quote = quotes.get(symbol) or {}
            price, previous = quote.get("price"), quote.get("previous_close")
            base = base_prices.get(symbol) or 0.0
            if not price:
                stale.add(symbol)
                price, previous = (base or purchase_price), None
            elif quote.get("stale"):
                stale.add(symbol)
        reinvested = str(lot.get("lot_type") or "").strip().lower().startswith("reinvest") and not held_at_baseline
        start = new_money = weighted = 0.0
        if held_at_baseline:
            start = shares * (base or purchase_price or price)
        elif not reinvested:
            new_money = shares * (purchase_price or base or price)
            weighted = new_money * max(0, (today - bought).days) / period
        asset_class, subclass = classify_symbol(symbol, security_master)
        out.append({
            "account": account, "symbol": symbol, "tax": tax, "asset_class": asset_class, "subclass": subclass,
            "current": shares * price, "start": start, "new_money": new_money, "weighted": weighted,
            "basis": shares * purchase_price if purchase_price else shares * price,
            "day": (shares * (price - previous)) if previous else None,
            "unclassified": asset_class == "Other",
            "title": str((security_master.get(symbol) or {}).get("notes") or "").strip(),
            "purchase_date": bought.isoformat() if bought else None, "shares": shares,
            "purchase_price": purchase_price, "reinvested": reinvested,
        })
    return out, sorted(stale)


def apply_start_cash(positions: list[dict], start_cash: dict[str, float] | None, baseline_day: date, today: date,
                     *, estimated: bool = False) -> list[dict]:
    """Give each account's cash the balance it held at the start of the year.

    An account's cash is one CASH lot dated when its balance was last read, which is after the start day, so it
    arrives as money added since then (Start $0). ``start_cash`` ({account: cash at the start}, the Planner's
    "Prior Year End Cash" on Accounts & Sources) moves that amount from "bought/sold since" into Start on the
    account's first cash row: Start + S, Bought/sold - S, the same gain. The time-weighted base follows it: that
    much money was there all period, not only since the lot's date, so Modified Dietz sees the true base.
    An account holding no cash lot now gets a $0 Cash row to carry its start figure. ``estimated`` marks the amount
    as derived from Monarch balances rather than read from the Planner: the row's ``start_estimate`` carries it."""
    period = (today - baseline_day).days or 1
    for account, amount in (start_cash or {}).items():
        if not amount:
            continue
        rows = [p for p in positions if p["account"] == account and _is_cash_symbol(p["symbol"]) and not p.get("sold")]
        if not rows:
            row = {"account": account, "symbol": "CASH", "tax": account_tax_type(account), "asset_class": "Cash",
                   "subclass": None, "current": 0.0, "start": 0.0, "new_money": 0.0, "weighted": 0.0, "basis": 0.0,
                   "day": None, "unclassified": False, "title": "", "purchase_date": None, "shares": 0.0,
                   "purchase_price": None, "reinvested": False}
            positions.append(row)
        else:
            row = rows[0]
        try:
            since = (today - date.fromisoformat(str(row.get("purchase_date") or ""))).days
        except ValueError:
            since = period
        row["start"] += amount
        if estimated:
            row["start_estimate"] = row.get("start_estimate", 0.0) + amount
        row["new_money"] -= amount
        row["weighted"] -= amount * max(0, min(since, period)) / period
    return positions


def monarch_balance_history(db_path: str | Path, accounts) -> dict[str, dict[str, list[tuple[str, float]]]]:
    """{holdings account: {Monarch account name: [(day, balance), ...] oldest first}} for the liquid Monarch accounts
    mapped to a holdings account (``mapped_investment_account``, the same match the reconcile card uses). Feeds
    ``derived_start_cash``. Empty when the balance store is missing or unreadable: no estimate is then made."""
    from . import account_registry, balance_series

    mapping: dict[str, str] = {}
    for a in accounts or []:
        name, target = str(a.get("account") or "").strip(), str(a.get("mapped_investment_account") or "").strip()
        if name and target:
            mapping.setdefault(name, target)
    try:
        registry = {a["account_key"]: a for a in account_registry.list_accounts(db_path)}
        rows = balance_series.load_rows(db_path)
    except Exception:  # noqa: BLE001 - no store yet, or locked: the Cash Start simply stays $0
        return {}
    wanted = {k: (str(a["display_name"]).strip(), mapping[str(a["display_name"]).strip()]) for k, a in registry.items()
              if str(a.get("type") or "") in MONARCH_LIQUID_TYPES and str(a["display_name"]).strip() in mapping}
    out: dict[str, dict[str, list[tuple[str, float]]]] = {}
    for day, key, balance in sorted(rows):
        if key in wanted:
            name, target = wanted[key]
            out.setdefault(target, {}).setdefault(name, []).append((day, float(balance)))
    return out


def derived_start_cash(history: dict[str, dict[str, list[tuple[str, float]]]] | None, rows: list[dict],
                       start_day: date, cash_start: dict[str, float] | None = None) -> dict[str, float]:
    """{holdings account: estimated cash at ``start_day``} where the Planner gives no figure (any Time scope but YTD).

    Cash then = the Monarch accounts' total on that day (each one's nearest balance on or before it) minus the Start
    value of the account's non-cash lots (``rows``: the held lots and the sold-lot rows), clamped at 0. Anything the
    holdings or the sales ledger miss therefore lands in this cash, which is why the page calls it an estimate.
    An account with no Monarch account mapped, or any mapped account with no balance that early, is left out
    (Start stays $0), and so is one whose cash lot already carries a Start at least as large (``cash_start``)."""
    out: dict[str, float] = {}
    cutoff = start_day.isoformat()
    for account, monarch in (history or {}).items():
        total = 0.0
        for series in monarch.values():
            before = [b for d, b in series if d <= cutoff]
            if not before:
                break
            total += before[-1]
        else:
            held = sum(r["start"] for r in rows if r["account"] == account and not _is_cash_symbol(r["symbol"]))
            amount = max(0.0, total - held) - (cash_start or {}).get(account, 0.0)
            if amount > 0:
                out[account] = amount
    return out


def sold_lot_rows(sales, baseline, security_master, baseline_day: date, today: date, cash_start: dict[str, float] | None = None):
    """Rows for confirmed ledger sales inside the window, plus how many sales they came from.

    A sale is a swap inside its account (proceeds stay in brokerage cash), so it is not money leaving the
    household. For the sold lot's group the proceeds are a withdrawal, time-weighted by the days left after
    the sale; the same amount at the same weight goes in to a Cash row of the same account, so the total
    is untouched and the groups still add up. Both are carried as signed ``new_money``/``weighted`` so the
    page's existing formulas (gain = current - start - new money) need no change.

    The holdings table already holds the proceeds as cash, and a cash lot never has a gain of its own. Where
    that cash is a balance dated before the baseline, ``_positions`` counts it all as ``start``, including the
    proceeds: the Cash row then takes the proceeds back out of ``start`` (``cash_start`` is each account's
    baseline-held cash, used up as sales are taken in date order). A cash lot dated inside the window already
    counts them as new money, so nothing is taken out. The Cash row's gain is zero either way.

    * held at the baseline, sold since: ``start`` = shares x baseline close, ``current`` = 0;
    * bought since the baseline, sold since: also ``new_money`` = shares x purchase price on its purchase date;
    * sold on or before the baseline day, or after today: no row.

    ``proceeds`` is net of fees (ledger decision). The ledger carries no lot type, so a reinvested lot sold in
    the window counts its purchase as new money. Pure: no I/O."""
    base_prices = {k: _num(v.get("price")) for k, v in (baseline.get("prices") or {}).items()}
    period = (today - baseline_day).days or 1
    out, sale_count = [], 0
    cash_start = dict(cash_start or {})
    for sale in sorted(sales, key=lambda x: (str(x.get("sale_date") or ""), x.get("sale_id") or 0)):
        account = str(sale.get("account") or "").strip()
        symbol = str(sale.get("symbol") or "").strip().upper()
        shares, proceeds = _num(sale.get("shares")), _num(sale.get("proceeds"))
        try:
            sold = date.fromisoformat(str(sale.get("sale_date") or "").strip())
        except ValueError:
            continue
        tax = account_tax_type(account)
        if not symbol or not shares or tax == "cash" or not baseline_day < sold <= today:
            continue
        try:
            bought = date.fromisoformat(str(sale.get("purchase_date") or "").strip())
        except ValueError:
            bought = None
        cost_each = _num(sale.get("basis")) / shares if _num(sale.get("basis")) else 0.0
        start = new_money = weighted = 0.0
        if bought is None or bought <= baseline_day:
            base = 1.0 if _is_cash_symbol(symbol) else base_prices.get(symbol) or 0.0
            start = shares * (base or cost_each or proceeds / shares)
        else:
            new_money = shares * (cost_each or proceeds / shares)
            weighted = new_money * max(0, (today - min(bought, sold)).days) / period
        out_weighted = proceeds * (today - sold).days / period
        swap = min(max(proceeds, 0.0), cash_start.get(account, 0.0))
        cash_start[account] = cash_start.get(account, 0.0) - swap
        asset_class, subclass = classify_symbol(symbol, security_master)
        common = {"account": account, "tax": tax, "basis": 0.0, "day": None, "unclassified": False, "reinvested": False,
                  "current": 0.0, "shares": 0.0, "purchase_price": None, "sold": True}
        # No baseline-held cash to take the proceeds out of (the account's cash lot is dated inside the window and
        # already counts them): a Cash row would be exactly $0 in every column, so none is made and its weight stays
        # on the sold row. The two rows' weights summed to the same figure, so the totals do not move.
        no_cash_row = swap <= 0
        out.append({**common, "symbol": symbol, "asset_class": asset_class, "subclass": subclass, "start": start,
                    "new_money": new_money - proceeds, "weighted": weighted if no_cash_row else weighted - out_weighted,
                    "money_out": proceeds,
                    "title": str((security_master.get(symbol) or {}).get("notes") or "").strip(),
                    "purchase_date": bought.isoformat() if bought else None})
        sale_count += 1
        if no_cash_row:
            continue
        out.append({**common, "symbol": "CASH", "asset_class": "Cash", "subclass": None, "start": -swap,
                    "new_money": swap, "weighted": out_weighted, "money_out": 0.0, "title": "",
                    "purchase_date": sold.isoformat()})
    return out, sale_count


def _summarize(name: str, members: list[dict], total_current: float, total_gain: float, days: int) -> dict:
    current = sum(m["current"] for m in members)
    start = sum(m["start"] for m in members)
    new_money = sum(m["new_money"] for m in members)
    known = [m["day"] for m in members if m["day"] is not None]
    day = sum(known) if known else None
    gain = current - start - new_money
    ret = _ratio(gain, start + sum(m["weighted"] for m in members))
    row = {"name": name, "start": round(start, 2), "new_money": round(new_money, 2), "current": round(current, 2),
           "share": _ratio(current, total_current),
           "day": None if day is None else round(day, 2), "day_pct": None if day is None else _ratio(day, current - day),
           "market_gain": round(gain, 2), "return_pct": ret, "share_of_gain": _ratio(gain, total_gain),
           "annualized_pct": _annualized(ret, days)}
    return row


def _position_rows(positions: list[dict]) -> list[dict]:
    """One row per lot for the page's Group By: everything it needs to total any grouping itself with the
    same formulas as ``_summarize`` (gain = current - start - new money; return over start + weighted new
    money; share and share of gain over the totals). Full precision, so a regrouped total matches the
    server's own groups; the page rounds for display. ``day`` is null when the lot has no previous close."""
    return [{"account": p["account"], "symbol": p["symbol"], "title": p["title"], "asset_class": p["asset_class"],
             "subclass": p["subclass"], "purchase_date": p["purchase_date"], "shares": p["shares"],
             "purchase_price": p["purchase_price"], "reinvested": p["reinvested"],
             "start": p["start"], "new_money": p["new_money"], "weighted": p["weighted"],
             "current": p["current"], "day": p["day"], "sold": bool(p.get("sold")),
             "start_estimate": p.get("start_estimate", 0.0)} for p in positions]


def _checking_net_flows(accounts, flows_daily, liquid_accounts: set[str], baseline_day: date, today: date) -> float | None:
    """Net contributions through checking since the baseline (from_checking - to_checking) for the
    investment accounts mapped to liquid holdings accounts; None when no account is mapped.

    Shown for information only: the 12/31 statement balances plus these flows cannot give the
    return, because money also moves straight between accounts (an IRA rolled into an annuity,
    a Roth conversion) without passing through checking."""
    mapped = [str(a.get("account") or "") for a in accounts if str(a.get("role") or "") == "Investment"
              and str(a.get("mapped_investment_account") or "") in liquid_accounts]
    if not mapped:
        return None
    net = 0.0
    for name in mapped:
        for day_text, cell in (flows_daily.get(name) or {}).items():
            try:
                d = date.fromisoformat(day_text)
            except ValueError:
                continue
            if baseline_day < d <= today:
                net += _num(cell.get("from_checking")) - _num(cell.get("to_checking"))
    return net


def _outside_range(value: float, a: float, b: float) -> float:
    """How far ``value`` is from the closed range between ``a`` and ``b`` (0 inside it)."""
    lo, hi = min(a, b), max(a, b)
    return 0.0 if lo <= value <= hi else min(abs(value - lo), abs(value - hi))


def _hints(members: list[dict], value_then, delta: float, as_of: str | None, stale: set[str],
           sale_items: list[tuple[dict, bool]] | None = None) -> list[dict]:
    """Why a flagged account may disagree with Monarch, in the design's order (4.1): lots bought after
    Monarch's balance date, symbols priced from a fallback, one lot (else one symbol's total) worth
    within 5% of the gap, and which side is higher."""
    hints: list[dict] = []
    later = [m for m in members if as_of and m["purchase_date"] and m["purchase_date"] > as_of]
    if later:
        hints.append({"kind": "after_balance_date", "count": len(later), "value": round(sum(value_then(m) for m in later), 2)})
    old = sorted({m["symbol"] for m in members if m["symbol"] in stale})
    if old:
        hints.append({"kind": "stale_prices", "symbols": old})
    gap = abs(delta)

    def closest(candidates):
        near = [c for c in candidates if abs(c["value"] - gap) <= RECONCILE_MATCH_PCT * gap]
        return min(near, key=lambda c: abs(c["value"] - gap)) if near else None

    match = closest([{"symbol": m["symbol"], "shares": m["shares"], "purchase_date": m["purchase_date"],
                      "value": value_then(m)} for m in members])
    if match is None:
        by_symbol: dict[str, list[dict]] = {}
        for m in members:
            by_symbol.setdefault(m["symbol"], []).append(m)
        match = closest([{"symbol": s, "shares": sum(m["shares"] for m in ms), "purchase_date": None,
                          "value": sum(value_then(m) for m in ms)} for s, ms in sorted(by_symbol.items())])
    if match is not None:
        hints.append({"kind": "matches_position", **match, "value": round(match["value"], 2)})
    hints.extend(_sale_hints(members, gap, as_of, sale_items or []))
    hints.append({"kind": "direction", "higher": "holdings" if delta > 0 else "monarch"})
    return hints


def _sale_hints(members: list[dict], gap: float, as_of: str | None, items: list[tuple[dict, bool]]) -> list[dict]:
    """Sales ledger plan section 11. ``unmatched_sale``: the gap is within 5% of a waiting (or ledger) sale dated
    after the imported balance. ``sale_not_in_holdings``: a ledger sale of a whole lot that holdings still list
    (a stale holdings file). ``items`` are (sale, confirmed) already limited to this account."""
    hints: list[dict] = []
    for sale, confirmed in items:
        amount = abs(_num(sale.get("proceeds") if confirmed else (sale.get("amount") if sale.get("amount") is not None
                                                                   else _num(sale.get("shares")) * _num(sale.get("price")))))
        if as_of and str(sale["sale_date"]) <= as_of or not amount or abs(gap - amount) > RECONCILE_MATCH_PCT * amount:
            continue
        hints.append({"kind": "unmatched_sale", "symbol": str(sale.get("symbol") or "").upper(), "sale_date": sale["sale_date"],
                      "shares": sale.get("shares"), "confirmed": confirmed})
        break
    for sale, confirmed in items:
        if not confirmed:
            continue
        symbol, shares = str(sale.get("symbol") or "").upper(), _num(sale.get("shares"))
        if any(m["symbol"] == symbol and m["purchase_date"] == sale.get("purchase_date") and abs(m["shares"] - shares) < 1e-6 for m in members):
            hints.append({"kind": "sale_not_in_holdings", "symbol": symbol, "sale_date": sale["sale_date"]})
            break
    return hints


def _items_for(holdings_account: str, monarch_names: list[str], sales: list[dict], waiting: list[dict]) -> list[tuple[dict, bool]]:
    """The ledger's confirmed sales and the unmatched queue that belong to one reconciled account: a candidate
    names a holdings account or the Monarch account it came from."""
    names = {holdings_account.strip().casefold(), *(n.strip().casefold() for n in monarch_names)}
    mine = lambda x: str(x.get("account") or "").strip().casefold() in names
    return [(c, False) for c in waiting if mine(c)] + [(x, True) for x in sales if mine(x)]


def _reconcile_accounts(positions: list[dict], stale: list[str], accounts, monarch: dict | None,
                        back_off: bool, today: date, closes_by_day: dict[str, dict[str, float]] | None = None,
                        sales: list[dict] | None = None, waiting: list[dict] | None = None) -> dict[str, Any]:
    """Holdings vs. Monarch account by account (design 4.1), through each Monarch account's
    ``mapped_investment_account``. Only Monarch liquid-type accounts take part. Each holdings value
    is backed off by its lots' day moves when Monarch is from an earlier day (the total's rule), so
    the account rows plus the unmapped holdings foot to the total's holdings value."""
    def value_then(p: dict) -> float:
        return p["current"] - ((p["day"] or 0.0) if back_off else 0.0)

    mapping: dict[str, str] = {}
    for a in accounts or []:
        name, target = str(a.get("account") or "").strip(), str(a.get("mapped_investment_account") or "").strip()
        if name and target:
            mapping.setdefault(name, target)
    by_holdings: dict[str, list[dict]] = {}
    for p in positions:
        by_holdings.setdefault(p["account"], []).append(p)

    matched: dict[str, list[tuple[str, float]]] = {}
    unmapped_monarch = []
    for r in (monarch or {}).get("by_account") or []:
        if str(r.get("type") or "") not in MONARCH_LIQUID_TYPES:
            continue
        name, value = str(r.get("account") or "").strip(), _num(r.get("value"))
        if name in mapping:
            matched.setdefault(mapping[name], []).append((name, value, str(r.get("as_of") or "") or None))
        else:
            unmapped_monarch.append({"name": name, "value": round(value, 2)})

    as_of, stale_set = (monarch or {}).get("latest_date"), set(stale)
    session = last_trading_day_on_or_before(today)
    prior = previous_trading_day(session)
    closes_by_day = closes_by_day or {}

    def valuer(balance_day: str | None):
        """Value each lot at the close of the imported balance's own day, so a balance that synced
        late compares like with like. Returns (value function, symbols with no close that day)."""
        if not balance_day:
            return value_then, set()
        d = last_trading_day_on_or_before(date.fromisoformat(balance_day))
        if d >= session:
            return (lambda p: p["current"]), set()
        if d == prior:
            return (lambda p: p["current"] - (p["day"] or 0.0)), set()
        closes = closes_by_day.get(d.isoformat()) or {}
        missing: set[str] = set()

        def at_close(p: dict) -> float:
            if _is_cash_symbol(p["symbol"]):
                return p["current"]
            px = closes.get(p["symbol"])
            if not px:
                missing.add(p["symbol"])
                return p["current"] - (p["day"] or 0.0)
            return p["shares"] * px
        return at_close, missing

    rows, footing = [], 0.0
    for holdings_account, names in matched.items():
        members = by_holdings.get(holdings_account, [])   # empty when every lot was sold: holdings 0
        dates = [d for _, _, d in names if d]
        balance_day = min(dates) if dates else as_of     # several imported accounts: the oldest balance
        value_at, missing = valuer(balance_day)
        held = sum(value_at(m) for m in members)
        monarch_value = sum(v for _, v, _ in names)
        delta = held - monarch_value
        delta_pct = _ratio(delta, monarch_value)
        # Both over 1% and over $100; with no Monarch balance to divide by, the $ test alone decides.
        flag = abs(delta) > RECONCILE_ACCOUNT_FLAG_USD and (delta_pct is None or abs(delta_pct) > RECONCILE_FLAG_PCT)
        # A balance dated today may have synced before the open, midday or after the close, so it can sit anywhere
        # between yesterday's close value and the live value. Inside that range (give or take the usual 1% / $100),
        # and with a real market move, the gap is volatility, not a missing trade or transfer.
        volatile = False
        if flag and last_trading_day_on_or_before(date.fromisoformat(balance_day or today.isoformat())) >= session:
            prior_value = sum(m["current"] - (m["day"] or 0.0) for m in members)
            move = _ratio(held - prior_value, prior_value)
            miss = _outside_range(monarch_value, held, prior_value)
            if (move is not None and abs(move) > RECONCILE_FLAG_PCT
                    and not (miss > RECONCILE_ACCOUNT_FLAG_USD and (not monarch_value or miss / abs(monarch_value) > RECONCILE_FLAG_PCT))):
                flag, volatile = False, True
        footing += held
        rows.append({"holdings_account": holdings_account, "monarch_accounts": [n for n, _, _ in names],
                     "holdings_value": round(held, 2), "monarch_value": round(monarch_value, 2),
                     "delta": round(delta, 2), "delta_pct": delta_pct, "flag": flag, "volatile": volatile,
                     # More than a session old: the row says when it last synced (fresh rows say nothing).
                     "balance_as_of": balance_day,
                     "balance_stale": bool(balance_day) and balance_day < prior.isoformat(),
                     "hints": _hints(members, value_at, delta, balance_day, stale_set | missing,
                                     _items_for(holdings_account, [n for n, _, _ in names], sales or [], waiting or [])) if flag else []})
    rows.sort(key=lambda r: (-abs(r["delta"]), r["holdings_account"]))   # largest gap first

    unmapped_holdings = []
    for account, members in by_holdings.items():
        if account not in matched:
            held = sum(value_then(m) for m in members)
            footing += held
            unmapped_holdings.append({"account": account, "value": round(held, 2)})
    unmapped_holdings.sort(key=lambda r: (-r["value"], r["account"]))
    unmapped_monarch.sort(key=lambda r: (-r["value"], r["name"]))
    return {"accounts": rows, "unmapped_monarch": unmapped_monarch, "unmapped_holdings": unmapped_holdings,
            "footing": round(footing, 2),
            "monarch_stale": bool(as_of) and as_of < previous_trading_day(today).isoformat()}


TAX_TREATMENTS = frozenset({"pre_tax", "after_tax", "none"})


def _by_name(mapping: dict[str, Any] | None, name: str) -> Any:
    """``mapping[name]``, matching the account name ignoring case."""
    if not mapping:
        return None
    if name in mapping:
        return mapping[name]
    folded = name.casefold()
    return next((v for k, v in mapping.items() if str(k).casefold() == folded), None)


def non_liquid_tax_treatment(name: str, kind: str, overrides: dict[str, str] | None = None) -> str:
    """How a non-liquid row is taxed when paid out.

    pre_tax: the whole value is ordinary income (the pension, and the joint annuities, bought
    with IRA money). after_tax: only growth above the after-tax premium is (the single-life
    annuities). none: everything else. ``overrides`` (settings, by exact account name) win."""
    chosen = _by_name(overrides, name)
    if chosen in TAX_TREATMENTS:
        return chosen
    if kind != "Annuity/Pension":
        return "none"
    lowered = name.lower()
    return "pre_tax" if "pension" in lowered or "joint" in lowered else "after_tax"


def note_interest_to_come(name: str, note_items: list[dict] | None, today: date) -> tuple[str, float] | None:
    """(Planner note name, interest still to be paid) for a non-liquid row that is one of the Planner's
    Note Receivable items, matched when the row's name starts with the note's name ("Quillfeather Note Jan 2026"
    is "Quillfeather Note"). The imported balance is the remaining payments, so only their interest is income;
    principal comes back untaxed. Payments are annual and early in the year, so this year's is counted as paid."""
    folded = name.casefold()
    for note in note_items or []:
        note_name = str(note.get("name") or "").strip()
        if note_name and folded.startswith(note_name.casefold()):
            interest = sum(_num(v) for y, v in (note.get("interest_by_year") or {}).items() if int(y) > today.year)
            return note_name, interest
    return None


GAIN_TREATMENTS = ("gains", "collectible_gains")


def other_asset_for(name: str, links: dict[str, str] | None, items: list[dict] | None) -> dict | None:
    """The Planner Other Asset item behind a non-liquid row: the one the reconcile page linked it to
    (``links`` = {imported account name: "Other Asset N"}), else the one whose name the row's name starts with."""
    items = items or []
    sub = _by_name(links, name)
    if sub:
        hit = next((i for i in items if str(i.get("section", "")).casefold() == str(sub).casefold()), None)
        if hit:
            return hit
    folded = name.casefold()
    named = [i for i in items if str(i.get("name") or "").strip() and folded.startswith(str(i["name"]).strip().casefold())]
    return max(named, key=lambda i: len(str(i["name"]))) if named else None


def alternative_gain(row_value: float, item: dict, today: date) -> dict[str, Any]:
    """Unrealized gain on a linked Other Asset at today's value, and how it would be taxed if sold today:
    kind ``ltcg`` (held over a year), ``collectible`` (art/collectibles held over a year, capped at 28%) or
    ``ordinary`` (held a year or less). A blank basis taxes the whole value; a blank purchase date counts as
    long-term. Both are reported so the page can say so."""
    from src import other_asset_tax

    purchased = other_asset_tax.parse_date(item.get("purchase_date", ""))
    long_term = other_asset_tax.is_long_term(purchased, today)
    basis = max(0.0, _num(item.get("basis")))
    gain = max(0.0, row_value - basis)
    kind = "ordinary" if not long_term else ("collectible" if item.get("tax_treatment") == "collectible_gains" else "ltcg")
    return {"item": item.get("name", ""), "gain": round(gain, 2), "basis": round(basis, 2), "kind": kind,
            "long_term": long_term, "basis_missing": not item.get("basis_entered"), "purchase_missing": purchased is None}


def _collectible_rate(ordinary_rate: float, ltcg_rate: float) -> float:
    """A collectible's long-term gain is taxed at ordinary rates but never above 28%; never below regular LTCG."""
    from src.other_asset_tax import COLLECTIBLE_LTCG_CAP

    return max(ltcg_rate, min(ordinary_rate, COLLECTIBLE_LTCG_CAP))


def _alternatives_tax(gain: dict[str, float], ordinary_rate: float, ltcg_rate: float) -> float:
    """Tax on the alternatives' long-term gains (regular and collectible). Short-term gains are ordinary income
    and taxed with the ordinary total, not here."""
    return gain["ltcg"] * ltcg_rate + gain["collectible"] * _collectible_rate(ordinary_rate, ltcg_rate)


def _monarch_sections(monarch: dict | None, tax_overrides: dict[str, str] | None = None) -> dict[str, Any]:
    """Non-liquid assets, checking and debt from the latest Monarch balances (by account type)."""
    rows = (monarch or {}).get("by_account") or []
    as_of = (monarch or {}).get("latest_date")
    non_liquid, debt, checking, liquid_total = [], [], [], 0.0
    for r in rows:
        kind, name, value = str(r.get("type") or ""), str(r.get("account") or ""), _num(r.get("value"))
        if kind in MONARCH_LIQUID_TYPES:
            liquid_total += value
        elif kind == "Annuity/Pension":
            # source "plan": valued at the plan's PV (plan_annuity_values), not the Monarch balance.
            non_liquid.append({"name": name, "kind": "Fixed Income", "value": value, "type": kind,
                               **({"source": "plan"} if r.get("source") == "plan" else {})})
        elif kind == "Real estate":
            non_liquid.append({"name": name, "kind": "Real Estate", "value": value, "type": kind})
        elif kind == "Other":
            # A note or loan receivable is fixed income; startup equity, vehicles, art are alternatives.
            fixed = any(w in name.lower() for w in ("note", "loan", "bond"))
            non_liquid.append({"name": name, "kind": "Fixed Income" if fixed else "Alternatives", "value": value, "type": kind})
        elif kind in MONARCH_DEBT_TYPES and value:
            debt.append({"name": name, "value": -value, "type": kind})
        elif kind == "Cash" and value > 0:
            checking.append({"name": name, "value": value})
    for r in non_liquid:
        r["tax_treatment"] = non_liquid_tax_treatment(r["name"], r["type"], tax_overrides)
    non_liquid.sort(key=lambda r: -r["value"])
    debt.sort(key=lambda r: -r["value"])
    total_nl = sum(r["value"] for r in non_liquid)
    for r in non_liquid:
        r["share"] = _ratio(r["value"], total_nl)
    return {"as_of": as_of, "liquid_total": liquid_total if monarch else None,
            "non_liquid": {"rows": non_liquid, "total": total_nl, "as_of": as_of},
            "debt": {"rows": debt, "total": sum(r["value"] for r in debt), "as_of": as_of},
            "checking": {"rows": checking, "total": sum(r["value"] for r in checking), "as_of": as_of}}


def _planner_tax(cfg: dict, today: date, ordinary: float, positions: list[dict], tax_rates: dict) -> dict[str, Any] | None:
    """The Retirement Planner's own after-tax method (``src.after_tax``) applied to today's balances, so this
    page and the Planner's reports estimate tax the same way: the heirs' 10-year bracket rate on pre-tax money,
    LTCG + NIIT + state on taxable-account gains (basis from the lots, no step-up: both owners are alive today)
    and the HSA cliff. Rates set in ``live_snapshot_settings.json`` still win. None when the Planner cannot
    price it (the page then falls back to flat rates)."""
    from types import SimpleNamespace
    from src import after_tax

    explicit = set(tax_rates.get("explicit") or [])
    try:
        taxable: dict[str, dict[str, list[float]]] = {}
        for p in positions:
            if p["tax"] != "taxable":
                continue
            basis = p["current"] if _is_cash_symbol(p["symbol"]) else p["basis"]
            mv_basis = taxable.setdefault(p["account"], {}).setdefault(p["symbol"], [0.0, 0.0])
            mv_basis[0] += p["current"]
            mv_basis[1] += basis
        # One stub lot per account + symbol (qty 1, so its price is the market value); the Planner reads the
        # basis ratio from it. Keyed by account too, since the same symbol can sit in two accounts.
        lots = {a: {f"{a}|{s}": [SimpleNamespace(qty=1.0, cost_basis=v[1])] for s, v in syms.items()} for a, syms in taxable.items()}
        prices = {f"{a}|{s}": v[0] for a, syms in taxable.items() for s, v in syms.items()}
        c = dict(cfg)
        c["taxable_ids"] = list(taxable)
        c["lot_engine"] = SimpleNamespace(lots=lots, prices=prices)
        year = today.year
        terminal = {"year": year, "trust_nw": 0.0, "pretax_nw": ordinary,
                    "hsa_nw": sum(p["current"] for p in positions if p["tax"] == "hsa"),
                    **{a: sum(v[0] for v in syms.values()) for a, syms in taxable.items()}}
        gains = after_tax.estimate_terminal_taxable_deferred_cap_gain_tax(c, terminal)
        rate = after_tax.resolve_terminal_pretax_rate(c, ordinary, year)
        hsa_tax = after_tax.hsa_terminal_tax(c, terminal["hsa_nw"], year)
    except Exception:  # noqa: BLE001 - an unreadable or partial plan must not take the page down
        return None
    ordinary_rate = tax_rates["pre_tax_rate"] if "pre_tax_rate" in explicit else rate
    ltcg = (gains["terminal_taxable_unrealized_gain_est"] * tax_rates["ltcg_rate"] if "ltcg_rate" in explicit
            else gains["terminal_deferred_taxable_cap_gain_tax"])
    return {"method": "planner", "pre_tax_rate": round(ordinary_rate, 4), "ordinary_tax": round(ordinary * ordinary_rate, 2),
            "unrealized_gain": round(gains["terminal_taxable_unrealized_gain_est"], 2), "ltcg_tax": round(ltcg, 2),
            "ltcg_rate": tax_rates["ltcg_rate"] if "ltcg_rate" in explicit else None,
            "ltcg_detail": {"federal": round(gains["terminal_deferred_ltcg_tax"], 2),
                            "niit": round(gains["terminal_deferred_niit_tax"], 2),
                            "state": round(gains["terminal_deferred_state_cap_gain_tax"], 2)},
            "hsa_balance": round(terminal["hsa_nw"], 2), "hsa_tax": round(hsa_tax, 2),
            "rate_source": "settings" if "pre_tax_rate" in explicit else "planner"}


def compute(*, lots, quotes, baseline, security_master, accounts, flows_daily, monarch, tax_rates, today: date, planner_cfg: dict | None = None,
            closes_by_day: dict[str, dict[str, float]] | None = None,
            sales: list[dict] | None = None, unconfirmed: list[dict] | None = None,
            adjustments: list[dict] | None = None, ytd_income: float | None = None,
            start_cash: dict[str, float] | None = None,
            balance_history: dict[str, dict[str, list[tuple[str, float]]]] | None = None) -> dict[str, Any]:
    """The Current Snapshot body (design 4.3) from already-loaded inputs. Pure, so tests pin every formula.

    Returns at every level (total, class, ticker) are Modified Dietz over the current lots (see
    ``_positions``): robust to trades and to money moving between accounts. Lots sold since the start
    leave the holdings table, so confirmed ledger ``sales`` add their rows (``sold_lot_rows``); sales not
    yet confirmed (``unconfirmed``, the unmatched queue) are only counted and, on the reconcile card, named."""
    baseline_day = date.fromisoformat(baseline["baseline_date"])
    days = (today - baseline_day).days
    positions, stale = _positions(lots, quotes, baseline, security_master, baseline_day, today)
    # Baseline-held cash a sale's proceeds can be taken out of: only a cash lot dated before the baseline, where
    # ``_positions`` counted the whole balance as Start, proceeds included. Read it BEFORE the Planner's Prior Year
    # End Cash is applied: that figure is the true year-start balance, sale proceeds are not in it, and letting
    # the swap net them against it showed every sold-from account's Cash group with Start $0.
    cash_start: dict[str, float] = {}
    for p in positions:
        if _is_cash_symbol(p["symbol"]):
            cash_start[p["account"]] = cash_start.get(p["account"], 0.0) + p["start"]
    sold, sold_count = sold_lot_rows(sales or [], baseline, security_master, baseline_day, today, cash_start)
    apply_start_cash(positions, start_cash, baseline_day, today)
    # No Planner figure for this start day (any Time scope but YTD): estimate each mapped account's cash from the
    # Monarch balance then, less its non-cash lots' Start (held lots and sold lots alike). Same path, so Start,
    # Bought/sold since and the time-weighted base move together and the gain is untouched.
    estimate = {} if start_cash is not None else derived_start_cash(balance_history, positions + sold, baseline_day, cash_start)
    apply_start_cash(positions, estimate, baseline_day, today, estimated=True)
    waiting = sum(1 for c in unconfirmed or [] if baseline_day.isoformat() < str(c.get("sale_date"))[:10] <= today.isoformat())

    total = _summarize("Total", positions + sold, 0.0, 0.0, days)
    current = total["current"]
    checking_flows = _checking_net_flows(accounts or [], flows_daily or {}, {p["account"] for p in positions}, baseline_day, today)
    liquid = {
        **{k: total[k] for k in ("start", "new_money", "current", "market_gain", "return_pct", "annualized_pct", "day", "day_pct")},
        "checking_net_flows": None if checking_flows is None else round(checking_flows, 2),
        "stale_symbols": stale, "unclassified_symbols": sorted({p["symbol"] for p in positions if p["unclassified"]}),
        "positions": _position_rows(positions + sold),
        "start_cash_estimate": {"total": round(sum(estimate.values()), 2), "accounts": len(estimate)} if estimate else None,
        "sold": {"count": sold_count}, "unconfirmed_sales": {"count": waiting},
    }
    day = total["day"]

    sections = _monarch_sections(monarch, tax_rates.get("non_liquid_tax"))
    reconciliation = None
    if sections["liquid_total"] is not None:
        # Monarch holds the last imported day's close; compare like with like.
        yesterday = bool(sections["as_of"]) and sections["as_of"] < today.isoformat()
        compare = current - (day or 0.0) if yesterday else current
        delta = _ratio(compare - sections["liquid_total"], sections["liquid_total"])
        flag = delta is None or abs(delta) > RECONCILE_FLAG_PCT
        volatile = False
        if flag and delta is not None and not yesterday and day:
            # Balance dated today: it can sit anywhere between yesterday's close and the live value (see the account rows).
            prior_total = current - day
            move = _ratio(day, prior_total)
            miss = _ratio(_outside_range(sections["liquid_total"], current, prior_total), abs(sections["liquid_total"]))
            if miss is not None and miss <= RECONCILE_FLAG_PCT and move is not None and abs(move) > RECONCILE_FLAG_PCT:
                flag, volatile = False, True
        reconciliation = {"holdings_value": round(compare, 2), "monarch_value": round(sections["liquid_total"], 2),
                          "monarch_as_of": sections["as_of"], "delta_pct": delta,
                          "flag": flag, "volatile": volatile,
                          **_reconcile_accounts(positions, stale, accounts, monarch, yesterday, today, closes_by_day,
                                                sales or [], unconfirmed or [])}

    pre_tax_balance = sum(p["current"] for p in positions if p["tax"] == "pre_tax")
    unrealized = sum(max(0.0, p["current"] - p["basis"]) for p in positions
                     if p["tax"] == "taxable" and not _is_cash_symbol(p["symbol"]))
    pre_rate, ltcg_rate = _num(tax_rates.get("pre_tax_rate")), _num(tax_rates.get("ltcg_rate"))
    basis = tax_rates.get("annuity_basis") or {}
    pre_tax_nl = annuity_gain = note_interest = 0.0
    basis_missing, note_rows = [], []
    note_items = (planner_cfg or {}).get("note_items")
    # Alternatives (start-up equity, art ...) linked to a Planner Other Asset taxed on gains: the gain if sold today.
    other_items, other_links = (planner_cfg or {}).get("other_asset_items"), tax_rates.get("other_asset_links")
    alt_rows: list[dict[str, Any]] = []
    for r in sections["non_liquid"]["rows"]:
        explicit = _by_name(tax_rates.get("non_liquid_tax"), r["name"]) is not None
        # A Planner note with no explicit treatment: its future interest is ordinary income.
        note = note_interest_to_come(r["name"], note_items, today) if r["tax_treatment"] == "none" else None
        item = other_asset_for(r["name"], other_links, other_items) if r["tax_treatment"] == "none" and not explicit else None
        if item and not note and item.get("tax_treatment") in GAIN_TREATMENTS:
            r["tax_treatment"] = item["tax_treatment"]
            alt_rows.append({"name": r["name"], **alternative_gain(r["value"], item, today)})
        elif note and not explicit:
            r["tax_treatment"] = "note_interest"
            interest = min(note[1], max(0.0, r["value"]))
            note_interest += interest
            note_rows.append({"name": r["name"], "note": note[0], "interest": round(interest, 2)})
        elif r["tax_treatment"] == "pre_tax":
            pre_tax_nl += r["value"]
        elif r["tax_treatment"] == "after_tax":
            premium = _by_name(basis, r["name"])
            if premium is not None:
                annuity_gain += max(0.0, r["value"] - _num(premium))
            else:
                basis_missing.append(r["name"])  # premium unknown: not taxed, listed so the page can say so
    alt_gain = {k: sum(a["gain"] for a in alt_rows if a["kind"] == k) for k in ("ltcg", "collectible", "ordinary")}
    # A short-term gain is ordinary income: it joins the ordinary total (and the Planner's rate on it).
    ordinary = pre_tax_balance + pre_tax_nl + annuity_gain + note_interest + alt_gain["ordinary"]
    flat_total = ordinary * pre_rate + unrealized * ltcg_rate + _alternatives_tax(alt_gain, pre_rate, ltcg_rate)
    tax = {"pre_tax_balance": round(pre_tax_balance, 2), "pre_tax_non_liquid": round(pre_tax_nl, 2),
           "annuity_taxable_gain": round(annuity_gain, 2), "basis_missing": basis_missing,
           "note_interest": round(note_interest, 2), "note_rows": note_rows, "pre_tax_rate": pre_rate,
           "unrealized_gain": round(unrealized, 2), "ltcg_rate": ltcg_rate,
           "ordinary_tax": round(ordinary * pre_rate, 2), "ltcg_tax": round(unrealized * ltcg_rate, 2),
           "hsa_balance": 0.0, "hsa_tax": 0.0, "method": "flat", "flat_total": round(flat_total, 2),
           "total": round(flat_total, 2)}
    planner = _planner_tax(planner_cfg, today, ordinary, positions, tax_rates) if planner_cfg else None
    if planner:
        tax.update(planner)
        tax["total"] = round(tax["ordinary_tax"] + tax["ltcg_tax"] + tax["hsa_tax"], 2)
    # Alternatives' long-term gains: with the Planner's method they are priced stacked on top of the holdings' gains
    # (extra lots in the same federal + NIIT + state estimate) and the difference is theirs; otherwise the flat LTCG
    # rate. Collectibles pay no less than min(ordinary, 28%). Short-term gains are inside ordinary_tax.
    alt_ltcg_rate = ltcg_rate
    if planner and alt_gain["ltcg"] > 0 and "ltcg_rate" not in (tax_rates.get("explicit") or []):
        lots_alt = [{"tax": "taxable", "account": "Alternatives", "symbol": f"ALT:{a['name']}",
                     "current": a["gain"] + a["basis"], "basis": a["basis"]} for a in alt_rows if a["kind"] == "ltcg"]
        stacked = _planner_tax(planner_cfg, today, ordinary, positions + lots_alt, tax_rates)
        if stacked:
            alt_ltcg_rate = max(0.0, stacked["ltcg_tax"] - tax["ltcg_tax"]) / alt_gain["ltcg"]
    alt_tax = _alternatives_tax(alt_gain, tax["pre_tax_rate"], alt_ltcg_rate)
    tax.update({"alternatives_rows": alt_rows, "alternatives_gain": {k: round(v, 2) for k, v in alt_gain.items()},
                "alternatives_ltcg_rate": round(alt_ltcg_rate, 4),
                "alternatives_collectible_rate": round(_collectible_rate(tax["pre_tax_rate"], alt_ltcg_rate), 4),
                "alternatives_tax": round(alt_tax, 2)})
    if planner:
        tax["total"] = round(tax["total"] + alt_tax, 2)

    # Tax on gains realized this year is its own line, beside (never inside) the unrealized estimate above.
    if sales or adjustments:
        realized = realized_tax_line.line(
            planner_cfg, sales or [], adjustments, today, ordinary_income=_num(ytd_income),
            ordinary_rate=pre_rate or realized_tax_line.DEFAULT_ORDINARY_RATE, ltcg_rate=ltcg_rate or realized_tax_line.DEFAULT_LTCG_RATE)
        tax["realized_tax"] = realized
        tax["total_with_realized"] = round(tax["total"] + realized["total"], 2)

    by_kind: dict[str, float] = {}
    for p in positions:
        kind = "Alternatives" if p["asset_class"] == "Other" else p["asset_class"]
        by_kind[kind] = by_kind.get(kind, 0.0) + p["current"]
    for r in sections["non_liquid"]["rows"]:
        by_kind[r["kind"]] = by_kind.get(r["kind"], 0.0) + r["value"]
    if sections["checking"]["total"]:
        by_kind["Cash"] = by_kind.get("Cash", 0.0) + sections["checking"]["total"]
    gross = current + sections["checking"]["total"] + sections["non_liquid"]["total"]
    net_assets = gross - sections["debt"]["total"]
    totals = {"gross_assets": round(gross, 2), "net_assets": round(net_assets, 2),
              "after_tax_net_worth": round(net_assets - tax["total"], 2),
              "by_kind": {k: round(by_kind[k], 2) for k in KIND_ORDER if by_kind.get(k)}}

    return {"baseline_date": baseline["baseline_date"], "days": days, "year_fraction": days / 365,
            "liquid": liquid, "reconciliation": reconciliation, "non_liquid": sections["non_liquid"],
            "checking": sections["checking"], "debt": sections["debt"], "tax": tax, "totals": totals}


# ---- inputs and the /api/live-snapshot body ----

INDICES = (("^GSPC", "S&P 500"), ("^DJI", "Dow"), ("^IXIC", "Nasdaq"))
DELAYED_MINUTES = 15
DEFAULT_PRE_TAX_RATE = 0.25
DEFAULT_LTCG_RATE = 0.15
SETTINGS_FILENAME = "live_snapshot_settings.json"
INPUTS_TTL_SECONDS = 600

_DEFAULT_QUOTES = LiveQuoteCache()
_inputs_cache: dict[tuple, tuple[float, dict]] = {}
_inputs_lock = threading.Lock()


def _rate(value: Any) -> float | None:
    text = str(value if value is not None else "").strip()
    if not text:
        return None
    number = _num(text.rstrip("%"))
    return number / 100 if text.endswith("%") or number > 1 else number


SETUP_TREATMENTS = {"Taxed in full": "pre_tax", "Taxed above premium": "after_tax", "Not taxed": "none"}


def setup_tax_inputs(input_dir: str | Path, aliases: dict[str, str] | None = None) -> tuple[dict[str, str], dict[str, float]]:
    """({account: pre_tax|after_tax|none}, {account: after-tax premium}) from the Planner's Accounts & Sources
    rows (Tax Treatment / After-Tax Premium columns), matched to the imported account by name.
    ``aliases`` ({imported account name: setup row name}) adds the accounts matched on the reconcile page."""
    from src import ytd_tracking

    treatment: dict[str, str] = {}
    premium: dict[str, float] = {}
    for row in ytd_tracking.read_account_setup(input_dir):
        name = str(row.get("Account") or "").strip()
        if not name:
            continue
        if row.get("Tax Treatment") in SETUP_TREATMENTS:
            treatment[name] = SETUP_TREATMENTS[row["Tax Treatment"]]
        if str(row.get("After-Tax Premium") or "").strip():
            premium[name] = ytd_tracking.parse_money(row["After-Tax Premium"])
    folded_t = {k.casefold(): v for k, v in treatment.items()}
    folded_p = {k.casefold(): v for k, v in premium.items()}
    for imported, setup_name in (aliases or {}).items():
        if setup_name.casefold() in folded_t:
            treatment.setdefault(imported, folded_t[setup_name.casefold()])
        if setup_name.casefold() in folded_p:
            premium.setdefault(imported, folded_p[setup_name.casefold()])
    return treatment, premium


def setup_start_cash(input_dir: str | Path) -> dict[str, float]:
    """{holdings account: cash it held at the start of the year} from the Planner's Accounts & Sources
    "Prior Year End Cash" column, for the Investment rows mapped to a holdings account. A blank is left out
    (unknown), so that account keeps showing its cash as money added since the start; a typed 0 is kept."""
    from src import ytd_tracking

    out: dict[str, float] = {}
    try:
        rows = ytd_tracking.read_account_setup(input_dir)
    except Exception:  # no plan file yet: nothing to read, so nothing to apply
        return out
    for row in rows:
        mapped = str(row.get("Mapped Investment Account") or "").strip()
        raw = str(row.get("Prior Year End Cash") or "").strip()
        if mapped and raw and row.get("Role") == "Investment":
            out[mapped] = ytd_tracking.parse_money(raw)
    return out


def saved_setup_aliases(base_dir: Path, balances_db: Path) -> dict[str, str]:
    """{imported account display name: Accounts & Sources row name}: the matches saved in the Trends account
    registry, and those saved on the Planner's reconcile page (which win)."""
    from . import account_registry

    try:
        accounts = account_registry.list_accounts(balances_db)
    except Exception:  # no balances store yet
        return {}
    aliases = {a["display_name"]: a["app_account"] for a in accounts if a.get("app_account")}
    try:
        from src import active_plan
        from src.reconcile import MAP_SETUP

        names = {a["account_key"]: a["display_name"] for a in accounts}
        with active_plan.workspace_store(base_dir) as store:
            mapping = store.monarch.mapping()
        aliases.update({names[key]: m["ref"] for key, m in mapping.items()
                        if m.get("kind") == MAP_SETUP and m.get("ref") and key in names})
    except Exception:  # no plan store: the registry matches still apply
        pass
    return aliases


def saved_other_asset_links(base_dir: Path, balances_db: Path) -> dict[str, str]:
    """{imported account display name: "Other Asset N"}: the Other Asset Items the Planner's reconcile page
    matched imported accounts to (mapping kind ``other_asset:Other Asset N``)."""
    from . import account_registry

    try:
        names = {a["account_key"]: a["display_name"] for a in account_registry.list_accounts(balances_db)}
        from src import active_plan
        from src.reconcile import DYN_OTHER_ASSET

        with active_plan.workspace_store(base_dir) as store:
            mapping = store.monarch.mapping()
    except Exception:  # no balances store or no plan store: fall back to matching by name
        return {}
    return {names[key]: str(m["kind"])[len(DYN_OTHER_ASSET):] for key, m in mapping.items()
            if str(m.get("kind") or "").startswith(DYN_OTHER_ASSET) and key in names}


def tax_rates(data_dir: str | Path, *, plan_ltcg: Any = "") -> dict[str, float]:
    """Rates for the estimated tax line. The plan has no rate for pre-tax balances, so it defaults
    to 25%; LTCG comes from the plan's tax-aware trades setting. ``live_snapshot_settings.json``
    in the data folder overrides either."""
    rates: dict[str, Any] = {"pre_tax_rate": DEFAULT_PRE_TAX_RATE, "ltcg_rate": _rate(plan_ltcg) or DEFAULT_LTCG_RATE,
                             "annuity_basis": {}, "non_liquid_tax": {}, "explicit": []}
    try:
        saved = json.loads((Path(data_dir) / SETTINGS_FILENAME).read_text(encoding="utf-8"))
        for key in ("pre_tax_rate", "ltcg_rate"):
            if _rate(saved.get(key)) is not None:
                rates[key] = _rate(saved.get(key))
                rates["explicit"].append(key)
        # {Monarch account name: after-tax premium} for the single-life annuities.
        rates["annuity_basis"] = {str(k): _num(v) for k, v in (saved.get("annuity_basis") or {}).items()}
        # {Monarch account name: pre_tax | after_tax | none}, overriding the name-based default.
        rates["non_liquid_tax"] = {str(k): v for k, v in (saved.get("non_liquid_tax") or {}).items() if v in TAX_TREATMENTS}
    except (OSError, ValueError, AttributeError):
        pass
    return rates


def _load_inputs_uncached(base_dir: Path, log_path: Path, balances_db: Path) -> dict[str, Any]:
    from src import portfolio_analytics
    from src.active_plan import dataset_rows_for_input_dir
    from . import balance_series, plan_annuity_values
    from .trends_log import read_history
    from .trends_metrics import _plan_rows

    history = read_history(log_path)
    latest = history[-1] if history else {}
    plan = _plan_rows(base_dir)
    sales, unconfirmed, adjustments = ledger_sales(base_dir)
    return {
        "sales": sales, "unconfirmed": unconfirmed, "adjustments": adjustments,
        "ytd_income": (latest.get("cashflow") or {}).get("income"),
        "lots": dataset_rows_for_input_dir(base_dir / "input", "holdings"),
        "start_cash": setup_start_cash(base_dir / "input"),
        "balance_history": monarch_balance_history(balances_db, (latest.get("holdings") or {}).get("by_account") or []),
        "security_master": portfolio_analytics.read_security_master(),
        "accounts": (latest.get("holdings") or {}).get("by_account") or [],
        "flows_daily": latest.get("investment_flows_daily") or {},
        "log_as_of": latest.get("as_of_date"),
        "monarch": balance_series.snapshot_summary(balances_db, plan_annuity_values.account_values(base_dir, balances_db)),
        "tax_rates": _with_setup_tax(tax_rates(log_path.parent, plan_ltcg=plan.get(("Rebalancing", "Tax-aware Trades", "ltcg_rate"), "")),
                                     base_dir, balances_db),
        "people": household_nicknames(plan),
        "planner_cfg": planner_config(base_dir),
    }


def ledger_sales(base_dir: Path) -> tuple[list[dict], list[dict], list[dict]]:
    """(confirmed ledger sales, the unmatched candidates, the year adjustments) from the plan file, reached the
    way ``app_sync`` reaches it: ``active_plan.workspace_store(base_dir)``. A plan without the ledger tables,
    or one that cannot be opened, is "no sales" so Trends never fails on it."""
    try:
        from src import active_plan

        with active_plan.workspace_store(Path(base_dir)) as store:
            return (store.sales.list_sales(), store.sales.list_candidates(state="unmatched"), store.sales.adjustments())
    except Exception:  # noqa: BLE001 - older plan (no ledger tables), missing or locked
        return [], [], []


def planner_config(base_dir: Path) -> dict[str, Any] | None:
    """The Planner's engine config for the plan (no live pricing, no projection run), or None when the plan
    cannot be built (e.g. a date of birth is missing): tax then falls back to flat rates."""
    try:
        from src.active_plan import peek_plan_data_for_input_dir
        from src.data_io import parse_client

        return parse_client(peek_plan_data_for_input_dir(base_dir / "input"), "", skip_live_pricing=True)
    except Exception:  # noqa: BLE001
        return None


def _with_setup_tax(rates: dict[str, Any], base_dir: Path, balances_db: Path) -> dict[str, Any]:
    """The Planner's per-account tax inputs, under the settings file's explicit per-account overrides."""
    treatment, premium = setup_tax_inputs(base_dir / "input", saved_setup_aliases(base_dir, balances_db))
    rates["non_liquid_tax"] = {**treatment, **rates.get("non_liquid_tax", {})}
    rates["annuity_basis"] = {**premium, **rates.get("annuity_basis", {})}
    rates["other_asset_links"] = saved_other_asset_links(base_dir, balances_db)
    return rates


def household_nicknames(plan: dict[tuple[str, str, str], str]) -> dict[str, str]:
    """{"h_nick", "w_nick"} from Plan Data's Household rows, the same nicknames the planner's reports use."""
    from src.parsing.client_sections import nickname

    return {key: nickname(plan.get(("Household", "", f"{member}_nickname"), ""), plan.get(("Household", "", f"{member}_name"), ""))
            for key, member in (("h_nick", "member_1"), ("w_nick", "member_2"))}


def account_labels(accounts, people: dict[str, str]) -> dict[str, str]:
    """{holdings account id: display label}, e.g. Member_1_401k -> "Matt 401k". The id stays the data key."""
    from src.person_labels import display_account

    return {a: display_account(a, people) for a in sorted({str(a or "").strip() for a in accounts} - {""})}


def load_inputs(base_dir: str | Path, log_path: str | Path, balances_db: str | Path, *, clock=time.monotonic) -> dict[str, Any]:
    """Everything except prices, cached ``INPUTS_TTL_SECONDS`` (it changes a few times a day at most).
    A failure is returned as ``{"error": ...}`` so the page can say what is missing."""
    key = (str(base_dir), str(log_path), str(balances_db))
    with _inputs_lock:
        hit = _inputs_cache.get(key)
        if hit and clock() - hit[0] < INPUTS_TTL_SECONDS:
            return hit[1]
        try:
            inputs = _load_inputs_uncached(Path(base_dir), Path(log_path), Path(balances_db))
        except Exception as exc:  # noqa: BLE001 - a locked store or bad file must not take the page down
            return {"error": f"{exc.__class__.__name__}: {exc}"}
        _inputs_cache[key] = (clock(), inputs)
        return inputs


def clear_inputs_cache() -> None:
    """Drop cached inputs (the reporter calls this after a run writes a new log entry)."""
    with _inputs_lock:
        _inputs_cache.clear()


# ---- a period that ended before today (the Snapshot's date arrows) ----

def _past_lots(lots, sales, end_day: date) -> list[dict]:
    """The non-cash lots held at the close of ``end_day``: today's lots bought by then, plus the ledger's sales made
    after it of lots owned by then."""
    held = []
    for lot in lots:
        if not _is_cash_symbol(str(lot.get("symbol") or lot.get("ticker") or "").strip().upper()) \
                and str(lot.get("purchase_date") or "").strip() <= end_day.isoformat():
            held.append(lot)
    for sale in sales:
        symbol = str(sale.get("symbol") or "").strip().upper()
        shares, bought = _num(sale.get("shares")), str(sale.get("purchase_date") or "").strip()
        sold = str(sale.get("sale_date") or "").strip()
        if not shares or _is_cash_symbol(symbol) or not sold > end_day.isoformat() or bought > end_day.isoformat():
            continue
        cost = _num(sale.get("basis")) or _num(sale.get("proceeds"))
        held.append({"account": sale.get("account"), "symbol": symbol, "shares": shares,
                     "purchase_date": bought, "purchase_price": cost / shares})
    return held


def _cash_by_rollback(lots, sales, day: date) -> dict[str, float]:
    """{account: cash at ``day``} worked back from today's cash lots: less sale proceeds received since, plus what
    lots bought since cost."""
    cash: dict[str, float] = {}
    since = day.isoformat()
    for lot in lots:
        account = str(lot.get("account") or "").strip()
        symbol = str(lot.get("symbol") or lot.get("ticker") or "").strip().upper()
        if _is_cash_symbol(symbol):
            cash[account] = cash.get(account, 0.0) + _num(lot.get("shares"))
        elif str(lot.get("purchase_date") or "").strip() > since \
                and not str(lot.get("lot_type") or "").strip().lower().startswith("reinvest"):
            cash[account] = cash.get(account, 0.0) + _num(lot.get("shares")) * _num(lot.get("purchase_price"))
    for sale in sales:
        account = str(sale.get("account") or "").strip()
        if str(sale.get("sale_date") or "").strip() > since:
            cash[account] = cash.get(account, 0.0) - _num(sale.get("proceeds"))
            if str(sale.get("purchase_date") or "").strip() > since:
                cash[account] += _num(sale.get("basis"))
    return {a: max(0.0, v) for a, v in cash.items()}


def _imported_total(history_for_account, day: date) -> float | None:
    """The mapped imported accounts' total on ``day``; None when any of them has no balance that early."""
    total = 0.0
    for series in (history_for_account or {}).values():
        before = [b for d, b in series if d <= day.isoformat()]
        if not before:
            return None
        total += before[-1]
    return total if history_for_account else None


def compute_past(*, lots, sales, security_master, balance_history, start_prices, end_prices, prev_prices,
                 start_day: date, end_day: date) -> dict[str, Any]:
    """The liquid table for ``start_day``'s close to ``end_day``'s close, rebuilt from today's lots and the sales
    ledger. Same formulas as ``compute``. Cash is the imported balance less the holdings on each day, else rolled
    back from today's cash; it never has a gain of its own. A lot moved between accounts, or removed with no
    recorded sale, cannot be seen. Pure."""
    quotes = {s: {"price": px, "previous_close": prev_prices.get(s)} for s, px in end_prices.items()}
    baseline = {"baseline_date": start_day.isoformat(), "prices": {s: {"price": px} for s, px in start_prices.items()}}
    positions, stale = _positions(_past_lots(lots, sales, end_day), quotes, baseline, security_master, start_day, end_day)
    sold, sold_count = sold_lot_rows(sales, baseline, security_master, start_day, end_day)

    accounts = {str(x.get("account") or "").strip() for x in [*lots, *sales]}
    rolled_start, rolled_end = _cash_by_rollback(lots, sales, start_day), _cash_by_rollback(lots, sales, end_day)
    cash_rows, estimated = [], []
    for account in sorted(a for a in accounts if a and account_tax_type(a) != "cash"):
        history = (balance_history or {}).get(account)
        then, now = _imported_total(history, start_day), _imported_total(history, end_day)
        if then is None or now is None:
            cash_start, cash_end = rolled_start.get(account, 0.0), rolled_end.get(account, 0.0)
        else:
            cash_start = max(0.0, then - sum(r["start"] for r in positions + sold if r["account"] == account))
            cash_end = max(0.0, now - sum(r["current"] for r in positions if r["account"] == account))
        if not cash_start and not cash_end:
            continue
        if then is not None and now is not None:
            estimated.append(cash_start)
        flow = cash_end - cash_start
        cash_rows.append({"account": account, "symbol": "CASH", "tax": account_tax_type(account), "asset_class": "Cash",
                          "subclass": None, "current": cash_end, "start": cash_start, "new_money": flow,
                          "weighted": flow / 2, "basis": 0.0, "day": None, "unclassified": False, "title": "",
                          "purchase_date": None, "shares": cash_end, "purchase_price": 1.0, "reinvested": False,
                          "start_estimate": cash_start if then is not None and now is not None else 0.0})
    members = positions + sold + cash_rows
    days = (end_day - start_day).days
    total = _summarize("Total", members, 0.0, 0.0, days)
    liquid = {
        **{k: total[k] for k in ("start", "new_money", "current", "market_gain", "return_pct", "annualized_pct", "day", "day_pct")},
        "checking_net_flows": None, "stale_symbols": stale,
        "unclassified_symbols": sorted({p["symbol"] for p in positions if p["unclassified"]}),
        "positions": _position_rows(members),
        "start_cash_estimate": {"total": round(sum(estimated), 2), "accounts": len(estimated)} if estimated else None,
        "sold": {"count": sold_count}, "unconfirmed_sales": {"count": 0},
    }
    return {"baseline_date": start_day.isoformat(), "end_date": end_day.isoformat(), "days": days, "liquid": liquid}


def build_past(*, inputs: dict[str, Any], start_from: Any, end_to: Any, now: datetime | None = None,
               close_lookup: Callable | None = None) -> dict[str, Any]:
    """The /api/live-snapshot body for ``?to=`` a day before today. Net worth, tax and balances are today's only,
    so the body carries the liquid table alone."""
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(EASTERN).date()
    if inputs.get("error"):
        return {"error": inputs["error"]}
    try:
        asked = date.fromisoformat(str(end_to or "").strip()[:10])
    except ValueError:
        return {"error": "to must be a date in YYYY-MM-DD form"}
    end_day = last_trading_day_on_or_before(asked)
    if asked >= today or end_day.year < 2000:
        return {"error": "to must be a day before today"}
    start_day = start_day_for(start_from, end_day)
    close_lookup = close_lookup or closes_on
    lots, sales = inputs.get("lots") or [], inputs.get("sales") or []
    symbols = sorted({str(x.get("symbol") or x.get("ticker") or "").strip().upper() for x in [*lots, *sales]} - {""})
    priced = [s for s in symbols if not _is_cash_symbol(s)]
    start_prices = close_lookup(priced, start_day)
    body = compute_past(lots=lots, sales=sales, security_master=inputs["security_master"],
                        balance_history=inputs.get("balance_history"), start_prices=start_prices,
                        end_prices=close_lookup(priced, end_day), prev_prices=close_lookup(priced, previous_trading_day(end_day)),
                        start_day=start_day, end_day=end_day)
    labels = account_labels((x.get("account") for x in [*lots, *sales]), inputs.get("people") or {})
    return {**body, "historical": True, "account_labels": labels,
            "baseline_missing": [s for s in priced if s not in start_prices]}


def build(*, inputs: dict[str, Any], data_dir: str | Path, quote_cache=None, now: datetime | None = None,
          force: bool = False, previous_close_lookup: Callable | None = None,
          close_lookup: Callable | None = None, start_from: Any = None) -> dict[str, Any]:
    """The /api/live-snapshot body: header (time, market state, indices) plus ``compute()``.

    ``start_from`` is the first day of the page's Time scope; Start values, gains and returns are
    measured from the close before it (``start_day_for``). Balance-sheet figures are always today's."""
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(EASTERN).date()
    head: dict[str, Any] = {"as_of": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "market": market_status(now), "delayed_minutes": DELAYED_MINUTES}
    if inputs.get("error"):
        return {**head, "error": inputs["error"]}
    quote_cache = quote_cache or _DEFAULT_QUOTES
    previous_close_lookup = previous_close_lookup or (lambda symbols, day: previous_closes(symbols, day))

    holdings = sorted({str(l.get("symbol") or "").strip().upper() for l in inputs["lots"]} - {""})
    priced = [s for s in holdings if not _is_cash_symbol(s)]
    sold_symbols = sorted({str(x.get("symbol") or "").strip().upper() for x in inputs.get("sales") or []} - {""} - set(holdings))
    symbols = priced + [s for s, _ in INDICES]
    quotes = {k: dict(v) for k, v in quote_cache.get(symbols, force=force).items()}
    need_previous = [s for s in symbols if quotes.get(s, {}).get("price") and not quotes[s].get("previous_close")]
    if need_previous:
        for sym, px in previous_close_lookup(need_previous, today).items():
            quotes.setdefault(sym, {})["previous_close"] = px

    close_lookup = close_lookup or closes_on
    start_day = start_day_for(start_from, today)
    baseline_symbols = priced + [s for s in sold_symbols if not _is_cash_symbol(s)]
    baseline = (baseline_prices(baseline_symbols, today.year, data_dir) if start_day == baseline_date(today.year)
                else scope_prices(baseline_symbols, start_day, closes_on_day=close_lookup))
    closes_by_day = {d.isoformat(): close_lookup(priced, d) for d in imported_balance_days(inputs["monarch"], today)}
    body = compute(lots=inputs["lots"], quotes=quotes, baseline=baseline, security_master=inputs["security_master"],
                   accounts=inputs["accounts"], flows_daily=inputs["flows_daily"], monarch=inputs["monarch"],
                   tax_rates=inputs["tax_rates"], planner_cfg=inputs.get("planner_cfg"), today=today, closes_by_day=closes_by_day,
                   sales=inputs.get("sales"), unconfirmed=inputs.get("unconfirmed"),
                   adjustments=inputs.get("adjustments"), ytd_income=inputs.get("ytd_income"),
                   # Year-start cash is the start of the year's figure: only a Time scope that starts there may use it.
                   start_cash=inputs.get("start_cash") if start_day == baseline_date(today.year) else None,
                   # Any other start day has no Planner figure: estimate it from the Monarch balances then.
                   balance_history=inputs.get("balance_history") if start_day != baseline_date(today.year) else None)
    indices = []
    for sym, label in INDICES:
        q = quotes.get(sym) or {}
        price, prev = q.get("price"), q.get("previous_close")
        indices.append({"symbol": sym, "label": label, "price": price,
                        "day_pct": (price / prev - 1) if price and prev else None, "stale": bool(q.get("stale", True))})
    labels = account_labels((l.get("account") for l in inputs["lots"]), inputs.get("people") or {})
    return {**head, **body, "indices": indices, "account_labels": labels, "quotes_age_seconds": quote_cache.age_seconds(symbols),
            "baseline_missing": baseline["missing"], "flows_as_of": inputs.get("log_as_of")}
