#!/usr/bin/env python3
"""On-disk last-price cache for paper marks. Does not book trades.

Reuse a quote if it is under 20 minutes old and the market session still
matches. Never use this cache for fills: booking paths call yfinance
directly (see ema_scan_lib.last_price) or pass fresh=True.

Bypass (always fetch) when fresh=True, --fresh-prices is on the command
line, PAPER_FRESH_PRICES is 1, PAPER_PRICE_CACHE is off, or the clock is
inside the weekday 3:00-4:00 PM ET Active evaluation window.
"""
from __future__ import annotations

import atexit
import json
import math
import os
import sys
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
CACHE_PATH = ROOT / "cache" / "price_cache.json"
TZ = ZoneInfo("America/New_York")
TTL = timedelta(minutes=20)
EVAL_WINDOW_START = time(15, 0)
EVAL_WINDOW_END = time(16, 0)

_cache: dict | None = None
_dirty = False
_stats = {
    "hits": 0,
    "fetches": 0,
    "bypasses": 0,
    "expired": 0,
    "session_mismatch": 0,
}
_stats_printed = False


def _truthy(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _off(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"0", "off", "false", "no"}


def in_active_eval_window(now: datetime | None = None) -> bool:
    """Weekday 3:00-4:00 PM ET, the Active equity evaluation window."""
    now = now or datetime.now(TZ)
    if now.tzinfo is None:
        now = now.replace(tzinfo=TZ)
    else:
        now = now.astimezone(TZ)
    if now.weekday() >= 5:
        return False
    t = now.time()
    return EVAL_WINDOW_START <= t < EVAL_WINDOW_END


def fresh_prices_requested(now: datetime | None = None) -> bool:
    argv = [a.lower() for a in sys.argv[1:]]
    if "--fresh-prices" in argv or "--fresh_prices" in argv:
        return True
    if _truthy("PAPER_FRESH_PRICES") or _off("PAPER_PRICE_CACHE"):
        return True
    return in_active_eval_window(now)


def is_crypto_ticker(ticker: str) -> bool:
    t = (ticker or "").upper()
    return t.endswith("-USD") or t.endswith("-USDT")


def market_session(ticker: str, now: datetime | None = None) -> str:
    """Session key so a premarket quote is not reused after the open, etc."""
    now = now or datetime.now(TZ)
    if now.tzinfo is None:
        now = now.replace(tzinfo=TZ)
    else:
        now = now.astimezone(TZ)
    day = now.date().isoformat()
    if is_crypto_ticker(ticker):
        return f"crypto:{day}"
    if now.weekday() >= 5:
        return f"closed:{day}"
    t = now.time()
    if t < time(9, 30):
        return f"pre:{day}"
    if t < time(16, 0):
        return f"rth:{day}"
    if t < time(20, 0):
        return f"ah:{day}"
    return f"closed:{day}"


def _verbose() -> bool:
    return _truthy("PAPER_PRICE_CACHE_VERBOSE")


def _load() -> dict:
    global _cache
    if _cache is not None:
        return _cache
    _cache = {}
    if CACHE_PATH.exists():
        try:
            raw = json.loads(CACHE_PATH.read_text())
            if isinstance(raw, dict):
                _cache = raw
        except (OSError, json.JSONDecodeError) as e:
            print(f"WARN: price cache unreadable ({e}); starting empty", file=sys.stderr)
            _cache = {}
    return _cache


def _save() -> None:
    global _dirty
    if not _dirty or _cache is None:
        return
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = CACHE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(_cache, indent=2) + "\n")
    tmp.replace(CACHE_PATH)
    _dirty = False


def _store(kind: str, ticker: str, price: float, session: str, now: datetime) -> None:
    global _dirty
    cache = _load()
    bucket = cache.setdefault(kind, {})
    bucket[ticker] = {
        "price": price,
        "fetched_at": now.isoformat(timespec="seconds"),
        "session": session,
    }
    _dirty = True
    _save()


def _lookup(kind: str, ticker: str, session: str, now: datetime) -> float | None:
    cache = _load()
    entry = (cache.get(kind) or {}).get(ticker)
    if not entry:
        return None
    try:
        fetched = datetime.fromisoformat(str(entry["fetched_at"]))
        if fetched.tzinfo is None:
            fetched = fetched.replace(tzinfo=TZ)
        else:
            fetched = fetched.astimezone(TZ)
        price = float(entry["price"])
        if math.isnan(price) or math.isinf(price):
            return None
    except (KeyError, TypeError, ValueError):
        return None
    if str(entry.get("session") or "") != session:
        _stats["session_mismatch"] += 1
        if _verbose():
            print(f"PRICE_CACHE miss {kind} {ticker} session {entry.get('session')} -> {session}")
        return None
    age = now - fetched
    if age > TTL or age < timedelta(0):
        _stats["expired"] += 1
        if _verbose():
            print(f"PRICE_CACHE miss {kind} {ticker} age={age}")
        return None
    _stats["hits"] += 1
    if _verbose():
        print(f"PRICE_CACHE hit {kind} {ticker} {price} age={int(age.total_seconds())}s")
    return price


def _fetch_last_close(ticker: str) -> float | None:
    try:
        hist = yf.Ticker(ticker).history(period="5d", auto_adjust=True)
        if hist is None or hist.empty:
            return None
        close = hist["Close"].dropna()
        if close.empty:
            return None
        px = float(close.iloc[-1])
        if math.isnan(px) or math.isinf(px):
            return None
        return px
    except Exception as e:
        print(f"WARN: failed to price {ticker}: {e}", file=sys.stderr)
        return None


def _fetch_minute_last(ticker: str) -> float | None:
    try:
        hist = yf.Ticker(ticker).history(period="1d", interval="1m")
        if hist is None or hist.empty:
            hist = yf.Ticker(ticker).history(period="5d", interval="1d")
        if hist is None or hist.empty:
            return None
        close = hist["Close"].dropna()
        if close.empty:
            return None
        px = float(close.iloc[-1])
        if math.isnan(px) or math.isinf(px):
            return None
        return px
    except Exception as e:
        print(f"WARN: failed to price {ticker}: {e}", file=sys.stderr)
        return None


def _get(
    ticker: str,
    *,
    kind: str,
    fetch,
    fresh: bool = False,
    now: datetime | None = None,
) -> float | None:
    now = now or datetime.now(TZ)
    if now.tzinfo is None:
        now = now.replace(tzinfo=TZ)
    else:
        now = now.astimezone(TZ)
    session = market_session(ticker, now)
    bypass = bool(fresh) or fresh_prices_requested(now)
    if not bypass:
        hit = _lookup(kind, ticker, session, now)
        if hit is not None:
            return hit
    else:
        _stats["bypasses"] += 1
        if _verbose():
            print(f"PRICE_CACHE bypass {kind} {ticker}")
    px = fetch(ticker)
    _stats["fetches"] += 1
    if px is not None:
        _store(kind, ticker, px, session, now)
    return px


def last_close(ticker: str, *, fresh: bool = False) -> float | None:
    """Return last available daily close or None if fetch fails.

    Drop-in replacement for the last_close helpers in mark.py, crypto_mark.py,
    and dashboard.py.
    """
    return _get(ticker, kind="last_close", fetch=_fetch_last_close, fresh=fresh)


def minute_last(ticker: str, *, fresh: bool = False) -> float | None:
    """Return a 1-minute last price, falling back to a daily bar."""
    return _get(ticker, kind="minute_last", fetch=_fetch_minute_last, fresh=fresh)


def cache_stats() -> dict:
    return dict(_stats)


def print_stats() -> None:
    global _stats_printed
    if _stats_printed:
        return
    if sum(_stats.values()) == 0:
        return
    _stats_printed = True
    print(
        "PRICE_CACHE "
        f"hits={_stats['hits']} fetches={_stats['fetches']} "
        f"bypasses={_stats['bypasses']} expired={_stats['expired']} "
        f"session_mismatch={_stats['session_mismatch']} "
        f"file={CACHE_PATH}"
    )


atexit.register(print_stats)
atexit.register(_save)
