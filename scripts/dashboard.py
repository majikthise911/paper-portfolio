#!/usr/bin/env python3
"""Build a self-contained HTML dashboard for equity + crypto paper sleeves."""
from __future__ import annotations

import json
import sys
from html import escape
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
EQUITY_PORTFOLIO = ROOT / "state" / "portfolio.json"
EQUITY_LEDGER = ROOT / "state" / "ledger.jsonl"
EQUITY_RULES = ROOT / "config" / "rules.json"
EQUITY_UNIVERSE = ROOT / "config" / "universe.json"

CRYPTO_ROOT = ROOT / "sleeves" / "crypto"
CRYPTO_PORTFOLIO = CRYPTO_ROOT / "state" / "portfolio.json"
CRYPTO_LEDGER = CRYPTO_ROOT / "state" / "ledger.jsonl"
CRYPTO_RULES = CRYPTO_ROOT / "config" / "rules.json"
CRYPTO_UNIVERSE = CRYPTO_ROOT / "config" / "universe.json"

ACTIVE_ROOT = ROOT / "sleeves" / "active"
ACTIVE_EQUITY_ROOT = ACTIVE_ROOT / "equity"
ACTIVE_EQUITY_PORTFOLIO = ACTIVE_EQUITY_ROOT / "state" / "portfolio.json"
ACTIVE_EQUITY_LEDGER = ACTIVE_EQUITY_ROOT / "state" / "ledger.jsonl"
ACTIVE_EQUITY_RULES = ACTIVE_EQUITY_ROOT / "config" / "rules.json"
ACTIVE_EQUITY_UNIVERSE = ACTIVE_EQUITY_ROOT / "config" / "universe.json"
ACTIVE_CRYPTO_ROOT = ACTIVE_ROOT / "crypto"
ACTIVE_CRYPTO_PORTFOLIO = ACTIVE_CRYPTO_ROOT / "state" / "portfolio.json"
ACTIVE_CRYPTO_LEDGER = ACTIVE_CRYPTO_ROOT / "state" / "ledger.jsonl"
ACTIVE_CRYPTO_RULES = ACTIVE_CRYPTO_ROOT / "config" / "rules.json"
ACTIVE_CRYPTO_UNIVERSE = ACTIVE_CRYPTO_ROOT / "config" / "universe.json"
ACTIVE_LOCKED = ACTIVE_ROOT / "config" / "locked_strategies.json"
ACTIVE_STATE = ACTIVE_ROOT / "state"
ACTIVE_PNL_HISTORY = ACTIVE_STATE / "pnl_history.jsonl"

REPORTS = ROOT / "reports"
HTML_OUT = REPORTS / "dashboard.html"
DATA_OUT = REPORTS / "dashboard_data.json"
PNL_HISTORY_OUT = REPORTS / "pnl_history.json"
TZ = ZoneInfo("America/New_York")
LEDGER_PNL_TYPES = frozenset({"init", "mark", "trade_batch"})
NAV_MATERIAL_USD = 0.01


def load_json(path: Path):
    with open(path) as f:
        return json.load(f)


def save_json(path: Path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def last_close(ticker: str):
    """Return last available close or None if fetch fails."""
    try:
        import math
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

def parse_et_date(iso_ts: str | None) -> date | None:
    if not iso_ts:
        return None
    try:
        dt = datetime.fromisoformat(iso_ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TZ)
        else:
            dt = dt.astimezone(TZ)
        return dt.date()
    except Exception:
        return None


def portfolio_start_date(pf: dict, ledger_path: Path) -> date | None:
    """Best-effort start date for since-start return comparisons."""
    dates: list[date] = []
    if ledger_path.exists():
        try:
            for line in ledger_path.read_text().splitlines():
                line = line.strip()
                if not line:
                    continue
                entry = json.loads(line)
                if entry.get("type") == "init":
                    d = parse_et_date(entry.get("ts"))
                    if d:
                        return d
                d = parse_et_date(entry.get("ts"))
                if d:
                    dates.append(d)
        except Exception:
            pass
    for pos in (pf.get("positions") or {}).values():
        d = parse_et_date(pos.get("opened_at"))
        if d:
            dates.append(d)
    d = parse_et_date(pf.get("as_of"))
    if d:
        dates.append(d)
    return min(dates) if dates else None


def bench_return_since(
    ticker: str, start: date | None, today: date, last_px: float | None
) -> dict:
    label = ticker
    out = {
        "benchmark": ticker,
        "return_pct": 0.0,
        "same_day": True,
        "start_close": None,
        "end_close": last_px,
        "note": (
            f"Versus {label} compares sleeve total return since start to {label} total "
            "return over the same window. Start date is today, so both returns "
            "are treated as 0.0% for this same-day view."
        ),
    }
    if start is None or start >= today:
        return out

    out["same_day"] = False
    try:
        hist = yf.Ticker(ticker).history(
            start=start.isoformat(),
            end=(today.fromordinal(today.toordinal() + 1)).isoformat(),
            auto_adjust=True,
        )
        if hist is None or hist.empty or len(hist) < 1:
            out["note"] = (
                f"Versus {label} could not be computed because history was "
                "unavailable for the start window."
            )
            out["return_pct"] = None
            return out
        start_px = float(hist["Close"].iloc[0])
        end_px = float(hist["Close"].iloc[-1]) if last_px is None else float(last_px)
        out["start_close"] = round(start_px, 4)
        out["end_close"] = round(end_px, 4)
        ret = ((end_px / start_px) - 1.0) * 100.0 if start_px else 0.0
        out["return_pct"] = round(ret, 4)
        out["note"] = (
            f"Versus {label} is sleeve total return since start minus {label} total "
            "return since the sleeve start date (rough, price-only)."
        )
    except Exception as e:
        print(f"WARN: {ticker} history failed: {e}", file=sys.stderr)
        out["return_pct"] = None
        out["note"] = (
            f"Versus {label} could not be computed because history fetch failed."
        )
    return out


def fmt_money(v: float | None) -> str:
    if v is None:
        return "n/a"
    sign = "-" if v < 0 else ""
    return f"{sign}${abs(v):,.2f}"


def fmt_pct(v: float | None, places: int = 2) -> str:
    if v is None:
        return "n/a"
    return f"{v:+.{places}f}%" if places else f"{v:+.0f}%"


def fmt_pct_plain(v: float | None, places: int = 2) -> str:
    if v is None:
        return "n/a"
    return f"{v:.{places}f}%"


def pnl_class(v: float | None) -> str:
    if v is None or abs(v) < 1e-9:
        return "flat"
    return "pos" if v > 0 else "neg"


def mark_sleeve(
    pf: dict,
    portfolio_path: Path,
    ledger_path: Path,
    benchmark: str,
    bench_key: str,
    default_starting: float,
    as_of: str,
    price_decimals: int = 4,
) -> dict:
    """Refresh prices for one sleeve; optionally light-mark portfolio.json."""
    prev_nav = float(pf.get("nav", 0))
    cash = float(pf.get("cash", 0))
    starting = float(pf.get("starting_capital", default_starting))
    positions = pf.get("positions") or {}

    failed: list[str] = []
    prices_ok = 0
    prices_attempted = 0
    holdings_value = 0.0
    holdings: list[dict] = []

    for ticker, pos in sorted(positions.items()):
        shares = float(pos.get("shares", 0))
        if shares == 0:
            continue
        prices_attempted += 1
        px = last_close(ticker)
        stale = False
        if px is None:
            failed.append(ticker)
            raw_px = pos.get("last_price")
            try:
                px = float(raw_px) if raw_px is not None else 0.0
            except (TypeError, ValueError):
                px = 0.0
            if px != px:  # NaN
                px = 0.0
            stale = True
        else:
            prices_ok += 1
            pos["last_price"] = round(px, price_decimals)

        mv = shares * px
        holdings_value += mv
        pos["market_value"] = round(mv, 2)

        cost_basis = float(
            pos.get("cost_basis") or (shares * float(pos.get("avg_cost") or 0))
        )
        avg_cost = float(
            pos.get("avg_cost") or (cost_basis / shares if shares else 0)
        )
        upnl = mv - cost_basis
        upnl_pct = (upnl / cost_basis * 100.0) if cost_basis else 0.0

        holdings.append(
            {
                "ticker": ticker,
                "shares": shares,
                "avg_cost": round(avg_cost, price_decimals),
                "cost_basis": round(cost_basis, 2),
                "last_price": round(px, price_decimals),
                "market_value": round(mv, 2),
                "unrealized_pnl": round(upnl, 2),
                "unrealized_pnl_pct": round(upnl_pct, 4),
                "sector": pos.get("sector"),
                "stale": stale,
            }
        )

    bench_px = last_close(benchmark)
    if bench_px is None:
        failed.append(benchmark)
        bench_px = pf.get(bench_key)
        if bench_px is not None:
            bench_px = float(bench_px)

    nav = round(cash + holdings_value, 2)
    invested = round(holdings_value, 2)
    total_pnl = round(nav - starting, 2)
    if abs(total_pnl) < 0.005:
        total_pnl = 0.0
    total_pnl_pct = (total_pnl / starting) * 100.0 if starting else 0.0
    if abs(total_pnl_pct) < 1e-9:
        total_pnl_pct = 0.0
    peak = max(float(pf.get("peak_nav", starting)), nav)
    drawdown_pct = ((nav / peak) - 1.0) * 100.0 if peak else 0.0
    if abs(drawdown_pct) < 1e-9:
        drawdown_pct = 0.0
    cash_weight_pct = (cash / nav * 100.0) if nav else 100.0
    invested_pct = (invested / nav * 100.0) if nav else 0.0

    for h in holdings:
        h["weight_pct"] = round((h["market_value"] / nav * 100.0) if nav else 0.0, 4)

    prices_refreshed = (
        prices_attempted > 0
        and prices_ok == prices_attempted
        and benchmark not in failed
    )
    any_price_update = prices_ok > 0 or (
        bench_px is not None and benchmark not in failed
    )
    # Cash-only sleeve: still update as_of / nav when we can price the benchmark
    if prices_attempted == 0 and bench_px is not None and benchmark not in failed:
        any_price_update = True
        prices_refreshed = True

    if any_price_update:
        pf["as_of"] = as_of
        pf["cash"] = round(cash, 2)
        pf["positions"] = positions
        pf["nav"] = round(nav, 2)
        pf["peak_nav"] = round(peak, 2)
        if bench_px is not None:
            pf[bench_key] = round(bench_px, 4)
        pf["total_pnl"] = round(total_pnl, 2)
        pf["total_pnl_pct"] = round(total_pnl_pct, 4)
        pf["drawdown_pct"] = round(drawdown_pct, 4)
        save_json(portfolio_path, pf)

        if abs(nav - prev_nav) >= NAV_MATERIAL_USD:
            ledger_entry = {
                "ts": as_of,
                "type": "mark",
                "cash": round(cash, 2),
                "nav": round(nav, 2),
                "holdings_value": round(holdings_value, 2),
                bench_key: pf.get(bench_key),
                "failed_tickers": failed,
                "source": "dashboard",
            }
            with open(ledger_path, "a") as f:
                f.write(json.dumps(ledger_entry) + "\n")
            print(
                f"{portfolio_path.parent.parent.name or 'equity'} ledger mark "
                f"(NAV {prev_nav:.2f} -> {nav:.2f})"
            )
        else:
            print(f"NAV unchanged materially ({nav:.2f}); no ledger mark for {portfolio_path}")

    return {
        "as_of": as_of,
        "nav": round(nav, 2),
        "cash": round(cash, 2),
        "invested": round(invested, 2),
        "invested_pct": round(invested_pct, 4),
        "cash_weight_pct": round(cash_weight_pct, 4),
        "starting_capital": starting,
        "total_pnl": round(total_pnl, 2),
        "total_pnl_pct": round(total_pnl_pct, 4),
        "unrealized_pnl_total": round(sum(h["unrealized_pnl"] for h in holdings), 2),
        "peak_nav": round(peak, 2),
        "drawdown_pct": round(drawdown_pct, 4),
        "benchmark": benchmark,
        "bench_last_close": round(bench_px, 4) if bench_px is not None else None,
        "holdings": holdings,
        "prices_refreshed": bool(prices_refreshed),
        "prices_ok": prices_ok,
        "prices_attempted": prices_attempted,
        "failed_tickers": failed,
        "notes": pf.get("notes"),
        "any_price_update": any_price_update,
    }


def holdings_table_rows(holdings: list[dict], empty_msg: str, sleeve: str) -> str:
    rows = []
    for h in holdings:
        upnl = h["unrealized_pnl"]
        qty = h["shares"]
        qty_s = f"{qty:g}" if qty == int(qty) else f"{qty:.6f}".rstrip("0").rstrip(".")
        src = "stale" if h.get("stale") else "mark"
        rows.append(
            f'<tr data-sleeve="{sleeve}" data-ticker="{h["ticker"]}">'
            f'<td class="ticker">{h["ticker"]}</td>'
            f'<td class="num" data-field="shares">{qty_s}</td>'
            f'<td class="num" data-field="avg-cost">{fmt_money(h["avg_cost"])}</td>'
            f'<td class="num" data-field="price">{fmt_money(h["last_price"])}</td>'
            f'<td class="num" data-field="mv">{fmt_money(h["market_value"])}</td>'
            f'<td class="num" data-field="weight">{fmt_pct_plain(h["weight_pct"])}</td>'
            f'<td class="num {pnl_class(upnl)}" data-field="upnl">{fmt_money(upnl)} '
            f'({fmt_pct(h["unrealized_pnl_pct"])})</td>'
            f'<td class="muted" data-field="src">{src}</td>'
            "</tr>"
        )
    if not rows:
        rows.append(f'<tr><td colspan="8" class="muted">{empty_msg}</td></tr>')
    return "".join(rows)



def render_pnl_svg(hist: dict, metric: str | None = None) -> str:
    """Pre-render compare chart SVG so it is visible even if JS fails.

    Default metric is P&L % (each series normalized to its own start).
    Uses full history (ALL timeframe) so no-JS viewers see every mark.
    """
    series = (hist or {}).get("series") or {}
    metric = metric or (hist or {}).get("default_metric") or "pnl_pct"

    def y_value(p: dict) -> float | None:
        try:
            if metric == "pnl_pct":
                if "pnl_pct" in p:
                    return float(p["pnl_pct"])
                start = float(p.get("starting_capital") or 0.0)
                nav = float(p.get("nav") or 0.0)
                return ((nav / start) - 1.0) * 100.0 if start else 0.0
            if metric == "nav_index":
                if "nav_index" in p:
                    return float(p["nav_index"])
                start = float(p.get("starting_capital") or 0.0)
                nav = float(p.get("nav") or 0.0)
                return (nav / start) * 100.0 if start else 100.0
            if metric == "nav":
                return float(p["nav"])
            return float(p["pnl"])
        except Exception:
            return None

    def pts(name):
        out = []
        for p in series.get(name) or []:
            try:
                dt = datetime.fromisoformat(p["ts"])
            except Exception:
                continue
            y = y_value(p)
            if y is None:
                continue
            out.append((dt.timestamp(), float(y), p["ts"]))
        out.sort()
        return out

    hh = pts("household")
    ah = pts("active_household")
    # SPY off by default; JS toggle can add it. Pre-render matches default view.
    allp = hh + ah
    W, H = 1000, 280
    pad = {"l": 64, "r": 16, "t": 16, "b": 40}
    iw, ih = W - pad["l"] - pad["r"], H - pad["t"] - pad["b"]
    if not allp:
        return (
            '<text x="500" y="140" text-anchor="middle" class="axis-label">'
            "No history yet. History will fill in as daily marks run.</text>"
        )
    t_min = min(p[0] for p in allp)
    t_max = max(p[0] for p in allp)
    y_min = min(p[1] for p in allp)
    y_max = max(p[1] for p in allp)
    if metric in ("pnl", "pnl_pct"):
        y_min = min(y_min, 0.0)
        y_max = max(y_max, 0.0)
    if metric == "nav_index":
        y_min = min(y_min, 100.0)
        y_max = max(y_max, 100.0)
    if t_max == t_min:
        t_max = t_min + 1
    y_pad = (y_max - y_min) * 0.08 or 1.0
    y_min -= y_pad
    y_max += y_pad

    def x(t):
        return pad["l"] + (t - t_min) / (t_max - t_min) * iw

    def y(v):
        return pad["t"] + (y_max - v) / (y_max - y_min) * ih

    def fmt_lab(v: float) -> str:
        if metric == "pnl_pct":
            return f"{v:+.1f}%"
        if metric == "nav_index":
            return f"{v:.1f}"
        if abs(v) >= 1000:
            return f"${v/1000:.1f}k"
        return f"${v:.0f}"

    parts = []
    for i in range(6):
        v = y_min + (y_max - y_min) * i / 5
        yy = y(v)
        parts.append(
            f'<line class="grid-line" x1="{pad["l"]}" y1="{yy:.2f}" x2="{W - pad["r"]}" y2="{yy:.2f}" />'
        )
        parts.append(
            f'<text class="axis-label" x="{pad["l"] - 8}" y="{yy + 4:.2f}" text-anchor="end">{fmt_lab(v)}</text>'
        )
    zero_ref = 0.0 if metric in ("pnl", "pnl_pct") else (100.0 if metric == "nav_index" else None)
    if zero_ref is not None and y_min < zero_ref < y_max:
        zy = y(zero_ref)
        parts.append(
            f'<line class="zero-line" x1="{pad["l"]}" y1="{zy:.2f}" x2="{W - pad["r"]}" y2="{zy:.2f}" />'
        )
    parts.append(
        f'<line class="axis" x1="{pad["l"]}" y1="{pad["t"]}" x2="{pad["l"]}" y2="{H - pad["b"]}" />'
    )
    parts.append(
        f'<line class="axis" x1="{pad["l"]}" y1="{H - pad["b"]}" x2="{W - pad["r"]}" y2="{H - pad["b"]}" />'
    )
    label_src = hh if hh else ah
    for t, v, _ts in (label_src[0], label_src[len(label_src) // 2], label_src[-1]) if label_src else []:
        d = datetime.fromtimestamp(t, TZ)
        lab = d.strftime("%m/%d %H:%M")
        parts.append(
            f'<text class="axis-label" x="{x(t):.2f}" y="{H - 12}" text-anchor="middle">{lab}</text>'
        )

    def path(pts, cls):
        if not pts:
            return ""
        d = " ".join(
            (("M" if i == 0 else "L") + f"{x(t):.2f} {y(v):.2f}")
            for i, (t, v, _) in enumerate(pts)
        )
        return f'<path class="{cls}" d="{d}" />'

    def dots(pts, dcls, r=3.2):
        return "".join(
            f'<circle class="dot {dcls}" cx="{x(t):.2f}" cy="{y(v):.2f}" r="{r}" />'
            for t, v, _ in pts
        )

    parts.append(path(hh, "line-hh"))
    parts.append(path(ah, "line-ah"))
    parts.append(dots(hh, "dot-hh"))
    parts.append(dots(ah, "dot-ah"))
    return "\n".join(parts)




def strategy_section() -> str:
    """Render the current rules-driven strategy summary for both sleeves."""
    eq_rules = load_json(EQUITY_RULES)
    cr_rules = load_json(CRYPTO_RULES)
    eq_uni = load_json(EQUITY_UNIVERSE)
    cr_uni = load_json(CRYPTO_UNIVERSE)

    def pct(value, default=0.0):
        return f"{float(value if value is not None else default) * 100:.0f}%"

    def days(rule_set, key, default):
        signal = rule_set.get("signal", {})
        return int(signal.get(key, default))

    def not_deeply_negative(rule_set):
        threshold = rule_set.get("signal", {}).get("secondary_min_return", -0.20)
        return f"not deeply negative (above {float(threshold) * 100:.0f}%)"

    eq_signal = eq_rules.get("strategy_name", "simple_momentum_rs")
    eq_cadence = eq_rules.get("rebalance", {}).get("cadence", "weekly")
    eq_benchmark = eq_rules.get("rebalance", {}).get(
        "benchmark", eq_uni.get("benchmark", "SPY")
    )
    eq_caps = eq_rules.get("position_caps", {})
    tech_names = eq_caps.get(
        "tech_megacap_tickers", ["AAPL", "MSFT", "NVDA"]
    )
    tech_names_text = "+".join(str(t) for t in tech_names)

    cr_signal = cr_rules.get("strategy_name", "simple_momentum_rs_crypto")
    cr_cadence = cr_rules.get("rebalance", {}).get("cadence", "weekly")
    cr_benchmark = cr_rules.get("rebalance", {}).get(
        "benchmark", cr_uni.get("benchmark", "BTC-USD")
    )
    crypto_assets = [
        str(ticker).removesuffix("-USD") for ticker in cr_uni.get("spot", [])
    ]
    crypto_assets_text = ", ".join(crypto_assets) or "the configured crypto universe"

    rb = (eq_rules.get("rebalance") or {}).get("rank_buffer") or {}
    if rb.get("enabled"):
        buffer_text = (
            f" A top-{int(rb.get('hold_if_rank_at_most') or 10)} rank buffer is on: "
            f"keep a holding while it stays in that band, and fill open slots from the "
            f"top {int(rb.get('buy_from_top') or 8)}."
        )
    else:
        buffer_text = ""

    return f"""
  <section id="current-strategy">
    <h2>Current strategy <span class="tag tag-momentum">momentum</span></h2>
    <ul class="caps">
      <li><strong>Momentum equity:</strong> <code>{escape(str(eq_signal))}</code> uses simple momentum / relative strength to rank liquid US ETFs and a short mega-cap list on about a 3-month total return ({days(eq_rules, 'primary_trading_days', 63)} trading days), with a 12-month sanity check that is {not_deeply_negative(eq_rules)}. It is long-only. {str(eq_cadence).capitalize()} rebalance proposals are made Monday; marks between weeks are not trades.{buffer_text} Caps are {pct(eq_caps.get('max_single_name_pct'), 0.15)} per name, {pct(eq_caps.get('max_sector_etf_sleeve_pct'), 0.40)} per sector sleeve, and combined {escape(tech_names_text)} is capped at {pct(eq_caps.get('max_tech_megacap_sleeve_pct'), 0.30)} of equity NAV. Benchmark {escape(str(eq_benchmark))}. Paper only. Paper decides trades and rule changes from research and updates Jordan afterward; Jordan can still override.</li>
      <li><strong>Momentum crypto:</strong> This is a separate sleeve and cash book using <code>{escape(str(cr_signal))}</code>, a similar {str(cr_cadence)} momentum screen on {escape(crypto_assets_text)}, with the same roughly 3-month signal and 12-month sanity check that is {not_deeply_negative(cr_rules)}. Its benchmark is {escape(str(cr_benchmark))} (BTC), with its own caps: {pct(cr_rules.get('position_caps', {}).get('max_single_name_pct'), 0.25)} per name, {pct(cr_rules.get('position_caps', {}).get('max_invested_pct'), 0.80)} invested maximum, and {pct(cr_rules.get('position_caps', {}).get('min_cash_pct'), 0.20)} minimum cash.</li>
      <li><strong>Why this method (now):</strong> It suits a paper experiment with weekly review and low turnover, and is easy to compare with SPY and BTC. The chart vs B&amp;H toggle and the Versus buy-and-hold cards track buy-and-hold baselines (SPY $100k, BTC $25k, stacked household $125k) against momentum and the active sleeve. A 50/50 SPY+BTC buy-and-hold ($125k) is a second household baseline.</li>
      <li><strong>Active equity (rule v8, 2026-10-20):</strong> daily-bar EMA trend. Long when EMA10 is above EMA30 on daily closes and price is above EMA30. Evaluated once a day at the 3:23 PM ET refresh; the 11:23 run only marks. Exit when the trend breaks, but only after a 3 trading day minimum hold, except a hard stop at -8% from entry. Max 4 equity fills per day. Caps unchanged: 15% per name, 20% cash floor, 8 positions, 30% AAPL+MSFT+NVDA.</li>
      <li><strong>Active crypto (rule v7):</strong> 60% BTC core, 15m signals off, 4h satellite not built.</li>
      <li><strong>Note:</strong> Active auto-books paper fills on signal. It does not replace momentum unless research plus standing order (or a Jordan override) says so.</li>
    </ul>
    <p class="blurb">For approved strategy changes, see <a href="./changelog.html">the strategy change log</a>.</p>
  </section>
"""


def changelog_section() -> str:
    """Link to strategy changelog plus latest entry title."""
    path = ROOT / "STRATEGY_CHANGELOG.md"
    latest_title = "No strategy tweaks logged yet."
    if path.exists():
        text = path.read_text()
        for line in text.splitlines():
            if line.startswith("## "):
                latest_title = line[3:].strip()
                break
    return f"""
  <section id="strategy-changes">
    <h2>Strategy changes</h2>
    <p class="blurb">Approved rule and signal tweaks, including the observation and decision logic behind each change. Latest: <strong>{latest_title}</strong></p>
    <p class="blurb"><a href="./changelog.html">Open full strategy change log</a> (also on GitHub under docs/STRATEGY_CHANGELOG.md).</p>
  </section>
"""

def strategy_and_changelog_row() -> str:
    return f'<div class="strategy-row">\n{strategy_section()}{changelog_section()}\n</div>\n'


def architecture_section() -> str:
    """Embed architecture diagram (PNG preferred, SVG fallback)."""
    png_path = REPORTS / "architecture.png"
    svg_path = REPORTS / "architecture.svg"
    blurb = (
        "How Paper runs the simulated book: chat approval, locked rules, local ledger, "
        "weekly mark, yfinance prices, reports, then GitHub Pages. Crypto is a separate "
        "booked sleeve under sleeves/crypto/. It is never mixed into the equity momentum rank."
    )
    if png_path.exists():
        import base64

        b64 = base64.b64encode(png_path.read_bytes()).decode("ascii")
        img = (
            f'<img class="arch-img" alt="Paper portfolio system architecture flowchart" '
            f'src="data:image/png;base64,{b64}"/>'
        )
    elif svg_path.exists():
        img = f'<div class="arch-svg-wrap">{svg_path.read_text()}</div>'
    else:
        img = '<p class="blurb">Architecture diagram not found in reports/.</p>'
    return f"""
  <section>
    <h2>System architecture</h2>
    <p class="blurb">{blurb}</p>
    {img}
  </section>
"""



def parse_et_dt(iso_ts: str | None) -> datetime | None:
    if not iso_ts:
        return None
    try:
        dt = datetime.fromisoformat(iso_ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TZ)
        else:
            dt = dt.astimezone(TZ)
        return dt
    except Exception:
        return None


def ledger_nav(entry: dict) -> float | None:
    """NAV from init/mark/trade_batch ledger lines."""
    if entry.get("type") == "trade_batch":
        raw = entry.get("nav_after", entry.get("nav"))
    else:
        raw = entry.get("nav")
    if raw is None:
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def sleeve_pnl_series(
    ledger_path: Path,
    starting_capital: float,
    portfolio_path: Path | None = None,
) -> list[dict]:
    """Time series of sleeve NAV and P&L from ledger (+ optional current portfolio)."""
    by_ts: dict[str, dict] = {}

    def add_point(ts: str, nav: float) -> None:
        nav_r = round(float(nav), 2)
        pnl = round(nav_r - starting_capital, 2)
        if abs(pnl) < 0.005:
            pnl = 0.0
        by_ts[ts] = {
            "ts": ts,
            "nav": nav_r,
            "pnl": pnl,
            "starting_capital": float(starting_capital),
        }

    if ledger_path.exists():
        for line in ledger_path.read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if entry.get("type") not in LEDGER_PNL_TYPES:
                continue
            ts = entry.get("ts")
            nav = ledger_nav(entry)
            if not ts or nav is None:
                continue
            add_point(str(ts), nav)

    # Seed at least a start point from starting capital if empty
    if not by_ts:
        seed_ts = None
        if portfolio_path and portfolio_path.exists():
            try:
                pf = load_json(portfolio_path)
                seed_ts = pf.get("as_of")
            except Exception:
                seed_ts = None
        if not seed_ts:
            seed_ts = datetime.now(TZ).isoformat(timespec="seconds")
        add_point(str(seed_ts), float(starting_capital))

    # Optionally append current portfolio as_of if newer than last ledger line
    if portfolio_path and portfolio_path.exists():
        try:
            pf = load_json(portfolio_path)
            pf_ts = pf.get("as_of")
            pf_nav = pf.get("nav")
            if pf_ts is not None and pf_nav is not None:
                last_ts = max(by_ts.keys()) if by_ts else None
                last_dt = parse_et_dt(last_ts) if last_ts else None
                pf_dt = parse_et_dt(str(pf_ts))
                if pf_dt is not None and (last_dt is None or pf_dt > last_dt):
                    add_point(str(pf_ts), float(pf_nav))
                elif last_ts is None:
                    add_point(str(pf_ts), float(pf_nav))
        except Exception:
            pass

    def sort_key(ts: str):
        dt = parse_et_dt(ts)
        return dt or datetime.min.replace(tzinfo=TZ)

    return [by_ts[k] for k in sorted(by_ts.keys(), key=sort_key)]


def align_household_series(
    equity: list[dict],
    crypto: list[dict],
    equity_start: float,
    crypto_start: float,
) -> list[dict]:
    """Align sleeve series on unique timestamps with carry-forward NAVs."""
    hh_start = float(equity_start) + float(crypto_start)
    eq_map = {p["ts"]: p for p in equity}
    cr_map = {p["ts"]: p for p in crypto}
    all_ts = set(eq_map) | set(cr_map)

    def sort_key(ts: str):
        dt = parse_et_dt(ts)
        return dt or datetime.min.replace(tzinfo=TZ)

    ordered = sorted(all_ts, key=sort_key)
    if not ordered:
        # Seed household at combined start
        ts = datetime.now(TZ).isoformat(timespec="seconds")
        return [
            {
                "ts": ts,
                "nav": round(hh_start, 2),
                "pnl": 0.0,
                "equity_nav": round(equity_start, 2),
                "crypto_nav": round(crypto_start, 2),
                "starting_capital": round(hh_start, 2),
            }
        ]

    latest_eq = float(equity_start)
    latest_cr = float(crypto_start)
    # If we have points before first timestamp, start from capital;
    # once we see a sleeve point, carry forward.
    out: list[dict] = []
    for ts in ordered:
        if ts in eq_map:
            latest_eq = float(eq_map[ts]["nav"])
        if ts in cr_map:
            latest_cr = float(cr_map[ts]["nav"])
        nav = round(latest_eq + latest_cr, 2)
        pnl = round(nav - hh_start, 2)
        if abs(pnl) < 0.005:
            pnl = 0.0
        out.append(
            {
                "ts": ts,
                "nav": nav,
                "pnl": pnl,
                "equity_nav": round(latest_eq, 2),
                "crypto_nav": round(latest_cr, 2),
                "starting_capital": round(hh_start, 2),
            }
        )
    return out


def benchmark_bh_series(
    ledger: Path,
    portfolio: Path,
    aligned_points: list[dict],
    starting_capital: float,
    *,
    yf_ticker: str,
    ledger_price_key: str,
    price_field: str,
    label: str,
) -> tuple[list[dict], str | None]:
    """Build a 100% invested buy-and-hold baseline aligned to target timestamps.

    Returns (series, optional_flat_note). Merges ledger/portfolio marks with
    yfinance history. Baseline price_0 is the last price at or before the first
    target timestamp. Distinct from the Monday scorecard SPY-at-80% shadow.
    """
    target_dts = []
    for point in aligned_points:
        dt = parse_et_dt(str(point.get("ts")))
        if dt is not None:
            target_dts.append((dt, str(point["ts"])))
    if not target_dts:
        return [], None

    prices: dict[datetime, float] = {}

    def add_price(ts, raw_price) -> None:
        try:
            dt = parse_et_dt(str(ts))
            price = float(raw_price)
        except (TypeError, ValueError):
            return
        if dt is not None and price > 0:
            prices[dt] = price

    if ledger.exists():
        for line in ledger.read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if entry.get("type") == "mark" and entry.get(ledger_price_key) is not None:
                add_price(entry.get("ts"), entry.get(ledger_price_key))

    if portfolio.exists():
        try:
            pf = load_json(portfolio)
            portfolio_price = pf.get(ledger_price_key, pf.get("bench_last_close"))
            if portfolio_price is not None:
                add_price(pf.get("as_of"), portfolio_price)
        except Exception:
            pass

    ordered_targets = sorted(target_dts)
    first_target = ordered_targets[0][0]
    last_target = ordered_targets[-1][0]

    def merge_yfinance_history(*, interval: str = "1d") -> None:
        try:
            kwargs = dict(
                start=(first_target - timedelta(days=7)).date().isoformat(),
                end=(last_target + timedelta(days=2)).date().isoformat(),
                auto_adjust=True,
            )
            if interval != "1d":
                kwargs["interval"] = interval
            history = yf.Ticker(yf_ticker).history(**kwargs)
            if history is None or history.empty:
                return
            for idx, row in history.iterrows():
                close = row.get("Close")
                if close is None:
                    continue
                try:
                    dt = idx.to_pydatetime() if hasattr(idx, "to_pydatetime") else idx
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=TZ)
                    else:
                        dt = dt.astimezone(TZ)
                    add_price(dt.isoformat(), close)
                except (TypeError, ValueError, AttributeError):
                    continue
        except Exception as e:
            print(
                f"WARN: {label} baseline history failed ({interval}): {e}",
                file=sys.stderr,
            )

    merge_yfinance_history(interval="1d")
    if first_target.date() == last_target.date():
        merge_yfinance_history(interval="1h")
        if len({dt.date() for dt in prices}) <= 1:
            merge_yfinance_history(interval="60m")

    if not prices:
        return [], None
    ordered_prices = sorted(prices.items())
    at_or_before = [(dt, price) for dt, price in ordered_prices if dt <= first_target]
    if at_or_before:
        price_0 = at_or_before[-1][1]
    else:
        price_0 = ordered_prices[0][1]

    out = []
    price_idx = 0
    current_price = price_0
    start = float(starting_capital)
    for target_dt, target_ts in ordered_targets:
        while price_idx < len(ordered_prices) and ordered_prices[price_idx][0] <= target_dt:
            current_price = ordered_prices[price_idx][1]
            price_idx += 1
        nav = start * (current_price / price_0)
        out.append(
            {
                "ts": target_ts,
                "nav": round(nav, 2),
                "pnl": round(nav - start, 2),
                price_field: round(current_price, 4),
                "starting_capital": start,
            }
        )

    flat_note = None
    if out:
        pnls = [abs(float(p.get("pnl") or 0.0)) for p in out]
        pxes = [float(p.get(price_field) or 0.0) for p in out]
        if max(pnls) < 0.02 and (max(pxes) - min(pxes) < 0.02):
            flat_note = (
                f"{label} baseline is flat until {label} moves from the start print "
                f"(${price_0:.2f})."
            )
    return out, flat_note


def spy_pnl_series(
    equity_ledger: Path,
    equity_portfolio: Path,
    aligned_points: list[dict],
    equity_start: float,
) -> tuple[list[dict], str | None]:
    """SPY buy-and-hold at 100% invested from experiment start ($100k equity B&H)."""
    return benchmark_bh_series(
        equity_ledger,
        equity_portfolio,
        aligned_points,
        equity_start,
        yf_ticker="SPY",
        ledger_price_key="spy_last_close",
        price_field="spy_px",
        label="SPY",
    )


def btc_pnl_series(
    crypto_ledger: Path,
    crypto_portfolio: Path,
    aligned_points: list[dict],
    crypto_start: float,
) -> tuple[list[dict], str | None]:
    """BTC buy-and-hold at 100% invested from experiment start ($25k crypto B&H)."""
    return benchmark_bh_series(
        crypto_ledger,
        crypto_portfolio,
        aligned_points,
        crypto_start,
        yf_ticker="BTC-USD",
        ledger_price_key="btc_last_close",
        price_field="btc_px",
        label="BTC",
    )


def household_bh_series(
    spy: list[dict],
    btc: list[dict],
    equity_start: float,
    crypto_start: float,
) -> list[dict]:
    """Stack equity SPY B&H + crypto BTC B&H into a $125k household buy-and-hold."""
    return align_household_series(spy, btc, equity_start, crypto_start)



def bh_5050_series(
    household_bh: list[dict],
    equity_start: float,
    crypto_start: float,
    capital: float = 125000.0,
) -> list[dict]:
    """50/50 SPY+BTC buy-and-hold at $125k (added 2026-10-20).

    Reuses the aligned SPY and BTC B&H legs from household_bh (equity_nav is
    SPY B&H on equity_start, crypto_nav is BTC B&H on crypto_start) and rescales
    each leg to half of capital. No rebalancing.
    """
    half = capital / 2.0
    out = []
    for p in household_bh:
        try:
            eq = float(p["equity_nav"]) / float(equity_start)
            cr = float(p["crypto_nav"]) / float(crypto_start)
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            continue
        nav = round(half * eq + half * cr, 2)
        out.append({
            "ts": p["ts"],
            "nav": nav,
            "pnl": round(nav - capital, 2),
            "spy_leg": round(half * eq, 2),
            "btc_leg": round(half * cr, 2),
            "starting_capital": round(capital, 2),
        })
    return out


def enrich_pct_fields(points: list[dict]) -> list[dict]:
    """Add pnl_pct (0 at start) and nav_index (100 at start) from starting_capital."""
    out: list[dict] = []
    for p in points:
        row = dict(p)
        start = float(row.get("starting_capital") or 0.0)
        nav = float(row.get("nav") or 0.0)
        if start > 0:
            pnl_pct = (nav / start - 1.0) * 100.0
            nav_index = (nav / start) * 100.0
        else:
            pnl_pct = 0.0
            nav_index = 100.0
        if abs(pnl_pct) < 1e-9:
            pnl_pct = 0.0
        if abs(nav_index - 100.0) < 1e-9:
            nav_index = 100.0
        row["pnl_pct"] = round(pnl_pct, 6)
        row["nav_index"] = round(nav_index, 6)
        out.append(row)
    return out


def persist_active_pnl_history(
    household: list[dict],
    equity: list[dict],
    crypto: list[dict],
) -> None:
    """Append latest active household mark to sleeves/active/state/pnl_history.jsonl.

    Seeds the file from existing series when missing so rebuilds keep a durable
    household trail even if sleeve ledgers are sparse.
    """
    ACTIVE_STATE.mkdir(parents=True, exist_ok=True)
    existing_ts: set[str] = set()
    if ACTIVE_PNL_HISTORY.exists():
        for line in ACTIVE_PNL_HISTORY.read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            ts = entry.get("ts")
            if ts:
                existing_ts.add(str(ts))

    def sort_key(ts: str):
        dt = parse_et_dt(ts)
        return dt or datetime.min.replace(tzinfo=TZ)

    # Seed from full household series if file is empty.
    to_write: list[dict] = []
    if not existing_ts:
        for p in household:
            ts = str(p.get("ts") or "")
            if not ts:
                continue
            to_write.append(
                {
                    "ts": ts,
                    "nav": p.get("nav"),
                    "pnl": p.get("pnl"),
                    "pnl_pct": p.get("pnl_pct"),
                    "nav_index": p.get("nav_index"),
                    "equity_nav": p.get("equity_nav"),
                    "crypto_nav": p.get("crypto_nav"),
                    "starting_capital": p.get("starting_capital"),
                    "equity_points": len(equity),
                    "crypto_points": len(crypto),
                    "source": "seed_from_ledgers",
                }
            )
            existing_ts.add(ts)

    # Always append latest household point if new.
    if household:
        latest = household[-1]
        ts = str(latest.get("ts") or "")
        if ts and ts not in existing_ts:
            to_write.append(
                {
                    "ts": ts,
                    "nav": latest.get("nav"),
                    "pnl": latest.get("pnl"),
                    "pnl_pct": latest.get("pnl_pct"),
                    "nav_index": latest.get("nav_index"),
                    "equity_nav": latest.get("equity_nav"),
                    "crypto_nav": latest.get("crypto_nav"),
                    "starting_capital": latest.get("starting_capital"),
                    "equity_points": len(equity),
                    "crypto_points": len(crypto),
                    "source": "dashboard_rebuild",
                }
            )
            existing_ts.add(ts)

    if not to_write:
        return
    to_write.sort(key=lambda r: sort_key(str(r.get("ts") or "")))
    with ACTIVE_PNL_HISTORY.open("a") as f:
        for row in to_write:
            f.write(json.dumps(row, separators=(",", ":")) + "\n")


def build_pnl_history(
    equity_ledger: Path,
    crypto_ledger: Path,
    equity_portfolio: Path,
    crypto_portfolio: Path,
    equity_start: float = 100000.0,
    crypto_start: float = 25000.0,
    active_equity_ledger: Path | None = None,
    active_crypto_ledger: Path | None = None,
    active_equity_portfolio: Path | None = None,
    active_crypto_portfolio: Path | None = None,
    active_equity_start: float = 100000.0,
    active_crypto_start: float = 25000.0,
) -> dict:
    """Build momentum + active household P&L series for the compare chart."""
    eq_start = equity_start
    cr_start = crypto_start
    if equity_portfolio.exists():
        try:
            eq_start = float(load_json(equity_portfolio).get("starting_capital", equity_start))
        except Exception:
            pass
    if crypto_portfolio.exists():
        try:
            cr_start = float(load_json(crypto_portfolio).get("starting_capital", crypto_start))
        except Exception:
            pass

    equity = enrich_pct_fields(sleeve_pnl_series(equity_ledger, eq_start, equity_portfolio))
    crypto = enrich_pct_fields(sleeve_pnl_series(crypto_ledger, cr_start, crypto_portfolio))
    household = enrich_pct_fields(
        align_household_series(equity, crypto, eq_start, crypto_start)
    )
    spy, spy_flat_note = spy_pnl_series(equity_ledger, equity_portfolio, household, eq_start)
    spy = enrich_pct_fields(spy)
    btc, btc_flat_note = btc_pnl_series(crypto_ledger, crypto_portfolio, household, cr_start)
    btc = enrich_pct_fields(btc)
    household_bh = enrich_pct_fields(
        household_bh_series(spy, btc, eq_start, cr_start)
    )
    bh_5050 = enrich_pct_fields(bh_5050_series(household_bh, eq_start, cr_start))

    ae_ledger = active_equity_ledger or ACTIVE_EQUITY_LEDGER
    ac_ledger = active_crypto_ledger or ACTIVE_CRYPTO_LEDGER
    ae_portfolio = active_equity_portfolio or ACTIVE_EQUITY_PORTFOLIO
    ac_portfolio = active_crypto_portfolio or ACTIVE_CRYPTO_PORTFOLIO
    ae_start = active_equity_start
    ac_start = active_crypto_start
    if ae_portfolio.exists():
        try:
            ae_start = float(load_json(ae_portfolio).get("starting_capital", ae_start))
        except Exception:
            pass
    if ac_portfolio.exists():
        try:
            ac_start = float(load_json(ac_portfolio).get("starting_capital", ac_start))
        except Exception:
            pass

    active_equity = enrich_pct_fields(sleeve_pnl_series(ae_ledger, ae_start, ae_portfolio))
    active_crypto = enrich_pct_fields(sleeve_pnl_series(ac_ledger, ac_start, ac_portfolio))
    active_household = enrich_pct_fields(
        align_household_series(active_equity, active_crypto, ae_start, ac_start)
    )
    persist_active_pnl_history(active_household, active_equity, active_crypto)

    active_start_ts = active_household[0]["ts"] if active_household else None
    active_start_date = None
    if active_start_ts:
        d = parse_et_date(active_start_ts)
        active_start_date = d.isoformat() if d else str(active_start_ts)[:10]

    note_parts = []
    if min(len(equity), len(crypto), len(household)) < 2:
        note_parts.append("Momentum history will fill in as daily marks run.")
    if active_start_date:
        note_parts.append(f"Active series starts {active_start_date}.")
    if len(active_household) < 20:
        note_parts.append(
            "Active history is short until more marks accumulate."
        )
    if spy_flat_note:
        note_parts.append(spy_flat_note)
    if btc_flat_note:
        note_parts.append(btc_flat_note)
    note_parts.append(
        "Buy-and-hold baselines: equity SPY 100% ($100k), crypto BTC 100% ($25k), "
        "household = stacked SPY+BTC ($125k), plus a 50/50 SPY+BTC B&H ($62.5k each, $125k). Distinct from Monday SPY-at-80% shadow."
    )
    note = " ".join(note_parts) if note_parts else None

    return {
        "as_of": datetime.now(TZ).isoformat(timespec="seconds"),
        "currency": "USD",
        "default_metric": "pnl_pct",
        "default_view": "household",
        "default_show_spy": False,
        "default_show_bh": False,
        "starting_capital": {
            "equity": round(eq_start, 2),
            "crypto": round(cr_start, 2),
            "household": round(eq_start + cr_start, 2),
            "active_equity": round(ae_start, 2),
            "active_crypto": round(ac_start, 2),
            "active_household": round(ae_start + ac_start, 2),
            "spy": round(eq_start, 2),
            "btc": round(cr_start, 2),
            "household_bh": round(eq_start + cr_start, 2),
            "bh_5050": 125000.0,
        },
        "counts": {
            "equity": len(equity),
            "crypto": len(crypto),
            "household": len(household),
            "spy": len(spy),
            "btc": len(btc),
            "household_bh": len(household_bh),
            "bh_5050": len(bh_5050),
            "active_equity": len(active_equity),
            "active_crypto": len(active_crypto),
            "active_household": len(active_household),
        },
        "series": {
            "equity": equity,
            "crypto": crypto,
            "household": household,
            "spy": spy,
            "btc": btc,
            "household_bh": household_bh,
            "bh_5050": bh_5050,
            "active_equity": active_equity,
            "active_crypto": active_crypto,
            "active_household": active_household,
        },
        "active_start": active_start_date,
        "note": note,
    }



# ---------------------------------------------------------------------------
# Trade history (read-only; rebuilt from all four ledgers on every run)
# ---------------------------------------------------------------------------
TRADE_BOOKS = [
    ("mom-eq", "Momentum equity", EQUITY_LEDGER, "tag-momentum"),
    ("mom-cr", "Momentum crypto", CRYPTO_LEDGER, "tag-momentum"),
    ("act-eq", "Active equity", ACTIVE_EQUITY_LEDGER, "tag-active"),
    ("act-cr", "Active crypto", ACTIVE_CRYPTO_LEDGER, "tag-active"),
]


def _fill_rows_from_entry(entry: dict) -> list[dict]:
    """Return fill dicts from one ledger line (trade_batch or single-trade shapes)."""
    fills = entry.get("fills")
    if isinstance(fills, list):
        return [f for f in fills if isinstance(f, dict)]
    if entry.get("type") in ("trade", "fill") and entry.get("ticker"):
        return [entry]
    return []


def collect_trade_history() -> list[dict]:
    """All booked fills across momentum and active ledgers. Never writes anything."""
    trades: list[dict] = []
    for key, label, path, _tag in TRADE_BOOKS:
        try:
            if not path.exists():
                continue
            lines = path.read_text().splitlines()
        except Exception as e:  # pragma: no cover - defensive
            print(f"WARN: trade history could not read {path}: {e}", file=sys.stderr)
            continue
        for seq, line in enumerate(lines):
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except Exception:
                continue
            if not isinstance(entry, dict):
                continue
            fills = _fill_rows_from_entry(entry)
            if not fills:
                continue
            ts_raw = entry.get("ts") or ""
            try:
                dt = datetime.fromisoformat(str(ts_raw))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=TZ)
                dt = dt.astimezone(TZ)
            except Exception:
                dt = None
            batch_note = entry.get("note") or entry.get("approval") or ""
            source = entry.get("source") or ""
            scaled = entry.get("scaled") if isinstance(entry.get("scaled"), dict) else None
            for i, f in enumerate(fills):
                try:
                    qty = float(f.get("shares", f.get("qty", 0)) or 0)
                    price = float(f.get("price", 0) or 0)
                except (TypeError, ValueError):
                    continue
                notional = f.get("dollars", f.get("notional"))
                try:
                    notional = float(notional) if notional is not None else round(qty * price, 2)
                except (TypeError, ValueError):
                    notional = round(qty * price, 2)
                note = f.get("note") or f.get("reason") or batch_note
                ticker = str(f.get("ticker") or f.get("symbol") or "?")
                if scaled and scaled.get("ticker") == ticker:
                    note = (
                        f"Scaled from {scaled.get('proposed_shares')} to {scaled.get('booked_shares')} "
                        f"to hold the cash floor. " + (note or "")
                    ).strip()
                trades.append(
                    {
                        "book": key,
                        "book_label": label,
                        "ts": ts_raw,
                        "dt": dt,
                        "seq": (seq, i),
                        "side": str(f.get("side") or "").upper(),
                        "ticker": ticker,
                        "qty": qty,
                        "price": price,
                        "notional": notional,
                        "note": note,
                        "source": source,
                    }
                )
    epoch = datetime(1970, 1, 1, tzinfo=TZ)
    # Newest first; within a batch keep ledger fill order.
    trades.sort(key=lambda t: (t["dt"] or epoch, t["seq"][0], -t["seq"][1]), reverse=True)
    return trades


def _fmt_trade_qty(q: float) -> str:
    if abs(q - round(q)) < 1e-9:
        return f"{int(round(q)):,}"
    return f"{q:,.6f}".rstrip("0").rstrip(".")


def _fmt_trade_price(p: float) -> str:
    if p >= 1000:
        return f"${p:,.2f}"
    s = f"{p:,.4f}".rstrip("0")
    if len(s.split(".")[-1]) < 2:
        s = f"{p:,.2f}"
    return f"${s}"


def trade_history_section() -> str:
    """Compact, filterable trade history table. Plain string (no f-string braces in JS)."""
    try:
        trades = collect_trade_history()
    except Exception as e:  # never break the dashboard build
        print(f"WARN: trade history failed: {e}", file=sys.stderr)
        trades = []
    counts = {k: 0 for k, *_ in TRADE_BOOKS}
    for t in trades:
        counts[t["book"]] = counts.get(t["book"], 0) + 1
    tags = {k: tag for k, _l, _p, tag in TRADE_BOOKS}
    rows = []
    for t in trades:
        when = t["dt"].strftime("%Y-%m-%d %H:%M") if t["dt"] else escape(str(t["ts"]))
        side_cls = "pos" if t["side"] == "BUY" else ("neg" if t["side"] == "SELL" else "muted")
        note = str(t["note"] or "")
        title = note + (f" (source: {t['source']})" if t["source"] else "")
        rows.append(
            f'<tr data-book="{t["book"]}">'
            f'<td class="th-when">{when}</td>'
            f'<td><span class="tag {tags.get(t["book"], "")} th-book">{escape(t["book_label"])}</span></td>'
            f'<td class="{side_cls} th-side">{escape(t["side"])}</td>'
            f'<td class="ticker">{escape(t["ticker"])}</td>'
            f'<td class="num">{_fmt_trade_qty(t["qty"])}</td>'
            f'<td class="num">{_fmt_trade_price(t["price"])}</td>'
            f'<td class="num">{fmt_money(t["notional"])}</td>'
            f'<td class="muted th-note" title="{escape(title)}">{escape(note)}</td>'
            "</tr>"
        )
    if not rows:
        rows.append('<tr><td colspan="8" class="muted">No trades booked yet.</td></tr>')
    buttons = [
        f'<button type="button" class="pnl-toggle th-filter" data-book="all" aria-pressed="true">All ({len(trades)})</button>'
    ]
    for key, label, _p, _t in TRADE_BOOKS:
        buttons.append(
            f'<button type="button" class="pnl-toggle th-filter" data-book="{key}" aria-pressed="false">'
            f"{escape(label)} ({counts.get(key, 0)})</button>"
        )
    style = """
<style>
  #trade-history > details > summary { cursor: pointer; list-style: none; }
  #trade-history > details > summary::-webkit-details-marker { display: none; }
  #trade-history > details > summary h2 { display: inline-block; margin: 0; }
  #trade-history > details > summary .th-caret { color: var(--muted); font-size: 0.8rem; margin-left: 8px; }
  #trade-history > details[open] > summary .th-caret-closed { display: none; }
  #trade-history > details:not([open]) > summary .th-caret-open { display: none; }
  #trade-history .th-toolbar { display: flex; flex-wrap: wrap; gap: 6px; margin: 12px 0 10px; }
  #trade-history .th-filter { font-size: 0.78rem; padding: 4px 10px; min-width: 0; font-weight: 500; background: transparent; color: var(--muted); }
  #trade-history .th-filter[aria-pressed="true"] { background: #243044; color: var(--accent); border-color: #5a6a83; }
  #trade-history .th-scroll { max-height: 360px; overflow: auto; border: 1px solid var(--panel-border); border-radius: 8px; }
  #trade-history table { font-size: 0.82rem; }
  #trade-history th, #trade-history td { padding: 5px 8px; white-space: nowrap; }
  #trade-history thead th { position: sticky; top: 0; background: var(--panel); z-index: 1; }
  #trade-history .th-book { margin-left: 0; font-size: 0.65rem; }
  #trade-history .th-side { font-weight: 600; }
  #trade-history .th-note { max-width: 340px; overflow: hidden; text-overflow: ellipsis; }
  #trade-history .th-when { font-family: var(--mono); font-size: 0.78rem; }
</style>"""
    script = """
<script>
(function () {
  "use strict";
  var root = document.getElementById("trade-history");
  if (!root) return;
  var btns = root.querySelectorAll(".th-filter");
  var rows = root.querySelectorAll("tbody tr[data-book]");
  function apply(book) {
    Array.prototype.forEach.call(btns, function (b) {
      b.setAttribute("aria-pressed", b.getAttribute("data-book") === book ? "true" : "false");
    });
    Array.prototype.forEach.call(rows, function (r) {
      r.hidden = !(book === "all" || r.getAttribute("data-book") === book);
    });
  }
  Array.prototype.forEach.call(btns, function (b) {
    b.addEventListener("click", function () { apply(b.getAttribute("data-book")); });
  });
})();
</script>"""
    return (
        style
        + '\n  <section id="trade-history">\n    <details open>\n'
        + '      <summary><h2>Trade history <span class="tag">all books</span></h2>'
        + '<span class="th-caret th-caret-open">hide</span><span class="th-caret th-caret-closed">show</span></summary>\n'
        + f'      <p class="blurb">Every paper fill booked across momentum and active sleeves, newest first, rebuilt from the ledgers on each dashboard run. '
        + f"Times are America/New_York (ET). Hover a note for the full text and source file. {len(trades)} fills total.</p>\n"
        + '      <div class="th-toolbar" role="group" aria-label="Filter trades by book">'
        + "".join(buttons)
        + "</div>\n"
        + '      <div class="th-scroll">\n        <table>\n          <thead><tr>'
        + '<th>Date/time ET</th><th>Book</th><th>Side</th><th>Symbol</th>'
        + '<th class="num">Qty</th><th class="num">Price</th><th class="num">Notional</th><th>Note</th>'
        + "</tr></thead>\n          <tbody>"
        + "".join(rows)
        + "</tbody>\n        </table>\n      </div>\n    </details>\n  </section>\n"
        + script
        + "\n"
    )


def build_html(data: dict) -> str:
    eq = data["equity"]
    cr = data["crypto"]
    hh = data["household"]
    active = data.get("active") or {}
    ae = active.get("equity") or {}
    ac = active.get("crypto") or {}
    ah = active.get("household") or {
        "nav": 0.0,
        "starting_capital": 0.0,
        "total_pnl": 0.0,
        "total_pnl_pct": 0.0,
    }
    pnl_hist = data.get("pnl_history") or {}

    eq_rows = holdings_table_rows(
        eq["holdings"], "No open equity positions. Equity book cash only.", "equity"
    )
    cr_empty = (
        "No open crypto positions."
        if cr.get("status") == "booked" or cr["holdings"]
        else "No open crypto positions. Crypto sleeve awaiting positions."
    )
    cr_rows = holdings_table_rows(cr["holdings"], cr_empty, "crypto")

    ae_rows = holdings_table_rows(
        ae.get("holdings") or [],
        "No open active equity positions. Cash only.",
        "active-equity",
    )
    ac_empty = (
        "No open active crypto positions."
        if ac.get("status") == "booked" or ac.get("holdings")
        else "No open active crypto positions. Sleeve awaiting positions."
    )
    ac_rows = holdings_table_rows(ac.get("holdings") or [], ac_empty, "active-crypto")

    eq_prices_note = (
        "Embedded equity mark from last dashboard rebuild (yfinance)."
        if eq["prices_refreshed"]
        else "Equity price refresh incomplete; showing last booked prices where needed."
    )
    if eq["failed_tickers"]:
        eq_prices_note += f" Failed: {', '.join(eq['failed_tickers'])}."

    if not cr["holdings"]:
        cr_prices_note = "Crypto sleeve has no open positions; BTC-USD benchmark priced for reference."
    elif cr["prices_refreshed"]:
        cr_prices_note = "Embedded crypto mark from last dashboard rebuild (yfinance). Browser may refresh via CoinGecko."
    else:
        cr_prices_note = "Crypto price refresh incomplete; showing last booked prices where needed."
    if cr["failed_tickers"]:
        cr_prices_note += f" Failed: {', '.join(cr['failed_tickers'])}."

    ae_sid = escape(str(ae.get("strategy_id") or "equity_15m_ema_trend"))
    ac_sid = escape(str(ac.get("strategy_id") or "crypto_15m_ema_trend"))
    if not ae.get("holdings"):
        ae_prices_note = "Active equity sleeve cash-heavy or empty; SPY priced for reference when available."
    elif ae.get("prices_refreshed"):
        ae_prices_note = "Embedded active equity mark from last dashboard rebuild (yfinance)."
    else:
        ae_prices_note = "Active equity price refresh incomplete; showing last booked prices where needed."
    if ae.get("failed_tickers"):
        ae_prices_note += f" Failed: {', '.join(ae['failed_tickers'])}."

    if not ac.get("holdings"):
        ac_prices_note = "Active crypto sleeve has no open positions; BTC-USD priced for reference when available."
    elif ac.get("prices_refreshed"):
        ac_prices_note = "Embedded active crypto mark from last dashboard rebuild (yfinance). Browser may refresh via CoinGecko."
    else:
        ac_prices_note = "Active crypto price refresh incomplete; showing last booked prices where needed."
    if ac.get("failed_tickers"):
        ac_prices_note += f" Failed: {', '.join(ac['failed_tickers'])}."

    ae_nav_sub = f"Cash {fmt_money(ae.get('cash'))}"
    ac_nav_sub = f"Cash {fmt_money(ac.get('cash'))}"
    if ac.get("status") == "cash_only" and not ac.get("holdings"):
        ac_nav_sub = "Cash sleeve (no positions yet)"

    eq_caps = eq["caps"]
    cr_caps = cr["caps"]

    vs_spy = eq["vs_benchmark"]
    port_ret = eq["total_pnl_pct"]
    spy_ret = vs_spy.get("return_pct")
    if spy_ret is None:
        vs_spy_display = "n/a"
        vs_spy_detail = vs_spy["note"]
        vs_class = "flat"
    else:
        alpha = port_ret - spy_ret
        vs_spy_display = f"{alpha:+.2f} pp"
        vs_spy_detail = (
            f"Equity {fmt_pct(port_ret)} since start vs SPY {fmt_pct(spy_ret)}. "
            f"{vs_spy['note']}"
        )
        vs_class = pnl_class(alpha)

    def _last_pct(series_name: str) -> float | None:
        pts = (pnl_hist or {}).get("series", {}).get(series_name) or []
        if not pts:
            return None
        try:
            return float(pts[-1].get("pnl_pct"))
        except (TypeError, ValueError):
            return None

    bh_eq = _last_pct("spy")
    bh_cr = _last_pct("btc")
    bh_hh = _last_pct("household_bh")
    bh_55 = _last_pct("bh_5050")
    mom_hh = hh.get("total_pnl_pct")
    act_hh = ah.get("total_pnl_pct")
    mom_cr = cr.get("total_pnl_pct")
    cr_vs = cr.get("vs_benchmark") or {}
    btc_ret = cr_vs.get("return_pct")

    def _pp(a, b):
        if a is None or b is None:
            return "n/a"
        return f"{(a - b):+.2f} pp"

    bh_compare_html = f"""
  <section id="versus-buyhold">
    <h2>Versus buy-and-hold</h2>
    <p class="blurb">Live baselines from experiment start 2026-09-20. Equity B&amp;H is SPY 100% invested ($100k). Crypto B&amp;H is BTC 100% invested ($25k). Household B&amp;H stacks those two ($125k). The 50/50 B&amp;H puts $62.5k in SPY and $62.5k in BTC on 2026-09-20 and never rebalances. Distinct from the Monday scorecard SPY-at-80% shadow (cash-matched rough peer for the 80% invested book).</p>
    <div class="cards">
      <div class="card">
        <div class="label">Momentum household vs Household B&amp;H</div>
        <div class="value {pnl_class(None if mom_hh is None or bh_hh is None else mom_hh - bh_hh)}">{_pp(mom_hh, bh_hh)}</div>
        <div class="sub">Mom {fmt_pct(mom_hh)} · B&amp;H {fmt_pct(bh_hh)}</div>
      </div>
      <div class="card">
        <div class="label">Active household vs Household B&amp;H</div>
        <div class="value {pnl_class(None if act_hh is None or bh_hh is None else act_hh - bh_hh)}">{_pp(act_hh, bh_hh)}</div>
        <div class="sub">Active {fmt_pct(act_hh)} · B&amp;H {fmt_pct(bh_hh)}</div>
      </div>
      <div class="card">
        <div class="label">Momentum household vs 50/50 SPY+BTC</div>
        <div class="value {pnl_class(None if mom_hh is None or bh_55 is None else mom_hh - bh_55)}">{_pp(mom_hh, bh_55)}</div>
        <div class="sub">Mom {fmt_pct(mom_hh)} · 50/50 {fmt_pct(bh_55)}</div>
      </div>
      <div class="card">
        <div class="label">Active household vs 50/50 SPY+BTC</div>
        <div class="value {pnl_class(None if act_hh is None or bh_55 is None else act_hh - bh_55)}">{_pp(act_hh, bh_55)}</div>
        <div class="sub">Active {fmt_pct(act_hh)} · 50/50 {fmt_pct(bh_55)}</div>
      </div>
      <div class="card">
        <div class="label">Momentum equity vs SPY B&amp;H</div>
        <div class="value {vs_class}">{vs_spy_display}</div>
        <div class="sub">Equity {fmt_pct(port_ret)} · SPY {fmt_pct(bh_eq if bh_eq is not None else spy_ret)}</div>
      </div>
      <div class="card">
        <div class="label">Momentum crypto vs BTC B&amp;H</div>
        <div class="value {pnl_class(None if mom_cr is None or (bh_cr if bh_cr is not None else btc_ret) is None else mom_cr - (bh_cr if bh_cr is not None else btc_ret))}">{_pp(mom_cr, bh_cr if bh_cr is not None else btc_ret)}</div>
        <div class="sub">Crypto {fmt_pct(mom_cr)} · BTC {fmt_pct(bh_cr if bh_cr is not None else btc_ret)}</div>
      </div>
    </div>
  </section>
"""

    cr_nav_sub = f"Cash {fmt_money(cr['cash'])}"
    if cr.get("status") == "cash_only" and not cr["holdings"]:
        cr_nav_sub = "Cash sleeve (no positions yet)"

    def _book_sleeve(sleeve: dict, bench_field: str) -> dict:
        return {
            "cash": sleeve.get("cash", 0.0),
            "starting_capital": sleeve.get("starting_capital", 0.0),
            bench_field: sleeve.get("bench_last_close"),
            "peak_nav": sleeve.get("peak_nav"),
            "strategy_id": sleeve.get("strategy_id"),
            "positions": [
                {
                    "ticker": h["ticker"],
                    "shares": h["shares"],
                    "avg_cost": h["avg_cost"],
                    "cost_basis": h["cost_basis"],
                    "sector": h.get("sector"),
                    "last_price": h["last_price"],
                }
                for h in (sleeve.get("holdings") or [])
            ],
        }

    book = {
        "generated_at": data["as_of"],
        "as_of": data["as_of"],
        "as_of_display": data["as_of_display"],
        "equity": _book_sleeve(eq, "spy_last_close"),
        "crypto": _book_sleeve(cr, "btc_last_close"),
        "active_equity": _book_sleeve(ae, "spy_last_close"),
        "active_crypto": _book_sleeve(ac, "btc_last_close"),
    }
    book_json = json.dumps(book, separators=(",", ":"))
    pnl_json = json.dumps(pnl_hist, separators=(",", ":"))
    sparse_note = ""
    counts = (pnl_hist or {}).get("counts") or {}
    series = (pnl_hist or {}).get("series") or {}
    # Prefer explicit note; also show if momentum or active household is sparse.
    note_text = (pnl_hist or {}).get("note")
    hh_n = len(series.get("household") or [])
    ah_n = len(series.get("active_household") or [])
    if note_text or hh_n < 2 or ah_n < 2:
        note_text = note_text or "History will fill in as daily marks run."
        sparse_note = (
            f'<p class="blurb" id="pnl-history-note">{note_text}</p>'
        )
    else:
        sparse_note = '<p class="blurb" id="pnl-history-note" hidden></p>'

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Paper Portfolio</title>
<style>
  :root {{
    --bg: #0f1419;
    --panel: #1a2332;
    --panel-border: #2a3548;
    --text: #e7ecf3;
    --muted: #9aa8bc;
    --accent: #5b9fd4;
    --pos: #3ecf8e;
    --neg: #f07178;
    --flat: #c5cdd8;
    --card-shadow: 0 1px 0 rgba(255,255,255,0.04) inset, 0 8px 24px rgba(0,0,0,0.35);
    --font: "Segoe UI", system-ui, -apple-system, sans-serif;
    --mono: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 24px 20px 48px;
    font-family: var(--font);
    background: var(--bg);
    color: var(--text);
    line-height: 1.45;
  }}
  .wrap {{ max-width: 1100px; margin: 0 auto; }}
  header {{ margin-bottom: 16px; }}
  h1 {{
    margin: 0 0 6px;
    font-size: 1.75rem;
    font-weight: 650;
    letter-spacing: -0.02em;
  }}
  .asof {{ color: var(--muted); font-size: 0.95rem; }}
  .status-bar {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px 14px;
    margin-bottom: 22px;
    padding: 10px 14px;
    background: var(--panel);
    border: 1px solid var(--panel-border);
    border-radius: 10px;
    box-shadow: var(--card-shadow);
  }}
  #live-status {{ flex: 1 1 240px; color: var(--muted); font-size: 0.9rem; }}
  #live-status.live {{ color: var(--pos); }}
  #live-status.mark {{ color: var(--muted); }}
  #live-status.partial {{ color: var(--accent); }}
  #btn-refresh {{
    appearance: none;
    border: 1px solid var(--panel-border);
    background: #243044;
    color: var(--text);
    border-radius: 8px;
    padding: 7px 12px;
    font: inherit;
    font-size: 0.85rem;
    cursor: pointer;
  }}
  #btn-refresh:hover {{ border-color: var(--accent); }}
  #btn-refresh:disabled {{ opacity: 0.55; cursor: wait; }}
  .cards {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: 12px;
    margin-bottom: 28px;
  }}
  .strategy-row {{
    display: grid;
    grid-template-columns: 1.4fr 1fr;
    gap: 18px;
    margin-bottom: 18px;
    align-items: stretch;
  }}
  .strategy-row > section {{
    margin-bottom: 0;
    height: 100%;
  }}
  @media (max-width: 900px) {{
    .strategy-row {{ grid-template-columns: 1fr; }}
  }}
  .card {{
    background: var(--panel);
    border: 1px solid var(--panel-border);
    border-radius: 12px;
    padding: 14px 16px;
    box-shadow: var(--card-shadow);
  }}
  .card .label {{
    color: var(--muted);
    font-size: 0.75rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    margin-bottom: 6px;
  }}
  .card .value {{
    font-size: 1.35rem;
    font-weight: 650;
    font-variant-numeric: tabular-nums;
  }}
  .card .sub {{
    margin-top: 4px;
    font-size: 0.8rem;
    color: var(--muted);
  }}
  .pos {{ color: var(--pos); }}
  .neg {{ color: var(--neg); }}
  .flat {{ color: var(--flat); }}
  section {{
    background: var(--panel);
    border: 1px solid var(--panel-border);
    border-radius: 12px;
    padding: 18px 20px;
    margin-bottom: 18px;
    box-shadow: var(--card-shadow);
  }}
  section h2 {{
    margin: 0 0 12px;
    font-size: 1.05rem;
    font-weight: 600;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 0.9rem;
    font-variant-numeric: tabular-nums;
  }}
  th, td {{
    text-align: left;
    padding: 8px 10px;
    border-bottom: 1px solid var(--panel-border);
  }}
  th {{
    color: var(--muted);
    font-weight: 550;
    font-size: 0.75rem;
    text-transform: uppercase;
    letter-spacing: 0.03em;
  }}
  td.num, th.num {{ text-align: right; }}
  td.ticker {{ font-family: var(--mono); font-weight: 600; }}
  .muted {{ color: var(--muted); }}
  .blurb {{ color: var(--muted); font-size: 0.9rem; margin: 0 0 10px; }}
  ul.caps {{
    margin: 0;
    padding-left: 1.2rem;
    color: var(--text);
  }}
  ul.caps li {{ margin: 4px 0; }}
  footer {{
    margin-top: 8px;
    color: var(--muted);
    font-size: 0.82rem;
  }}
  footer p {{ margin: 4px 0; }}
  .arch-img {{ width: 100%; height: auto; border-radius: 8px; border: 1px solid var(--panel-border); background: #0f1419; display: block; }}
  .arch-svg-wrap {{ width: 100%; overflow-x: auto; }}
  .arch-svg-wrap svg {{ width: 100%; height: auto; display: block; border-radius: 8px; border: 1px solid var(--panel-border); }}
  .pnl-toolbar {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px 14px;
    margin: 0 0 8px;
  }}
  .pnl-secondary {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 12px;
    margin: 0 0 10px;
  }}
  .pnl-seg {{
    display: inline-flex;
    border: 1px solid var(--panel-border);
    border-radius: 8px;
    overflow: hidden;
    background: #1a2332;
  }}
  .pnl-seg .pnl-toggle {{
    border: none;
    border-radius: 0;
    border-right: 1px solid var(--panel-border);
    min-width: 0;
    padding: 6px 12px;
    font-size: 0.82rem;
    font-weight: 600;
    background: transparent;
  }}
  .pnl-seg .pnl-toggle:last-child {{ border-right: none; }}
  .pnl-seg .pnl-toggle[aria-pressed="true"] {{
    background: #243044;
    border-color: transparent;
    color: var(--accent);
  }}
  .pnl-range {{
    display: inline-flex;
    flex-wrap: wrap;
    gap: 4px;
  }}
  .pnl-toggle {{
    appearance: none;
    border: 1px solid var(--panel-border);
    background: #243044;
    color: var(--text);
    border-radius: 8px;
    padding: 6px 12px;
    font: inherit;
    font-size: 0.85rem;
    font-weight: 600;
    cursor: pointer;
    min-width: 2.75rem;
  }}
  .pnl-toggle.quiet {{
    background: transparent;
    color: var(--muted);
    font-weight: 500;
    font-size: 0.8rem;
    padding: 4px 10px;
  }}
  .pnl-toggle.quiet[aria-pressed="true"] {{
    border-color: #5a6a83;
    color: var(--text);
  }}
  .pnl-secondary .pnl-toggle {{
    background: transparent;
    color: var(--muted);
    font-weight: 500;
    font-size: 0.78rem;
    padding: 3px 9px;
    border-radius: 6px;
    min-width: 2.4rem;
  }}
  .pnl-secondary .pnl-toggle[aria-pressed="true"] {{
    border-color: #4a5a73;
    color: var(--text);
    background: #1e2838;
  }}
  .pnl-advanced {{
    margin-left: auto;
  }}
  .pnl-advanced summary {{
    list-style: none;
    cursor: pointer;
    color: var(--muted);
    font-size: 0.78rem;
    user-select: none;
  }}
  .pnl-advanced summary::-webkit-details-marker {{ display: none; }}
  .pnl-advanced[open] summary {{ color: var(--text); margin-bottom: 6px; }}
  .pnl-advanced .pnl-range {{ gap: 4px; }}
  .pnl-legend {{
    display: flex;
    flex-wrap: wrap;
    gap: 10px 14px;
    font-size: 0.82rem;
    color: var(--muted);
  }}
  .pnl-legend span {{ display: inline-flex; align-items: center; gap: 6px; }}
  .pnl-swatch {{
    width: 12px; height: 3px; border-radius: 1px; display: inline-block;
  }}
  .pnl-swatch.hh {{ background: var(--accent); }}
  .pnl-swatch.ah {{ background: #e6c86a; }}
  .pnl-swatch.eq {{ background: var(--pos); }}
  .pnl-swatch.ae {{ background: #9b7edc; }}
  .pnl-swatch.cr {{ background: #e6b450; }}
  .pnl-swatch.ac {{ background: #f0886a; }}
  .pnl-swatch.spy {{ background: #f0c14a; }}
  .pnl-swatch.btc {{ background: #f0a05a; }}
  .pnl-swatch.hhbh {{ background: #c4a35a; }}
  .pnl-toggle[aria-pressed="true"] {{
    border-color: var(--accent);
    color: var(--accent);
  }}
  #pnl-spy-note {{
    font-size: 0.8rem;
    margin: 0 0 8px;
  }}
  #pnl-chart-wrap {{
    position: relative;
    width: 100%;
    overflow-x: auto;
  }}
  #pnl-chart {{
    width: 100%;
    height: 280px;
    display: block;
    cursor: crosshair;
    touch-action: none;
  }}
  #pnl-chart.pnl-dragging {{
    user-select: none;
  }}
  #pnl-chart .brush-rect {{
    fill: rgba(240, 193, 74, 0.18);
    stroke: #f0c14a;
    stroke-width: 1;
    stroke-dasharray: 4 3;
    pointer-events: none;
  }}
  #pnl-chart .grid-line {{ stroke: #2a3548; stroke-width: 1; }}
  #pnl-chart .axis {{ stroke: #3a4a63; stroke-width: 1; }}
  #pnl-chart .axis-label {{ fill: var(--muted); font-size: 11px; font-family: var(--font); }}
  #pnl-chart .zero-line {{ stroke: #4a5a73; stroke-width: 1; stroke-dasharray: 4 3; }}
  #pnl-chart .line-hh {{ fill: none; stroke: #5b9fd4; stroke-width: 2.2; }}
  #pnl-chart .line-ah {{ fill: none; stroke: #e6c86a; stroke-width: 2.2; }}
  #pnl-chart .line-eq {{ fill: none; stroke: #3ecf8e; stroke-width: 1.8; }}
  #pnl-chart .line-ae {{ fill: none; stroke: #9b7edc; stroke-width: 1.8; }}
  #pnl-chart .line-cr {{ fill: none; stroke: #e6b450; stroke-width: 1.8; }}
  #pnl-chart .line-ac {{ fill: none; stroke: #f0886a; stroke-width: 1.8; }}
  #pnl-chart .line-spy {{ fill: none; stroke: #f0c14a; stroke-width: 2.4; stroke-dasharray: 6 4; }}
  #pnl-chart .line-btc {{ fill: none; stroke: #f0a05a; stroke-width: 2.4; stroke-dasharray: 6 4; }}
  #pnl-chart .line-hhbh {{ fill: none; stroke: #c4a35a; stroke-width: 2.4; stroke-dasharray: 6 4; }}
  #pnl-chart .dot {{ stroke: #0f1419; stroke-width: 1; }}
  #pnl-chart .dot-hh {{ fill: #5b9fd4; }}
  #pnl-chart .dot-ah {{ fill: #e6c86a; }}
  #pnl-chart .dot-eq {{ fill: #3ecf8e; }}
  #pnl-chart .dot-ae {{ fill: #9b7edc; }}
  #pnl-chart .dot-cr {{ fill: #e6b450; }}
  #pnl-chart .dot-ac {{ fill: #f0886a; }}
  #pnl-chart .dot-spy {{ fill: #f0c14a; }}
  #pnl-chart .dot-btc {{ fill: #f0a05a; }}
  #pnl-chart .dot-hhbh {{ fill: #c4a35a; }}
  #pnl-chart .hover-guide {{
    stroke: #8a9bb3;
    stroke-width: 1;
    stroke-dasharray: 3 3;
    pointer-events: none;
  }}
  #pnl-chart .hover-dot {{
    stroke: #0f1419;
    stroke-width: 1.5;
    pointer-events: none;
  }}
  #pnl-hover-tip {{
    position: absolute;
    z-index: 5;
    display: none;
    pointer-events: none;
    background: rgba(15, 20, 25, 0.94);
    border: 1px solid #3a4a63;
    border-radius: 6px;
    padding: 6px 9px;
    font-size: 0.78rem;
    line-height: 1.35;
    color: var(--text);
    box-shadow: 0 4px 14px rgba(0, 0, 0, 0.35);
    max-width: min(280px, 70%);
    white-space: nowrap;
  }}
  #pnl-hover-tip .tip-name {{
    font-weight: 650;
    color: var(--accent);
  }}
  #pnl-hover-tip .tip-meta {{
    color: var(--muted);
  }}
  .band-title {{
    margin: 4px 0 6px;
    font-size: 1.15rem;
    font-weight: 650;
    letter-spacing: -0.01em;
  }}
  .band-blurb {{
    margin: 0 0 12px;
    color: var(--muted);
    font-size: 0.9rem;
  }}
  .holdings-row {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 18px;
    margin-bottom: 18px;
    align-items: stretch;
  }}
  .holdings-row > section {{
    margin-bottom: 0;
    height: 100%;
  }}
  @media (max-width: 900px) {{
    .holdings-row {{ grid-template-columns: 1fr; }}
  }}
  .tag {{
    display: inline-block;
    font-size: 0.7rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    padding: 2px 7px;
    border-radius: 999px;
    border: 1px solid var(--panel-border);
    color: var(--muted);
    vertical-align: middle;
    margin-left: 8px;
  }}
  .tag-momentum {{ border-color: #3a5a7a; color: #8eb7d8; }}
  .tag-active {{ border-color: #6a5a2a; color: #e6c86a; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>Paper Portfolio</h1>
    <div class="asof" id="mark-asof">Mark snapshot: {data['as_of_display']} (America/New_York)</div>
  </header>

  <div class="status-bar">
    <div id="live-status" class="mark">Showing last mark &hellip; loading live prices</div>
    <button type="button" id="btn-refresh">Refresh prices</button>
  </div>

  <h2 class="band-title">Momentum household <span class="tag tag-momentum">control</span></h2>
  <p class="band-blurb">Weekly momentum / relative strength books. Equity $100k + crypto $25k. Separate from the active 15m experiment below.</p>
  <div class="cards">
    <div class="card">
      <div class="label">Momentum household NAV</div>
      <div class="value" id="hh-nav">{fmt_money(hh['nav'])}</div>
      <div class="sub">Equity + crypto</div>
    </div>
    <div class="card">
      <div class="label">Momentum equity NAV</div>
      <div class="value" id="eq-nav">{fmt_money(eq['nav'])}</div>
      <div class="sub" id="eq-cash-sub">Cash {fmt_money(eq['cash'])}</div>
    </div>
    <div class="card">
      <div class="label">Momentum crypto NAV</div>
      <div class="value" id="cr-nav">{fmt_money(cr['nav'])}</div>
      <div class="sub" id="cr-cash-sub">{cr_nav_sub}</div>
    </div>
    <div class="card">
      <div class="label">Momentum equity P&amp;L</div>
      <div class="value {pnl_class(eq['total_pnl'])}" id="eq-pnl">{fmt_money(eq['total_pnl'])}</div>
      <div class="sub {pnl_class(eq['total_pnl_pct'])}" id="eq-pnl-pct">{fmt_pct(eq['total_pnl_pct'])} vs start</div>
    </div>
    <div class="card">
      <div class="label">Momentum crypto P&amp;L</div>
      <div class="value {pnl_class(cr['total_pnl'])}" id="cr-pnl">{fmt_money(cr['total_pnl'])}</div>
      <div class="sub {pnl_class(cr['total_pnl_pct'])}" id="cr-pnl-pct">{fmt_pct(cr['total_pnl_pct'])} vs start</div>
    </div>
    <div class="card">
      <div class="label">Momentum household P&amp;L</div>
      <div class="value {pnl_class(hh['total_pnl'])}" id="hh-pnl">{fmt_money(hh['total_pnl'])}</div>
      <div class="sub {pnl_class(hh['total_pnl_pct'])}" id="hh-pnl-pct">{fmt_pct(hh['total_pnl_pct'])} vs combined start</div>
    </div>
  </div>

  <h2 class="band-title">Active (daily EMA equity, BTC core crypto) <span class="tag tag-active">experiment</span></h2>
  <p class="band-blurb">Live daily EMA paper day-trader. Same capital split ($100k equity + $25k crypto). Strategies <code>{ae_sid}</code> and <code>{ac_sid}</code>. Scans 15m bars and books paper fills on signal (equity RTH; crypto 24/7). Positions never mix into momentum ranks.</p>
  <div class="cards">
    <div class="card">
      <div class="label">Active household NAV</div>
      <div class="value" id="ah-nav">{fmt_money(ah.get('nav'))}</div>
      <div class="sub">Active equity + crypto</div>
    </div>
    <div class="card">
      <div class="label">Active equity NAV</div>
      <div class="value" id="ae-nav">{fmt_money(ae.get('nav'))}</div>
      <div class="sub" id="ae-cash-sub">{ae_nav_sub}</div>
    </div>
    <div class="card">
      <div class="label">Active crypto NAV</div>
      <div class="value" id="ac-nav">{fmt_money(ac.get('nav'))}</div>
      <div class="sub" id="ac-cash-sub">{ac_nav_sub}</div>
    </div>
    <div class="card">
      <div class="label">Active equity P&amp;L</div>
      <div class="value {pnl_class(ae.get('total_pnl'))}" id="ae-pnl">{fmt_money(ae.get('total_pnl'))}</div>
      <div class="sub {pnl_class(ae.get('total_pnl_pct'))}" id="ae-pnl-pct">{fmt_pct(ae.get('total_pnl_pct'))} vs start</div>
    </div>
    <div class="card">
      <div class="label">Active crypto P&amp;L</div>
      <div class="value {pnl_class(ac.get('total_pnl'))}" id="ac-pnl">{fmt_money(ac.get('total_pnl'))}</div>
      <div class="sub {pnl_class(ac.get('total_pnl_pct'))}" id="ac-pnl-pct">{fmt_pct(ac.get('total_pnl_pct'))} vs start</div>
    </div>
    <div class="card">
      <div class="label">Active household P&amp;L</div>
      <div class="value {pnl_class(ah.get('total_pnl'))}" id="ah-pnl">{fmt_money(ah.get('total_pnl'))}</div>
      <div class="sub {pnl_class(ah.get('total_pnl_pct'))}" id="ah-pnl-pct">{fmt_pct(ah.get('total_pnl_pct'))} vs combined start</div>
    </div>
  </div>

  <section id="pnl-over-time">
    <h2>P&amp;L over time <span class="tag tag-active">momentum vs active</span></h2>
    {sparse_note}
    <div class="pnl-toolbar">
      <div class="pnl-seg" role="group" aria-label="Compare scope">
        <button type="button" class="pnl-toggle" id="pnl-view-household" aria-pressed="true" title="Compare household totals">Household</button>
        <button type="button" class="pnl-toggle" id="pnl-view-equity" aria-pressed="false" title="Compare equity sleeves only">Equity</button>
        <button type="button" class="pnl-toggle" id="pnl-view-crypto" aria-pressed="false" title="Compare crypto sleeves only">Crypto</button>
      </div>
      <button type="button" class="pnl-toggle quiet" id="pnl-vs-bh" aria-pressed="false" title="Toggle buy-and-hold baseline (SPY / BTC / stacked household by view)">vs B&amp;H</button>
      <div class="pnl-legend" id="pnl-legend" aria-label="Series legend">
        <span data-legend="hh"><i class="pnl-swatch hh" aria-hidden="true"></i>Momentum</span>
        <span data-legend="ah"><i class="pnl-swatch ah" aria-hidden="true"></i>Active</span>
        <span data-legend="eq" hidden><i class="pnl-swatch eq" aria-hidden="true"></i>Momentum</span>
        <span data-legend="ae" hidden><i class="pnl-swatch ae" aria-hidden="true"></i>Active</span>
        <span data-legend="cr" hidden><i class="pnl-swatch cr" aria-hidden="true"></i>Momentum</span>
        <span data-legend="ac" hidden><i class="pnl-swatch ac" aria-hidden="true"></i>Active</span>
        <span data-legend="spy" hidden><i class="pnl-swatch spy" aria-hidden="true"></i>SPY B&amp;H</span>
        <span data-legend="btc" hidden><i class="pnl-swatch btc" aria-hidden="true"></i>BTC B&amp;H</span>
        <span data-legend="hhbh" hidden><i class="pnl-swatch hhbh" aria-hidden="true"></i>Household B&amp;H</span>
      </div>
      <details class="pnl-advanced">
        <summary>More</summary>
        <div class="pnl-range" role="group" aria-label="Chart metric">
          <button type="button" class="pnl-toggle quiet" id="pnl-metric-pnl" aria-pressed="true" title="Return percent since each series start">P&amp;L %</button>
          <button type="button" class="pnl-toggle quiet" id="pnl-metric-nav" aria-pressed="false" title="NAV indexed to 100 at each series start">NAV index</button>
        </div>
      </details>
    </div>
    <div class="pnl-secondary">
      <div class="pnl-range" role="group" aria-label="Chart timeframe">
        <button type="button" class="pnl-toggle" id="pnl-range-1d" aria-pressed="false">1D</button>
        <button type="button" class="pnl-toggle" id="pnl-range-1w" aria-pressed="false">1W</button>
        <button type="button" class="pnl-toggle" id="pnl-range-1m" aria-pressed="false">1M</button>
        <button type="button" class="pnl-toggle" id="pnl-range-all" aria-pressed="true">ALL</button>
      </div>
      <button type="button" class="pnl-toggle" id="pnl-reset-zoom" title="Reset drag-rectangle zoom">Reset zoom</button>
    </div>
    <p class="blurb" id="pnl-spy-note">Each series starts at 0%. Hover a line for its name and value. Drag to zoom. Turn on vs B&amp;H for the matching buy-and-hold baseline (household = SPY $100k + BTC $25k; equity = SPY; crypto = BTC).</p>
    <div id="pnl-chart-wrap">
      <svg id="pnl-chart" viewBox="0 0 1000 280" role="img" aria-label="Momentum versus active P and L over time">{render_pnl_svg(pnl_hist)}</svg>
      <div id="pnl-hover-tip" role="tooltip" aria-hidden="true"></div>
    </div>
  </section>

  <section>
    <h2>Momentum equity holdings <span class="tag tag-momentum">control</span></h2>
    <p class="blurb" id="eq-prices-note">{eq_prices_note}</p>
    <table>
      <thead>
        <tr>
          <th>Ticker</th>
          <th class="num">Shares</th>
          <th class="num">Avg cost</th>
          <th class="num">Last price</th>
          <th class="num">Market value</th>
          <th class="num">Weight</th>
          <th class="num">Unrealized P&amp;L</th>
          <th></th>
        </tr>
      </thead>
      <tbody id="eq-tbody">
        {eq_rows}
      </tbody>
    </table>
    <p class="blurb" style="margin-top:12px" id="eq-footer">
      Equity cash weight: <strong id="eq-cash-wt">{fmt_pct_plain(eq['cash_weight_pct'])}</strong>
      (<span id="eq-cash-amt">{fmt_money(eq['cash'])}</span>). Benchmark SPY last: <span id="eq-bench">{fmt_money(eq.get('bench_last_close'))}</span>.
      vs SPY: <span class="{vs_class}" id="eq-vs-spy">{vs_spy_display}</span>.
    </p>
  </section>

  <section>
    <h2>Momentum crypto holdings <span class="tag tag-momentum">control</span></h2>
    <p class="blurb" id="cr-prices-note">{cr_prices_note}</p>
    <table>
      <thead>
        <tr>
          <th>Ticker</th>
          <th class="num">Qty</th>
          <th class="num">Avg cost</th>
          <th class="num">Last price</th>
          <th class="num">Market value</th>
          <th class="num">Weight</th>
          <th class="num">Unrealized P&amp;L</th>
          <th></th>
        </tr>
      </thead>
      <tbody id="cr-tbody">
        {cr_rows}
      </tbody>
    </table>
    <p class="blurb" style="margin-top:12px" id="cr-footer">
      Crypto cash weight: <strong id="cr-cash-wt">{fmt_pct_plain(cr['cash_weight_pct'])}</strong>
      (<span id="cr-cash-amt">{fmt_money(cr['cash'])}</span>). Benchmark BTC-USD last: <span id="cr-bench">{fmt_money(cr.get('bench_last_close'))}</span>.
      Sleeve is separate from equity; not mixed into equity momentum rank.
    </p>
  </section>

  <div class="holdings-row" id="active-holdings">
  <section>
    <h2>Active equity holdings <span class="tag tag-active">daily EMA</span></h2>
    <p class="blurb">Strategy <code>{ae_sid}</code>. Seed $100k.</p>
    <p class="blurb" id="ae-prices-note">{ae_prices_note}</p>
    <table>
      <thead>
        <tr>
          <th>Ticker</th>
          <th class="num">Shares</th>
          <th class="num">Avg cost</th>
          <th class="num">Last price</th>
          <th class="num">Market value</th>
          <th class="num">Weight</th>
          <th class="num">Unrealized P&amp;L</th>
          <th></th>
        </tr>
      </thead>
      <tbody id="ae-tbody">
        {ae_rows}
      </tbody>
    </table>
    <p class="blurb" style="margin-top:12px" id="ae-footer">
      Active equity cash weight: <strong id="ae-cash-wt">{fmt_pct_plain(ae.get('cash_weight_pct'))}</strong>
      (<span id="ae-cash-amt">{fmt_money(ae.get('cash'))}</span>). Sleeve NAV <strong id="ae-footer-nav">{fmt_money(ae.get('nav'))}</strong>.
      Benchmark SPY last: <span id="ae-bench">{fmt_money(ae.get('bench_last_close'))}</span>.
    </p>
  </section>

  <section>
    <h2>Active crypto holdings <span class="tag tag-active">BTC core</span></h2>
    <p class="blurb">Strategy <code>{ac_sid}</code>. Seed $25k.</p>
    <p class="blurb" id="ac-prices-note">{ac_prices_note}</p>
    <table>
      <thead>
        <tr>
          <th>Ticker</th>
          <th class="num">Qty</th>
          <th class="num">Avg cost</th>
          <th class="num">Last price</th>
          <th class="num">Market value</th>
          <th class="num">Weight</th>
          <th class="num">Unrealized P&amp;L</th>
          <th></th>
        </tr>
      </thead>
      <tbody id="ac-tbody">
        {ac_rows}
      </tbody>
    </table>
    <p class="blurb" style="margin-top:12px" id="ac-footer">
      Active crypto cash weight: <strong id="ac-cash-wt">{fmt_pct_plain(ac.get('cash_weight_pct'))}</strong>
      (<span id="ac-cash-amt">{fmt_money(ac.get('cash'))}</span>). Sleeve NAV <strong id="ac-footer-nav">{fmt_money(ac.get('nav'))}</strong>.
      Benchmark BTC-USD last: <span id="ac-bench">{fmt_money(ac.get('bench_last_close'))}</span>.
      Not mixed into momentum crypto.
    </p>
  </section>
  </div>
{trade_history_section()}
  <section>
    <h2>Caps reminder</h2>
    <p class="blurb">Initiation caps from each sleeve config. Dashboard does not change them.</p>
    <ul class="caps">
      <li><strong>Momentum equity:</strong> max {eq_caps['max_single_name_pct_display']} NAV per name;
          max {eq_caps['max_sector_etf_sleeve_pct_display']} per sector sleeve;
          min {eq_caps['min_cash_pct_display']} cash</li>
      <li><strong>Momentum crypto:</strong> max {cr_caps['max_single_name_pct_display']} NAV per name;
          min {cr_caps['min_cash_pct_display']} cash (max {cr_caps['max_invested_pct_display']} invested)</li>
      <li><strong>Active equity ({ae_sid}):</strong> max {(ae.get('caps') or eq_caps).get('max_single_name_pct_display', eq_caps['max_single_name_pct_display'])} NAV per name;
          min {(ae.get('caps') or eq_caps).get('min_cash_pct_display', eq_caps['min_cash_pct_display'])} cash. Parallel book only.</li>
      <li><strong>Active crypto ({ac_sid}):</strong> max {(ac.get('caps') or cr_caps).get('max_single_name_pct_display', cr_caps['max_single_name_pct_display'])} NAV per name;
          min {(ac.get('caps') or cr_caps).get('min_cash_pct_display', cr_caps['min_cash_pct_display'])} cash. Parallel book only.</li>
    </ul>
  </section>

{strategy_and_changelog_row()}
{architecture_section()}{bh_compare_html}
  <section>
    <h2>Versus SPY (equity sleeve detail)</h2>
    <p class="blurb">{vs_spy_detail}</p>
  </section>

  <footer>
    <p>Simulated paper books only. This is not a real brokerage or exchange account.</p>
    <p>Crypto quotes in-browser via CoinGecko when available. Equity may stay on last mark if live quotes are blocked. Weekday rebuilds refresh embedded marks for momentum and active sleeves.</p>
    <p>Active (daily EMA equity, BTC core crypto) is a parallel paper experiment. It does not change momentum rules. The chart compares both households on a shared percent scale.</p>
  </footer>
</div>
<script type="application/json" id="book-data">{book_json}</script>
<script type="application/json" id="pnl-history">{pnl_json}</script>
<script>
(function () {{
  "use strict";

  var CG_IDS = {{
    "BTC-USD": "bitcoin",
    "ETH-USD": "ethereum",
    "SOL-USD": "solana",
    "AVAX-USD": "avalanche-2",
    "LINK-USD": "chainlink"
  }};

  var REFRESH_MS = 60000;
  var bookEl = document.getElementById("book-data");
  if (!bookEl) return;
  var book = JSON.parse(bookEl.textContent);
  var statusEl = document.getElementById("live-status");
  var btn = document.getElementById("btn-refresh");
  var inflight = false;

  function money(v) {{
    if (v == null || !isFinite(v)) return "n/a";
    var sign = v < 0 ? "-" : "";
    return sign + "$" + Math.abs(v).toLocaleString(undefined, {{
      minimumFractionDigits: 2,
      maximumFractionDigits: 2
    }});
  }}

  function pctSigned(v) {{
    if (v == null || !isFinite(v)) return "n/a";
    var sign = v > 0 ? "+" : "";
    return sign + v.toFixed(2) + "%";
  }}

  function pctPlain(v) {{
    if (v == null || !isFinite(v)) return "n/a";
    return v.toFixed(2) + "%";
  }}

  function pnlClass(v) {{
    if (v == null || Math.abs(v) < 1e-9) return "flat";
    return v > 0 ? "pos" : "neg";
  }}

  function setText(id, text) {{
    var el = document.getElementById(id);
    if (el) el.textContent = text;
  }}

  function setPnl(id, value) {{
    var el = document.getElementById(id);
    if (!el) return;
    el.textContent = typeof value === "string" ? value : money(value);
    el.classList.remove("pos", "neg", "flat");
    var num = typeof value === "number" ? value : null;
    if (num != null) el.classList.add(pnlClass(num));
  }}

  function formatWhen(d) {{
    try {{
      return d.toLocaleString("en-US", {{
        timeZone: "America/New_York",
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hour12: false
      }}) + " ET";
    }} catch (e) {{
      return d.toISOString();
    }}
  }}

  function setStatus(mode, msg) {{
    if (!statusEl) return;
    statusEl.className = mode;
    statusEl.textContent = msg;
  }}

  async function fetchCryptoPrices(tickers) {{
    var ids = [];
    var map = {{}};
    tickers.forEach(function (t) {{
      var id = CG_IDS[t];
      if (id) {{
        ids.push(id);
        map[id] = t;
      }}
    }});
    if (!ids.length) return {{ prices: {{}}, ok: true }};
    var url =
      "https://api.coingecko.com/api/v3/simple/price?ids=" +
      encodeURIComponent(ids.join(",")) +
      "&vs_currencies=usd";
    var res = await fetch(url, {{ cache: "no-store" }});
    if (!res.ok) throw new Error("CoinGecko HTTP " + res.status);
    var data = await res.json();
    var prices = {{}};
    Object.keys(data).forEach(function (id) {{
      var t = map[id];
      if (t && data[id] && typeof data[id].usd === "number") {{
        prices[t] = data[id].usd;
      }}
    }});
    var missing = tickers.filter(function (t) {{ return CG_IDS[t] && prices[t] == null; }});
    return {{ prices: prices, ok: missing.length === 0, missing: missing }};
  }}

  async function fetchEquityPrice(ticker) {{
    // Best-effort public Yahoo chart endpoint. Often blocked by CORS in browsers;
    // failures fall back to embedded mark prices.
    var url =
      "https://query1.finance.yahoo.com/v8/finance/chart/" +
      encodeURIComponent(ticker) +
      "?interval=1m&range=1d";
    var res = await fetch(url, {{
      cache: "no-store",
      mode: "cors",
      credentials: "omit"
    }});
    if (!res.ok) throw new Error("yahoo " + res.status);
    var data = await res.json();
    var meta = data && data.chart && data.chart.result && data.chart.result[0] && data.chart.result[0].meta;
    if (!meta) throw new Error("yahoo empty");
    var px = meta.regularMarketPrice;
    if (typeof px !== "number" || !isFinite(px)) throw new Error("yahoo no price");
    return px;
  }}

  async function fetchEquityPrices(tickers) {{
    var prices = {{}};
    var okCount = 0;
    if (!tickers.length) return {{ prices: prices, ok: true, any: false }};
    var results = await Promise.allSettled(
      tickers.map(function (t) {{
        return fetchEquityPrice(t).then(function (px) {{
          return {{ t: t, px: px }};
        }});
      }})
    );
    results.forEach(function (r) {{
      if (r.status === "fulfilled") {{
        prices[r.value.t] = r.value.px;
        okCount += 1;
      }}
    }});
    return {{
      prices: prices,
      ok: okCount === tickers.length,
      any: okCount > 0
    }};
  }}

  function recomputeSleeve(sleeve, livePrices, liveOk) {{
    var cash = Number(sleeve.cash) || 0;
    var starting = Number(sleeve.starting_capital) || 0;
    var holdingsValue = 0;
    var rows = [];
    (sleeve.positions || []).forEach(function (p) {{
      var shares = Number(p.shares) || 0;
      var cost = Number(p.cost_basis);
      if (!isFinite(cost)) {{
        cost = shares * (Number(p.avg_cost) || 0);
      }}
      var markPx = Number(p.last_price) || 0;
      var live = livePrices[p.ticker];
      var src = "mark";
      var px = markPx;
      if (typeof live === "number" && isFinite(live)) {{
        px = live;
        src = "live";
      }} else if (!liveOk) {{
        src = "mark";
      }}
      var mv = shares * px;
      holdingsValue += mv;
      var upnl = mv - cost;
      var upnlPct = cost ? (upnl / cost) * 100 : 0;
      rows.push({{
        ticker: p.ticker,
        shares: shares,
        avg_cost: Number(p.avg_cost) || 0,
        cost_basis: cost,
        last_price: px,
        market_value: mv,
        unrealized_pnl: upnl,
        unrealized_pnl_pct: upnlPct,
        src: src
      }});
    }});
    var nav = cash + holdingsValue;
    var totalPnl = nav - starting;
    if (Math.abs(totalPnl) < 0.005) totalPnl = 0;
    var totalPnlPct = starting ? (totalPnl / starting) * 100 : 0;
    if (Math.abs(totalPnlPct) < 1e-9) totalPnlPct = 0;
    var cashWt = nav ? (cash / nav) * 100 : 100;
    rows.forEach(function (r) {{
      r.weight_pct = nav ? (r.market_value / nav) * 100 : 0;
    }});
    return {{
      nav: nav,
      cash: cash,
      cash_weight_pct: cashWt,
      starting_capital: starting,
      total_pnl: totalPnl,
      total_pnl_pct: totalPnlPct,
      rows: rows
    }};
  }}

  function updateTable(tbodyId, rows) {{
    var tbody = document.getElementById(tbodyId);
    if (!tbody) return;
    rows.forEach(function (r) {{
      var tr = tbody.querySelector('tr[data-ticker="' + r.ticker + '"]');
      if (!tr) return;
      var price = tr.querySelector('[data-field="price"]');
      var mv = tr.querySelector('[data-field="mv"]');
      var wt = tr.querySelector('[data-field="weight"]');
      var upnl = tr.querySelector('[data-field="upnl"]');
      var src = tr.querySelector('[data-field="src"]');
      if (price) price.textContent = money(r.last_price);
      if (mv) mv.textContent = money(r.market_value);
      if (wt) wt.textContent = pctPlain(r.weight_pct);
      if (upnl) {{
        upnl.textContent = money(r.unrealized_pnl) + " (" + pctSigned(r.unrealized_pnl_pct) + ")";
        upnl.classList.remove("pos", "neg", "flat");
        upnl.classList.add(pnlClass(r.unrealized_pnl));
      }}
      if (src) src.textContent = r.src;
    }});
  }}

  function applySleeveDom(prefix, sleeve, benchId, benchPx) {{
    setText(prefix + "-nav", money(sleeve.nav));
    setPnl(prefix + "-pnl", sleeve.total_pnl);
    var pctEl = document.getElementById(prefix + "-pnl-pct");
    if (pctEl) {{
      pctEl.textContent = pctSigned(sleeve.total_pnl_pct) + " vs start";
      pctEl.classList.remove("pos", "neg", "flat");
      pctEl.classList.add(pnlClass(sleeve.total_pnl_pct));
    }}
    setText(prefix + "-cash-wt", pctPlain(sleeve.cash_weight_pct));
    setText(prefix + "-cash-amt", money(sleeve.cash));
    setText(prefix + "-cash-sub", "Cash " + money(sleeve.cash));
    setText(prefix + "-footer-nav", money(sleeve.nav));
    if (benchId && benchPx != null) setText(benchId, money(benchPx));
    updateTable(prefix + "-tbody", sleeve.rows);
  }}

  function applyDom(eq, cr, hh, meta, ae, ac, ah) {{
    setText("hh-nav", money(hh.nav));
    setText("eq-nav", money(eq.nav));
    setText("cr-nav", money(cr.nav));
    setPnl("eq-pnl", eq.total_pnl);
    setPnl("cr-pnl", cr.total_pnl);
    setPnl("hh-pnl", hh.total_pnl);

    var eqPct = document.getElementById("eq-pnl-pct");
    if (eqPct) {{
      eqPct.textContent = pctSigned(eq.total_pnl_pct) + " vs start";
      eqPct.classList.remove("pos", "neg", "flat");
      eqPct.classList.add(pnlClass(eq.total_pnl_pct));
    }}
    var crPct = document.getElementById("cr-pnl-pct");
    if (crPct) {{
      crPct.textContent = pctSigned(cr.total_pnl_pct) + " vs start";
      crPct.classList.remove("pos", "neg", "flat");
      crPct.classList.add(pnlClass(cr.total_pnl_pct));
    }}
    var hhPct = document.getElementById("hh-pnl-pct");
    if (hhPct) {{
      hhPct.textContent = pctSigned(hh.total_pnl_pct) + " vs combined start";
      hhPct.classList.remove("pos", "neg", "flat");
      hhPct.classList.add(pnlClass(hh.total_pnl_pct));
    }}

    setText("eq-cash-wt", pctPlain(eq.cash_weight_pct));
    setText("eq-cash-amt", money(eq.cash));
    setText("cr-cash-wt", pctPlain(cr.cash_weight_pct));
    setText("cr-cash-amt", money(cr.cash));
    setText("eq-cash-sub", "Cash " + money(eq.cash));
    setText("cr-cash-sub", "Cash " + money(cr.cash));

    if (meta.spy != null) setText("eq-bench", money(meta.spy));
    if (meta.btc != null) setText("cr-bench", money(meta.btc));

    updateTable("eq-tbody", eq.rows);
    updateTable("cr-tbody", cr.rows);

    if (ae) applySleeveDom("ae", ae, "ae-bench", meta.spy);
    if (ac) applySleeveDom("ac", ac, "ac-bench", meta.btc);
    if (ah) {{
      setText("ah-nav", money(ah.nav));
      setPnl("ah-pnl", ah.total_pnl);
      var ahPct = document.getElementById("ah-pnl-pct");
      if (ahPct) {{
        ahPct.textContent = pctSigned(ah.total_pnl_pct) + " vs combined start";
        ahPct.classList.remove("pos", "neg", "flat");
        ahPct.classList.add(pnlClass(ah.total_pnl_pct));
      }}
    }}
  }}

  async function refresh() {{
    if (inflight) return;
    inflight = true;
    if (btn) btn.disabled = true;

    var eqTickers = (book.equity.positions || []).map(function (p) {{ return p.ticker; }});
    var crTickers = (book.crypto.positions || []).map(function (p) {{ return p.ticker; }});
    var aeTickers = ((book.active_equity || {{}}).positions || []).map(function (p) {{ return p.ticker; }});
    var acTickers = ((book.active_crypto || {{}}).positions || []).map(function (p) {{ return p.ticker; }});
    // Also try to refresh benchmarks
    var eqAll = eqTickers.concat(aeTickers);
    if (eqAll.indexOf("SPY") < 0) eqAll.push("SPY");
    // de-dupe
    eqAll = eqAll.filter(function (t, i, a) {{ return a.indexOf(t) === i; }});
    var crAll = crTickers.concat(acTickers);
    if (crAll.indexOf("BTC-USD") < 0) crAll.push("BTC-USD");
    crAll = crAll.filter(function (t, i, a) {{ return a.indexOf(t) === i; }});

    var cryptoLive = {{ prices: {{}}, ok: false }};
    var equityLive = {{ prices: {{}}, ok: false, any: false }};
    var cryptoErr = null;
    var equityErr = null;

    try {{
      cryptoLive = await fetchCryptoPrices(crAll);
    }} catch (e) {{
      cryptoErr = e;
      cryptoLive = {{ prices: {{}}, ok: false }};
    }}
    try {{
      equityLive = await fetchEquityPrices(eqAll);
    }} catch (e) {{
      equityErr = e;
      equityLive = {{ prices: {{}}, ok: false, any: false }};
    }}

    var eq = recomputeSleeve(book.equity, equityLive.prices, equityLive.any);
    var cr = recomputeSleeve(book.crypto, cryptoLive.prices, cryptoLive.ok);
    var ae = recomputeSleeve(book.active_equity || {{ cash: 0, starting_capital: 0, positions: [] }}, equityLive.prices, equityLive.any);
    var ac = recomputeSleeve(book.active_crypto || {{ cash: 0, starting_capital: 0, positions: [] }}, cryptoLive.prices, cryptoLive.ok);

    var spy = equityLive.prices["SPY"];
    if (typeof spy !== "number") spy = book.equity.spy_last_close;
    var btc = cryptoLive.prices["BTC-USD"];
    if (typeof btc !== "number") btc = book.crypto.btc_last_close;

    var hhStart =
      (Number(book.equity.starting_capital) || 0) +
      (Number(book.crypto.starting_capital) || 0);
    var hhNav = eq.nav + cr.nav;
    var hhPnl = hhNav - hhStart;
    if (Math.abs(hhPnl) < 0.005) hhPnl = 0;
    var hhPnlPct = hhStart ? (hhPnl / hhStart) * 100 : 0;
    if (Math.abs(hhPnlPct) < 1e-9) hhPnlPct = 0;

    var ahStart =
      (Number((book.active_equity || {{}}).starting_capital) || 0) +
      (Number((book.active_crypto || {{}}).starting_capital) || 0);
    var ahNav = ae.nav + ac.nav;
    var ahPnl = ahNav - ahStart;
    if (Math.abs(ahPnl) < 0.005) ahPnl = 0;
    var ahPnlPct = ahStart ? (ahPnl / ahStart) * 100 : 0;
    if (Math.abs(ahPnlPct) < 1e-9) ahPnlPct = 0;

    applyDom(
      eq,
      cr,
      {{ nav: hhNav, total_pnl: hhPnl, total_pnl_pct: hhPnlPct }},
      {{ spy: spy, btc: btc }},
      ae,
      ac,
      {{ nav: ahNav, total_pnl: ahPnl, total_pnl_pct: ahPnlPct }}
    );

    var when = formatWhen(new Date());
    var cryptoOk = !cryptoErr && (crTickers.length === 0 || Object.keys(cryptoLive.prices).length > 0);
    var equityOk = equityLive.any;

    if (cryptoOk && equityOk) {{
      setStatus("live", "Live prices as of " + when + " (crypto + equity)");
    }} else if (cryptoOk && !equityOk) {{
      setStatus(
        "partial",
        "Live prices as of " +
          when +
          " (crypto live; equity on last mark). Equity live quotes unavailable in-browser."
      );
    }} else if (!cryptoOk && equityOk) {{
      setStatus(
        "partial",
        "Live prices as of " +
          when +
          " (equity live; crypto on last mark)."
      );
    }} else {{
      setStatus(
        "mark",
        "Showing last mark as of " +
          (book.as_of_display || book.as_of) +
          ". Live quote fetch failed; retry with Refresh prices."
      );
    }}

    var eqNote = document.getElementById("eq-prices-note");
    if (eqNote) {{
      eqNote.textContent = equityOk
        ? "Equity prices refreshed in-browser (best-effort public quote)."
        : "Equity showing embedded mark prices (live browser quotes blocked or unavailable).";
    }}
    var crNote = document.getElementById("cr-prices-note");
    if (crNote) {{
      crNote.textContent = cryptoOk
        ? "Crypto prices refreshed via CoinGecko."
        : "Crypto showing embedded mark prices (CoinGecko fetch failed).";
    }}
    var aeNote = document.getElementById("ae-prices-note");
    if (aeNote) {{
      aeNote.textContent = equityOk
        ? "Active equity prices refreshed in-browser (best-effort public quote)."
        : "Active equity showing embedded mark prices (live browser quotes blocked or unavailable).";
    }}
    var acNote = document.getElementById("ac-prices-note");
    if (acNote) {{
      acNote.textContent = cryptoOk
        ? "Active crypto prices refreshed via CoinGecko."
        : "Active crypto showing embedded mark prices (CoinGecko fetch failed).";
    }}

    inflight = false;
    if (btn) btn.disabled = false;
  }}

  if (btn) btn.addEventListener("click", function () {{ refresh(); }});
  refresh();
  setInterval(refresh, REFRESH_MS);
}})();
</script>
<script>
(function () {{
  "use strict";
  // Historical marks chart. Reads #pnl-history only; live price refresh must not touch this.
  var histEl = document.getElementById("pnl-history");
  var svg = document.getElementById("pnl-chart");
  if (!histEl || !svg) return;

  var hist;
  try {{
    hist = JSON.parse(histEl.textContent);
  }} catch (e) {{
    return;
  }}

  var metric = (hist && hist.default_metric) || "pnl_pct";
  if (metric === "pnl") metric = "pnl_pct";
  if (metric === "nav") metric = "nav_index";
  var view = (hist && hist.default_view) || "household";
  var range = "all";
  var RANGE_MS = {{
    "1d": 24 * 60 * 60 * 1000,
    "1w": 7 * 24 * 60 * 60 * 1000,
    "1m": 30 * 24 * 60 * 60 * 1000
  }};
  var baseNote = (hist && hist.note) || "";
  var showBh = false;
  if (hist && typeof hist.default_show_bh === "boolean") showBh = hist.default_show_bh;
  else if (hist && typeof hist.default_show_spy === "boolean") showBh = hist.default_show_spy;
  var brushZoom = null; // null | {{ tMin, tMax, yMin, yMax }}
  var noteEl = document.getElementById("pnl-history-note");
  var spyNoteEl = document.getElementById("pnl-spy-note");
  var legendEl = document.getElementById("pnl-legend");
  var btnPnl = document.getElementById("pnl-metric-pnl");
  var btnNav = document.getElementById("pnl-metric-nav");
  var btnRange1d = document.getElementById("pnl-range-1d");
  var btnRange1w = document.getElementById("pnl-range-1w");
  var btnRange1m = document.getElementById("pnl-range-1m");
  var btnRangeAll = document.getElementById("pnl-range-all");
  var btnSpy = document.getElementById("pnl-vs-bh") || document.getElementById("pnl-vs-spy");
  var btnResetZoom = document.getElementById("pnl-reset-zoom");
  var btnViewHh = document.getElementById("pnl-view-household");
  var btnViewEq = document.getElementById("pnl-view-equity");
  var btnViewCr = document.getElementById("pnl-view-crypto");

  // Shared plot geometry (viewBox units) used by render + brush handlers.
  var PLOT = {{ W: 1000, H: 280, pad: {{ l: 64, r: 16, t: 16, b: 40 }} }};
  var lastScales = null; // {{ tMin, tMax, yMin, yMax }} after each render
  var brushDrag = null; // {{ x0, y0, x1, y1 }} in SVG viewBox coords while dragging
  var hoverTipEl = document.getElementById("pnl-hover-tip");
  var hoverSeries = []; // [{{ label, color, pts }}] rebuilt each render
  var hoverActive = false;

  function parseTs(ts) {{
    var d = new Date(ts);
    return isNaN(d.getTime()) ? null : d;
  }}

  function fmtAxisValue(v) {{
    if (metric === "pnl_pct") {{
      var sign = v > 0 ? "+" : "";
      return sign + v.toFixed(Math.abs(v) >= 10 ? 1 : 2) + "%";
    }}
    if (metric === "nav_index") {{
      return v.toFixed(Math.abs(v - 100) >= 10 ? 1 : 2);
    }}
    var abs = Math.abs(v);
    var sign = v < 0 ? "-" : "";
    if (abs >= 1000000) return sign + "$" + (abs / 1000000).toFixed(1) + "M";
    if (abs >= 1000) return sign + "$" + (abs / 1000).toFixed(abs >= 10000 ? 0 : 1) + "k";
    return sign + "$" + abs.toFixed(0);
  }}

  function fmtEt(d) {{
    try {{
      return d.toLocaleString("en-US", {{
        timeZone: "America/New_York",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        hour12: false
      }});
    }} catch (e) {{
      return d.toISOString();
    }}
  }}

  function seriesPoints(name) {{
    var raw = (hist.series && hist.series[name]) || [];
    var out = [];
    raw.forEach(function (p) {{
      var d = parseTs(p.ts);
      if (!d) return;
      var y;
      if (metric === "pnl_pct") {{
        if (p.pnl_pct != null && isFinite(Number(p.pnl_pct))) y = Number(p.pnl_pct);
        else {{
          var start = Number(p.starting_capital);
          var nav = Number(p.nav);
          y = start > 0 ? ((nav / start) - 1) * 100 : 0;
        }}
      }} else if (metric === "nav_index") {{
        if (p.nav_index != null && isFinite(Number(p.nav_index))) y = Number(p.nav_index);
        else {{
          var start2 = Number(p.starting_capital);
          var nav2 = Number(p.nav);
          y = start2 > 0 ? (nav2 / start2) * 100 : 100;
        }}
      }} else if (metric === "nav") {{
        y = Number(p.nav);
      }} else {{
        y = Number(p.pnl);
      }}
      if (!isFinite(y)) return;
      out.push({{ t: d.getTime(), d: d, y: y, ts: p.ts, spy_px: p.spy_px, btc_px: p.btc_px }});
    }});
    out.sort(function (a, b) {{ return a.t - b.t; }});
    return out;
  }}

  function bhKeyForView() {{
    if (view === "equity") return "spy";
    if (view === "crypto") return "btc";
    return "household_bh";
  }}

  function bhLegendKey() {{
    if (view === "equity") return "spy";
    if (view === "crypto") return "btc";
    return "hhbh";
  }}

  function bhLabel() {{
    if (view === "equity") return "SPY B&H";
    if (view === "crypto") return "BTC B&H";
    return "Household B&H";
  }}

  function momLabel() {{
    if (view === "equity") return "Momentum equity";
    if (view === "crypto") return "Momentum crypto";
    return "Momentum household";
  }}

  function actLabel() {{
    if (view === "equity") return "Active equity";
    if (view === "crypto") return "Active crypto";
    return "Active household";
  }}

  function seriesColor(key) {{
    var colors = {{
      hh: "#5b9fd4",
      ah: "#e6c86a",
      eq: "#3ecf8e",
      ae: "#9b7edc",
      cr: "#e6b450",
      ac: "#f0886a",
      spy: "#f0c14a",
      btc: "#f0a05a",
      hhbh: "#c4a35a"
    }};
    return colors[key] || "#8a9bb3";
  }}

  function bhLineClass() {{
    if (view === "equity") return "line-spy";
    if (view === "crypto") return "line-btc";
    return "line-hhbh";
  }}

  function bhDotClass() {{
    if (view === "equity") return "dot-spy";
    if (view === "crypto") return "dot-btc";
    return "dot-hhbh";
  }}

  function updateLegend() {{
    if (!legendEl) return;
    var show = {{
      hh: view === "household",
      ah: view === "household",
      eq: view === "equity",
      ae: view === "equity",
      cr: view === "crypto",
      ac: view === "crypto",
      spy: showBh && view === "equity",
      btc: showBh && view === "crypto",
      hhbh: showBh && view === "household"
    }};
    Array.prototype.forEach.call(legendEl.querySelectorAll("[data-legend]"), function (el) {{
      var key = el.getAttribute("data-legend");
      el.hidden = !show[key];
    }});
  }}

  function filterByRange(pts) {{
    if (range === "all" || !RANGE_MS[range]) return pts;
    var cutoff = Date.now() - RANGE_MS[range];
    return pts.filter(function (p) {{ return p.t >= cutoff; }});
  }}

  function filterByBrush(pts) {{
    if (!brushZoom) return pts;
    return pts.filter(function (p) {{
      return (
        p.t >= brushZoom.tMin &&
        p.t <= brushZoom.tMax &&
        p.y >= brushZoom.yMin &&
        p.y <= brushZoom.yMax
      );
    }});
  }}

  function formatHistoryDuration(ms) {{
    if (!(ms > 0)) return "0h";
    var hours = ms / (60 * 60 * 1000);
    if (hours < 24) return "~" + Math.max(1, Math.round(hours)) + "h";
    var days = hours / 24;
    if (days < 30) return "~" + Math.max(1, Math.round(days)) + "d";
    return "~" + Math.max(1, Math.round(days / 30)) + "mo";
  }}

  function updateRangeNote(nInWindow, nFull, windowEqualsFullHistory, historySpanMs) {{
    if (!noteEl) return;
    var labels = {{ "1d": "1D", "1w": "1W", "1m": "1M", "all": "ALL" }};
    var label = labels[range] || "ALL";
    var primary;
    if (nInWindow < 2) {{
      primary =
        label +
        " · Only " +
        nInWindow +
        " points in this window. History will fill as marks run.";
    }} else if (range !== "all" && windowEqualsFullHistory) {{
      primary =
        label +
        " · full history (" +
        formatHistoryDuration(historySpanMs) +
        ") fits in this window, so the plot matches ALL until more marks accumulate.";
    }} else if (range === "all") {{
      primary = "ALL · showing full history (" + formatHistoryDuration(historySpanMs) + ").";
    }} else {{
      primary =
        label +
        " · " +
        nInWindow +
        " of " +
        nFull +
        " history points in this window.";
    }}
    if (brushZoom) primary += " Drag-zoom active. Reset zoom or double-click to clear.";
    if (baseNote && primary.indexOf(baseNote) === -1) primary += " " + baseNote;
    noteEl.textContent = primary;
    noteEl.hidden = false;
  }}

  function niceTicks(minV, maxV, count) {{
    if (!isFinite(minV) || !isFinite(maxV)) return [0];
    if (minV === maxV) {{
      var pad = Math.max(1, Math.abs(minV) * 0.05);
      minV -= pad;
      maxV += pad;
    }}
    var span = maxV - minV;
    var step = span / Math.max(1, count);
    var mag = Math.pow(10, Math.floor(Math.log(Math.abs(step) || 1) / Math.LN10));
    var norm = step / mag;
    var nice;
    if (norm < 1.5) nice = 1;
    else if (norm < 3) nice = 2;
    else if (norm < 7) nice = 5;
    else nice = 10;
    step = nice * mag;
    var start = Math.floor(minV / step) * step;
    var ticks = [];
    for (var v = start; v <= maxV + step * 0.5; v += step) {{
      ticks.push(v);
      if (ticks.length > 12) break;
    }}
    return ticks;
  }}

  function svgPointFromEvent(evt) {{
    var rect = svg.getBoundingClientRect();
    if (!rect.width || !rect.height) return null;
    var clientX = evt.clientX;
    var clientY = evt.clientY;
    if ((clientX == null || clientY == null) && evt.touches && evt.touches[0]) {{
      clientX = evt.touches[0].clientX;
      clientY = evt.touches[0].clientY;
    }}
    if (clientX == null || clientY == null) return null;
    return {{
      x: ((clientX - rect.left) / rect.width) * PLOT.W,
      y: ((clientY - rect.top) / rect.height) * PLOT.H
    }};
  }}

  function inPlotArea(pt) {{
    var pad = PLOT.pad;
    return (
      pt &&
      pt.x >= pad.l &&
      pt.x <= PLOT.W - pad.r &&
      pt.y >= pad.t &&
      pt.y <= PLOT.H - pad.b
    );
  }}

  function clampToPlot(pt) {{
    var pad = PLOT.pad;
    return {{
      x: Math.max(pad.l, Math.min(PLOT.W - pad.r, pt.x)),
      y: Math.max(pad.t, Math.min(PLOT.H - pad.b, pt.y))
    }};
  }}

  function drawBrushOverlay() {{
    var existing = svg.querySelector(".brush-rect");
    if (existing) existing.remove();
    if (!brushDrag) return;
    var x = Math.min(brushDrag.x0, brushDrag.x1);
    var y = Math.min(brushDrag.y0, brushDrag.y1);
    var w = Math.abs(brushDrag.x1 - brushDrag.x0);
    var h = Math.abs(brushDrag.y1 - brushDrag.y0);
    var rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    rect.setAttribute("class", "brush-rect");
    rect.setAttribute("x", x.toFixed(2));
    rect.setAttribute("y", y.toFixed(2));
    rect.setAttribute("width", Math.max(0, w).toFixed(2));
    rect.setAttribute("height", Math.max(0, h).toFixed(2));
    svg.appendChild(rect);
  }}

  function resetZoom() {{
    brushZoom = null;
    brushDrag = null;
    render();
  }}

  function render() {{
    updateLegend();
    var momKey = view === "equity" ? "equity" : view === "crypto" ? "crypto" : "household";
    var actKey =
      view === "equity"
        ? "active_equity"
        : view === "crypto"
          ? "active_crypto"
          : "active_household";
    var momAll = seriesPoints(momKey);
    var actAll = seriesPoints(actKey);
    var bhAll = seriesPoints(bhKeyForView());
    var mom = filterByBrush(filterByRange(momAll));
    var act = filterByBrush(filterByRange(actAll));
    var spy = showBh ? filterByBrush(filterByRange(bhAll)) : [];
    // Domain calculation uses timeframe-filtered points (before brush filter) unless zoomed.
    var momR = filterByRange(momAll);
    var actR = filterByRange(actAll);
    var spyR = showBh ? filterByRange(bhAll) : [];
    var allRange = momR.concat(actR).concat(spyR);
    var all = mom.concat(act).concat(spy);
    var noteFull = momAll.length ? momAll.length : actAll.length;
    var noteInWindow = momAll.length ? momR.length : actR.length;
    var historyPoints = momAll.length
      ? momAll
      : actAll.slice().sort(function (a, b) {{ return a.t - b.t; }});
    var historySpanMs = historyPoints.length > 1
      ? historyPoints[historyPoints.length - 1].t - historyPoints[0].t
      : 0;
    var windowEqualsFullHistory =
      range !== "all" &&
      !!RANGE_MS[range] &&
      noteInWindow === noteFull;
    updateRangeNote(noteInWindow, noteFull, windowEqualsFullHistory, historySpanMs);

    var W = PLOT.W, H = PLOT.H;
    var pad = PLOT.pad;
    var iw = W - pad.l - pad.r;
    var ih = H - pad.t - pad.b;

    if (!allRange.length) {{
      lastScales = null;
      svg.innerHTML =
        '<text x="500" y="140" text-anchor="middle" class="axis-label">No history yet. History will fill in as daily marks run.</text>';
      return;
    }}

    var tMin, tMax, yMin, yMax;
    if (brushZoom) {{
      tMin = brushZoom.tMin;
      tMax = brushZoom.tMax;
      yMin = brushZoom.yMin;
      yMax = brushZoom.yMax;
    }} else {{
      tMin = allRange[0].t;
      tMax = allRange[0].t;
      yMin = allRange[0].y;
      yMax = allRange[0].y;
      allRange.forEach(function (p) {{
        if (p.t < tMin) tMin = p.t;
        if (p.t > tMax) tMax = p.t;
        if (p.y < yMin) yMin = p.y;
        if (p.y > yMax) yMax = p.y;
      }});
      if (range !== "all" && RANGE_MS[range]) {{
        tMax = Date.now();
        tMin = tMax - RANGE_MS[range];
      }} else if (tMax === tMin) {{
        tMax = tMin + 1;
      }}
      if (metric === "pnl" || metric === "pnl_pct") {{
        yMin = Math.min(yMin, 0);
        yMax = Math.max(yMax, 0);
      }}
      if (metric === "nav_index") {{
        yMin = Math.min(yMin, 100);
        yMax = Math.max(yMax, 100);
      }}
      var yPad = (yMax - yMin) * 0.08 || 1;
      yMin -= yPad;
      yMax += yPad;
    }}
    if (tMax === tMin) tMax = tMin + 1;
    if (yMax === yMin) {{
      yMin -= 1;
      yMax += 1;
    }}
    lastScales = {{ tMin: tMin, tMax: tMax, yMin: yMin, yMax: yMax }};

    function xScale(t) {{
      return pad.l + ((t - tMin) / (tMax - tMin)) * iw;
    }}
    function yScale(y) {{
      return pad.t + ((yMax - y) / (yMax - yMin)) * ih;
    }}

    function pathFor(pts) {{
      if (!pts.length) return "";
      return pts
        .map(function (p, i) {{
          return (i === 0 ? "M" : "L") + xScale(p.t).toFixed(2) + " " + yScale(p.y).toFixed(2);
        }})
        .join(" ");
    }}

    var yTicks = niceTicks(yMin, yMax, 5);
    var parts = [];

    yTicks.forEach(function (v) {{
      var y = yScale(v);
      parts.push(
        '<line class="grid-line" x1="' +
          pad.l +
          '" y1="' +
          y.toFixed(2) +
          '" x2="' +
          (W - pad.r) +
          '" y2="' +
          y.toFixed(2) +
          '" />'
      );
      parts.push(
        '<text class="axis-label" x="' +
          (pad.l - 8) +
          '" y="' +
          (y + 4).toFixed(2) +
          '" text-anchor="end">' +
          fmtAxisValue(v) +
          "</text>"
      );
    }});

    var zeroRef =
      metric === "pnl" || metric === "pnl_pct"
        ? 0
        : metric === "nav_index"
          ? 100
          : null;
    if (zeroRef != null && yMin < zeroRef && yMax > zeroRef) {{
      var zy = yScale(zeroRef);
      parts.push(
        '<line class="zero-line" x1="' +
          pad.l +
          '" y1="' +
          zy.toFixed(2) +
          '" x2="' +
          (W - pad.r) +
          '" y2="' +
          zy.toFixed(2) +
          '" />'
      );
    }}

    parts.push(
      '<line class="axis" x1="' +
        pad.l +
        '" y1="' +
        pad.t +
        '" x2="' +
        pad.l +
        '" y2="' +
        (H - pad.b) +
        '" />'
    );
    parts.push(
      '<line class="axis" x1="' +
        pad.l +
        '" y1="' +
        (H - pad.b) +
        '" x2="' +
        (W - pad.r) +
        '" y2="' +
        (H - pad.b) +
        '" />'
    );

    // X labels: fixed-window endpoints for ranges, data extent for ALL / brush.
    var xLabels = [];
    var labelIdx = [];
    if (brushZoom || (range !== "all" && RANGE_MS[range])) {{
      var midT = tMin + (tMax - tMin) / 2;
      xLabels = [
        {{ t: tMin, d: new Date(tMin) }},
        {{ t: midT, d: new Date(midT) }},
        {{ t: tMax, d: new Date(tMax) }}
      ];
      labelIdx = [0, 1, 2];
    }} else {{
      if (mom.length) xLabels = mom;
      else if (act.length) xLabels = act;
      else xLabels = spy;
      labelIdx = [0];
      if (xLabels.length > 1) labelIdx.push(Math.floor((xLabels.length - 1) / 2));
      if (xLabels.length > 1) labelIdx.push(xLabels.length - 1);
    }}
    var seen = {{}};
    labelIdx.forEach(function (i) {{
      if (seen[i]) return;
      seen[i] = true;
      var p = xLabels[i];
      if (!p) return;
      parts.push(
        '<text class="axis-label" x="' +
          xScale(p.t).toFixed(2) +
          '" y="' +
          (H - 12) +
          '" text-anchor="middle">' +
          fmtEt(p.d) +
          " ET</text>"
      );
    }});

    function drawSeries(pts, lineCls, dotCls, label, radius) {{
      if (!pts.length) return;
      var r = radius != null ? radius : 3;
      parts.push('<path class="' + lineCls + '" d="' + pathFor(pts) + '" />');
      pts.forEach(function (p) {{
        var tooltip = label + " · " + fmtEt(p.d) + " ET: " + fmtAxisValue(p.y);
        if (p.spy_px != null && isFinite(Number(p.spy_px))) {{
          tooltip += " · SPY px $" + Number(p.spy_px).toFixed(2);
        }}
        if (p.btc_px != null && isFinite(Number(p.btc_px))) {{
          tooltip += " · BTC px $" + Number(p.btc_px).toFixed(2);
        }}
        parts.push(
          '<circle class="dot ' +
            dotCls +
            '" cx="' +
            xScale(p.t).toFixed(2) +
            '" cy="' +
            yScale(p.y).toFixed(2) +
            '" r="' +
            r +
            '"><title>' +
            tooltip +
            "</title></circle>"
        );
      }});
    }}

    // Draw B&H last for visibility over overlapping series.
    hoverSeries = [];
    if (view === "household") {{
      drawSeries(mom, "line-hh", "dot-hh", momLabel());
      drawSeries(act, "line-ah", "dot-ah", actLabel());
      if (mom.length) hoverSeries.push({{ label: momLabel(), color: seriesColor("hh"), pts: mom }});
      if (act.length) hoverSeries.push({{ label: actLabel(), color: seriesColor("ah"), pts: act }});
    }} else if (view === "equity") {{
      drawSeries(mom, "line-eq", "dot-eq", momLabel());
      drawSeries(act, "line-ae", "dot-ae", actLabel());
      if (mom.length) hoverSeries.push({{ label: momLabel(), color: seriesColor("eq"), pts: mom }});
      if (act.length) hoverSeries.push({{ label: actLabel(), color: seriesColor("ae"), pts: act }});
    }} else {{
      drawSeries(mom, "line-cr", "dot-cr", momLabel());
      drawSeries(act, "line-ac", "dot-ac", actLabel());
      if (mom.length) hoverSeries.push({{ label: momLabel(), color: seriesColor("cr"), pts: mom }});
      if (act.length) hoverSeries.push({{ label: actLabel(), color: seriesColor("ac"), pts: act }});
    }}
    drawSeries(spy, bhLineClass(), bhDotClass(), bhLabel(), 4.8);
    if (spy.length) {{
      hoverSeries.push({{ label: bhLabel(), color: seriesColor(bhLegendKey()), pts: spy }});
    }}

    svg.setAttribute("viewBox", "0 0 " + W + " " + H);
    svg.innerHTML = parts.join("");
    if (brushDrag) drawBrushOverlay();
    // Re-apply hover highlight after render wipe if pointer is still over chart.
    if (hoverActive) {{
      // no-op here; pointermove will refresh on next move
    }} else {{
      clearHover();
    }}
  }}

  function setMetric(m) {{
    metric = m;
    if (btnPnl) btnPnl.setAttribute("aria-pressed", m === "pnl_pct" ? "true" : "false");
    if (btnNav) btnNav.setAttribute("aria-pressed", m === "nav_index" ? "true" : "false");
    brushZoom = null;
    render();
  }}

  function setView(v) {{
    view = v;
    if (btnViewHh) btnViewHh.setAttribute("aria-pressed", v === "household" ? "true" : "false");
    if (btnViewEq) btnViewEq.setAttribute("aria-pressed", v === "equity" ? "true" : "false");
    if (btnViewCr) btnViewCr.setAttribute("aria-pressed", v === "crypto" ? "true" : "false");
    brushZoom = null;
    render();
  }}

  function setSpy(enabled) {{
    showBh = enabled;
    if (btnSpy) btnSpy.setAttribute("aria-pressed", enabled ? "true" : "false");
    render();
  }}

  function setRange(r) {{
    range = r;
    if (btnRange1d) btnRange1d.setAttribute("aria-pressed", r === "1d" ? "true" : "false");
    if (btnRange1w) btnRange1w.setAttribute("aria-pressed", r === "1w" ? "true" : "false");
    if (btnRange1m) btnRange1m.setAttribute("aria-pressed", r === "1m" ? "true" : "false");
    if (btnRangeAll) btnRangeAll.setAttribute("aria-pressed", r === "all" ? "true" : "false");
    brushZoom = null;
    render();
  }}

  function clearHover() {{
    hoverActive = false;
    if (hoverTipEl) {{
      hoverTipEl.style.display = "none";
      hoverTipEl.setAttribute("aria-hidden", "true");
      hoverTipEl.innerHTML = "";
    }}
    var guide = svg.querySelector(".hover-guide");
    if (guide) guide.remove();
    var hdot = svg.querySelector(".hover-dot");
    if (hdot) hdot.remove();
  }}

  function nearestHoverHit(pt) {{
    if (!lastScales || !hoverSeries.length || !inPlotArea(pt)) return null;
    var pad = PLOT.pad;
    var iw = PLOT.W - pad.l - pad.r;
    var ih = PLOT.H - pad.t - pad.b;
    if (!(iw > 0) || !(ih > 0)) return null;
    var tAt = lastScales.tMin + ((pt.x - pad.l) / iw) * (lastScales.tMax - lastScales.tMin);
    var best = null;
    var maxDist = 28; // viewBox units (~pixels at default width)
    hoverSeries.forEach(function (series) {{
      var pts = series.pts;
      if (!pts.length) return;
      // Nearest point by time, then score by pixel distance to cursor.
      var lo = 0;
      var hi = pts.length - 1;
      while (lo < hi) {{
        var mid = (lo + hi) >> 1;
        if (pts[mid].t < tAt) lo = mid + 1;
        else hi = mid;
      }}
      var candidates = [pts[lo]];
      if (lo > 0) candidates.push(pts[lo - 1]);
      if (lo + 1 < pts.length) candidates.push(pts[lo + 1]);
      candidates.forEach(function (p) {{
        var px = pad.l + ((p.t - lastScales.tMin) / (lastScales.tMax - lastScales.tMin)) * iw;
        var py = pad.t + ((lastScales.yMax - p.y) / (lastScales.yMax - lastScales.yMin)) * ih;
        var dx = px - pt.x;
        var dy = py - pt.y;
        var dist = Math.sqrt(dx * dx + dy * dy);
        // Prefer closeness in y when x is near the vertical (line hover feel).
        var xBias = Math.abs(dx);
        var score = dist + xBias * 0.15;
        if (score > maxDist && Math.abs(dx) > 18) return;
        if (!best || score < best.score) {{
          best = {{
            score: score,
            series: series,
            point: p,
            px: px,
            py: py
          }};
        }}
      }});
    }});
    return best;
  }}

  function showHover(hit, clientPt) {{
    if (!hit || !hoverTipEl) {{
      clearHover();
      return;
    }}
    hoverActive = true;
    var guide = svg.querySelector(".hover-guide");
    if (guide) guide.remove();
    var hdot = svg.querySelector(".hover-dot");
    if (hdot) hdot.remove();
    var pad = PLOT.pad;
    guide = document.createElementNS("http://www.w3.org/2000/svg", "line");
    guide.setAttribute("class", "hover-guide");
    guide.setAttribute("x1", hit.px.toFixed(2));
    guide.setAttribute("x2", hit.px.toFixed(2));
    guide.setAttribute("y1", pad.t);
    guide.setAttribute("y2", (PLOT.H - pad.b).toFixed(2));
    svg.appendChild(guide);
    hdot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    hdot.setAttribute("class", "hover-dot");
    hdot.setAttribute("cx", hit.px.toFixed(2));
    hdot.setAttribute("cy", hit.py.toFixed(2));
    hdot.setAttribute("r", "5.5");
    hdot.setAttribute("fill", hit.series.color);
    svg.appendChild(hdot);

    var p = hit.point;
    var html =
      '<div class="tip-name">' +
      hit.series.label +
      "</div>" +
      '<div class="tip-meta">' +
      fmtEt(p.d) +
      " ET · " +
      fmtAxisValue(p.y) +
      "</div>";
    if (p.spy_px != null && isFinite(Number(p.spy_px))) {{
      html += '<div class="tip-meta">SPY px $' + Number(p.spy_px).toFixed(2) + "</div>";
    }}
    if (p.btc_px != null && isFinite(Number(p.btc_px))) {{
      html += '<div class="tip-meta">BTC px $' + Number(p.btc_px).toFixed(2) + "</div>";
    }}
    hoverTipEl.innerHTML = html;
    hoverTipEl.style.display = "block";
    hoverTipEl.setAttribute("aria-hidden", "false");

    var wrap = document.getElementById("pnl-chart-wrap");
    if (!wrap) return;
    var wrapRect = wrap.getBoundingClientRect();
    var tipW = hoverTipEl.offsetWidth || 160;
    var tipH = hoverTipEl.offsetHeight || 48;
    var left = clientPt.clientX - wrapRect.left + 14;
    var top = clientPt.clientY - wrapRect.top - tipH - 10;
    if (left + tipW > wrapRect.width - 4) left = clientPt.clientX - wrapRect.left - tipW - 14;
    if (top < 4) top = clientPt.clientY - wrapRect.top + 16;
    if (left < 4) left = 4;
    hoverTipEl.style.left = left + "px";
    hoverTipEl.style.top = top + "px";
  }}

  function onHoverMove(evt) {{
    if (brushDrag) {{
      clearHover();
      return;
    }}
    var pt = svgPointFromEvent(evt);
    if (!inPlotArea(pt)) {{
      clearHover();
      return;
    }}
    var hit = nearestHoverHit(pt);
    if (!hit) {{
      clearHover();
      return;
    }}
    showHover(hit, {{ clientX: evt.clientX, clientY: evt.clientY }});
  }}

  function onBrushDown(evt) {{
    clearHover();
    if (evt.button != null && evt.button !== 0) return;
    var pt = svgPointFromEvent(evt);
    if (!inPlotArea(pt) || !lastScales) return;
    evt.preventDefault();
    pt = clampToPlot(pt);
    brushDrag = {{ x0: pt.x, y0: pt.y, x1: pt.x, y1: pt.y }};
    svg.classList.add("pnl-dragging");
    try {{
      document.body.style.userSelect = "none";
    }} catch (e) {{}}
    drawBrushOverlay();
  }}

  function onBrushMove(evt) {{
    if (!brushDrag) return;
    var pt = svgPointFromEvent(evt);
    if (!pt) return;
    evt.preventDefault();
    pt = clampToPlot(pt);
    brushDrag.x1 = pt.x;
    brushDrag.y1 = pt.y;
    drawBrushOverlay();
  }}

  function onBrushUp(evt) {{
    if (!brushDrag) return;
    var drag = brushDrag;
    brushDrag = null;
    svg.classList.remove("pnl-dragging");
    try {{
      document.body.style.userSelect = "";
    }} catch (e) {{}}
    var existing = svg.querySelector(".brush-rect");
    if (existing) existing.remove();
    if (!lastScales) {{
      render();
      return;
    }}
    var dx = Math.abs(drag.x1 - drag.x0);
    var dy = Math.abs(drag.y1 - drag.y0);
    if (dx < 8 && dy < 8) {{
      render();
      return;
    }}
    var pad = PLOT.pad;
    var iw = PLOT.W - pad.l - pad.r;
    var ih = PLOT.H - pad.t - pad.b;
    var x0 = Math.min(drag.x0, drag.x1);
    var x1 = Math.max(drag.x0, drag.x1);
    var y0 = Math.min(drag.y0, drag.y1);
    var y1 = Math.max(drag.y0, drag.y1);
    var tMin = lastScales.tMin + ((x0 - pad.l) / iw) * (lastScales.tMax - lastScales.tMin);
    var tMax = lastScales.tMin + ((x1 - pad.l) / iw) * (lastScales.tMax - lastScales.tMin);
    // SVG y grows downward: top of rect (y0) is higher value domain.
    var yMax = lastScales.yMax - ((y0 - pad.t) / ih) * (lastScales.yMax - lastScales.yMin);
    var yMin = lastScales.yMax - ((y1 - pad.t) / ih) * (lastScales.yMax - lastScales.yMin);
    if (!(tMax > tMin) || !(yMax > yMin)) {{
      render();
      return;
    }}
    brushZoom = {{ tMin: tMin, tMax: tMax, yMin: yMin, yMax: yMax }};
    render();
  }}

  svg.addEventListener("pointerdown", onBrushDown);
  window.addEventListener("pointermove", onBrushMove);
  window.addEventListener("pointerup", onBrushUp);
  window.addEventListener("pointercancel", onBrushUp);
  svg.addEventListener("pointermove", onHoverMove);
  svg.addEventListener("pointerleave", function () {{ clearHover(); }});
  svg.addEventListener("dblclick", function (evt) {{
    evt.preventDefault();
    resetZoom();
  }});
  // Prevent text selection while dragging across the chart.
  svg.addEventListener("selectstart", function (evt) {{
    if (brushDrag) evt.preventDefault();
  }});

  if (btnPnl) btnPnl.addEventListener("click", function () {{ setMetric("pnl_pct"); }});
  if (btnNav) btnNav.addEventListener("click", function () {{ setMetric("nav_index"); }});
  if (btnViewHh) btnViewHh.addEventListener("click", function () {{ setView("household"); }});
  if (btnViewEq) btnViewEq.addEventListener("click", function () {{ setView("equity"); }});
  if (btnViewCr) btnViewCr.addEventListener("click", function () {{ setView("crypto"); }});
  if (btnRange1d) btnRange1d.addEventListener("click", function () {{ setRange("1d"); }});
  if (btnRange1w) btnRange1w.addEventListener("click", function () {{ setRange("1w"); }});
  if (btnRange1m) btnRange1m.addEventListener("click", function () {{ setRange("1m"); }});
  if (btnRangeAll) btnRangeAll.addEventListener("click", function () {{ setRange("all"); }});
  if (btnSpy) btnSpy.addEventListener("click", function () {{ setSpy(!showBh); }});
  if (btnResetZoom) btnResetZoom.addEventListener("click", function () {{ resetZoom(); }});
  setSpy(showBh);
  setMetric(metric);
  setView(view);
}})();
</script>
</body>
</html>
"""



def caps_from_rules(rules: dict, *, has_sector: bool = True) -> dict:
    caps = rules.get("position_caps", {})
    out = {
        "max_single_name_pct": caps.get("max_single_name_pct", 0.15),
        "max_invested_pct": caps.get("max_invested_pct", 0.80),
        "min_cash_pct": caps.get("min_cash_pct", 0.20),
        "max_single_name_pct_display": f"{caps.get('max_single_name_pct', 0.15) * 100:.0f}%",
        "max_invested_pct_display": f"{caps.get('max_invested_pct', 0.80) * 100:.0f}%",
        "min_cash_pct_display": f"{caps.get('min_cash_pct', 0.20) * 100:.0f}%",
    }
    if has_sector:
        out["max_sector_etf_sleeve_pct"] = caps.get("max_sector_etf_sleeve_pct", 0.40)
        out["max_sector_etf_sleeve_pct_display"] = (
            f"{caps.get('max_sector_etf_sleeve_pct', 0.40) * 100:.0f}%"
        )
    return out


def locked_strategy_id(sleeve_key: str, default: str) -> str:
    """Return locked strategy id for an active sleeve, or default."""
    if not ACTIVE_LOCKED.exists():
        return default
    try:
        locked = load_json(ACTIVE_LOCKED)
    except Exception:
        return default
    for item in locked.get("strategies") or []:
        if item.get("sleeve") == sleeve_key and item.get("id"):
            return str(item["id"])
    return default


def mark_active_or_empty(
    *,
    portfolio_path: Path,
    ledger_path: Path,
    rules_path: Path,
    universe_path: Path,
    bench_key: str,
    default_bench: str,
    default_starting: float,
    as_of: str,
    price_decimals: int,
    has_sector: bool,
    strategy_default: str,
    sleeve_key: str,
) -> dict:
    """Mark an active sleeve if present; otherwise return an empty stub."""
    if not portfolio_path.exists():
        return {
            "nav": 0.0,
            "cash": 0.0,
            "invested": 0.0,
            "invested_pct": 0.0,
            "cash_weight_pct": 100.0,
            "starting_capital": default_starting,
            "total_pnl": 0.0,
            "total_pnl_pct": 0.0,
            "unrealized_pnl_total": 0.0,
            "peak_nav": default_starting,
            "drawdown_pct": 0.0,
            "benchmark": default_bench,
            "bench_last_close": None,
            "holdings": [],
            "prices_refreshed": False,
            "prices_ok": 0,
            "prices_attempted": 0,
            "failed_tickers": [],
            "notes": None,
            "any_price_update": False,
            "caps": caps_from_rules(
                {"position_caps": {"max_single_name_pct": 0.15, "min_cash_pct": 0.20}},
                has_sector=has_sector,
            ),
            "vs_benchmark": {"return_pct": 0.0, "same_day": True, "note": "Active sleeve not present."},
            "start_date": None,
            "status": "missing",
            "strategy_id": strategy_default,
        }

    pf = load_json(portfolio_path)
    rules = load_json(rules_path) if rules_path.exists() else {}
    uni = load_json(universe_path) if universe_path.exists() else {}
    bench = uni.get("benchmark", default_bench)
    out = mark_sleeve(
        pf,
        portfolio_path,
        ledger_path,
        bench,
        bench_key,
        default_starting,
        as_of,
        price_decimals=price_decimals,
    )
    out["caps"] = caps_from_rules(rules, has_sector=has_sector)
    start = portfolio_start_date(pf, ledger_path)
    today = datetime.now(TZ).date()
    out["vs_benchmark"] = bench_return_since(bench, start, today, out["bench_last_close"])
    if out["vs_benchmark"].get("same_day"):
        out["vs_benchmark"]["return_pct"] = 0.0
    out["start_date"] = start.isoformat() if start else None
    out["status"] = "booked" if out.get("holdings") else "cash_only"
    out["strategy_id"] = locked_strategy_id(
        sleeve_key, rules.get("strategy_name", strategy_default)
    )
    return out


def main():
    REPORTS.mkdir(parents=True, exist_ok=True)
    now = datetime.now(TZ)
    as_of = now.isoformat(timespec="seconds")
    today = now.date()

    eq_pf = load_json(EQUITY_PORTFOLIO)
    eq_rules = load_json(EQUITY_RULES)
    eq_uni = load_json(EQUITY_UNIVERSE)
    eq_bench = eq_uni.get("benchmark", "SPY")

    equity = mark_sleeve(
        eq_pf,
        EQUITY_PORTFOLIO,
        EQUITY_LEDGER,
        eq_bench,
        "spy_last_close",
        100000.0,
        as_of,
        price_decimals=4,
    )
    equity["caps"] = caps_from_rules(eq_rules, has_sector=True)
    eq_start = portfolio_start_date(eq_pf, EQUITY_LEDGER)
    equity["vs_benchmark"] = bench_return_since(
        eq_bench, eq_start, today, equity["bench_last_close"]
    )
    if equity["vs_benchmark"].get("same_day"):
        equity["vs_benchmark"]["return_pct"] = 0.0
    equity["start_date"] = eq_start.isoformat() if eq_start else None

    crypto_present = CRYPTO_PORTFOLIO.exists()
    if crypto_present:
        cr_pf = load_json(CRYPTO_PORTFOLIO)
        cr_rules = load_json(CRYPTO_RULES)
        cr_uni = load_json(CRYPTO_UNIVERSE)
        cr_bench = cr_uni.get("benchmark", "BTC-USD")
        crypto = mark_sleeve(
            cr_pf,
            CRYPTO_PORTFOLIO,
            CRYPTO_LEDGER,
            cr_bench,
            "btc_last_close",
            25000.0,
            as_of,
            price_decimals=6,
        )
        crypto["caps"] = caps_from_rules(cr_rules, has_sector=False)
        cr_start = portfolio_start_date(cr_pf, CRYPTO_LEDGER)
        crypto["vs_benchmark"] = bench_return_since(
            cr_bench, cr_start, today, crypto["bench_last_close"]
        )
        if crypto["vs_benchmark"].get("same_day"):
            crypto["vs_benchmark"]["return_pct"] = 0.0
        crypto["start_date"] = cr_start.isoformat() if cr_start else None
        crypto["status"] = (
            "booked" if crypto.get("holdings") else "cash_only"
        )
    else:
        crypto = {
            "nav": 0.0,
            "cash": 0.0,
            "invested": 0.0,
            "invested_pct": 0.0,
            "cash_weight_pct": 100.0,
            "starting_capital": 0.0,
            "total_pnl": 0.0,
            "total_pnl_pct": 0.0,
            "holdings": [],
            "prices_refreshed": False,
            "failed_tickers": [],
            "bench_last_close": None,
            "caps": caps_from_rules(
                {"position_caps": {"max_single_name_pct": 0.25, "max_invested_pct": 0.80, "min_cash_pct": 0.20}},
                has_sector=False,
            ),
            "vs_benchmark": {"return_pct": 0.0, "note": "Crypto sleeve not present."},
            "status": "missing",
        }

    hh_nav = round(equity["nav"] + crypto["nav"], 2)
    hh_start = round(equity["starting_capital"] + crypto["starting_capital"], 2)
    hh_pnl = round(hh_nav - hh_start, 2)
    if abs(hh_pnl) < 0.005:
        hh_pnl = 0.0
    hh_pnl_pct = (hh_pnl / hh_start * 100.0) if hh_start else 0.0
    if abs(hh_pnl_pct) < 1e-9:
        hh_pnl_pct = 0.0

    active_equity = mark_active_or_empty(
        portfolio_path=ACTIVE_EQUITY_PORTFOLIO,
        ledger_path=ACTIVE_EQUITY_LEDGER,
        rules_path=ACTIVE_EQUITY_RULES,
        universe_path=ACTIVE_EQUITY_UNIVERSE,
        bench_key="spy_last_close",
        default_bench="SPY",
        default_starting=100000.0,
        as_of=as_of,
        price_decimals=4,
        has_sector=True,
        strategy_default="equity_15m_ema_trend",
        sleeve_key="active_equity",
    )
    active_crypto = mark_active_or_empty(
        portfolio_path=ACTIVE_CRYPTO_PORTFOLIO,
        ledger_path=ACTIVE_CRYPTO_LEDGER,
        rules_path=ACTIVE_CRYPTO_RULES,
        universe_path=ACTIVE_CRYPTO_UNIVERSE,
        bench_key="btc_last_close",
        default_bench="BTC-USD",
        default_starting=25000.0,
        as_of=as_of,
        price_decimals=6,
        has_sector=False,
        strategy_default="crypto_15m_ema_trend",
        sleeve_key="active_crypto",
    )

    ah_nav = round(active_equity["nav"] + active_crypto["nav"], 2)
    ah_start = round(
        active_equity["starting_capital"] + active_crypto["starting_capital"], 2
    )
    ah_pnl = round(ah_nav - ah_start, 2)
    if abs(ah_pnl) < 0.005:
        ah_pnl = 0.0
    ah_pnl_pct = (ah_pnl / ah_start * 100.0) if ah_start else 0.0
    if abs(ah_pnl_pct) < 1e-9:
        ah_pnl_pct = 0.0

    pnl_history = build_pnl_history(
        EQUITY_LEDGER,
        CRYPTO_LEDGER,
        EQUITY_PORTFOLIO,
        CRYPTO_PORTFOLIO,
        equity_start=float(equity.get("starting_capital", 100000.0)),
        crypto_start=float(crypto.get("starting_capital", 25000.0)),
        active_equity_ledger=ACTIVE_EQUITY_LEDGER,
        active_crypto_ledger=ACTIVE_CRYPTO_LEDGER,
        active_equity_portfolio=ACTIVE_EQUITY_PORTFOLIO,
        active_crypto_portfolio=ACTIVE_CRYPTO_PORTFOLIO,
        active_equity_start=float(active_equity.get("starting_capital", 100000.0)),
        active_crypto_start=float(active_crypto.get("starting_capital", 25000.0)),
    )

    data = {
        "as_of": as_of,
        "as_of_display": now.strftime("%Y-%m-%d %H:%M:%S %Z"),
        "currency": "USD",
        "household": {
            "nav": hh_nav,
            "starting_capital": hh_start,
            "total_pnl": round(hh_pnl, 2),
            "total_pnl_pct": round(hh_pnl_pct, 4),
        },
        "equity": equity,
        "crypto": crypto,
        "active": {
            "household": {
                "nav": ah_nav,
                "starting_capital": ah_start,
                "total_pnl": round(ah_pnl, 2),
                "total_pnl_pct": round(ah_pnl_pct, 4),
            },
            "equity": active_equity,
            "crypto": active_crypto,
        },
        "pnl_history": pnl_history,
    }

    # Backward-compatible top-level keys (equity-centric) for any old consumers
    data["nav"] = equity["nav"]
    data["cash"] = equity["cash"]
    data["total_pnl"] = equity["total_pnl"]
    data["holdings"] = equity["holdings"]

    # 2026-10-29: one benchmark start rule, and the scoreboard-first layout.
    import scoreboard
    scoreboard.fix_vs_benchmark(data)
    save_json(DATA_OUT, data)
    save_json(PNL_HISTORY_OUT, pnl_history)
    sb = scoreboard.render_all(
        data, ROOT, strategy_section().replace("./changelog.html", "./changelog.html"),
        architecture_section(),
    )
    for name, v in sb["sleeves"].items():
        print(f"scoreboard {name} nav={v['nav']:.2f} gap={v['gap']:.2f}")

    print(
        f"equity nav={equity['nav']:.2f} pnl={equity['total_pnl']:.2f} "
        f"failed={equity['failed_tickers']}"
    )
    print(
        f"crypto nav={crypto['nav']:.2f} pnl={crypto['total_pnl']:.2f} "
        f"failed={crypto.get('failed_tickers', [])}"
    )
    print(f"household nav={hh_nav:.2f} pnl={hh_pnl:.2f}")
    print(
        f"active_equity nav={active_equity['nav']:.2f} pnl={active_equity['total_pnl']:.2f} "
        f"failed={active_equity.get('failed_tickers', [])}"
    )
    print(
        f"active_crypto nav={active_crypto['nav']:.2f} pnl={active_crypto['total_pnl']:.2f} "
        f"failed={active_crypto.get('failed_tickers', [])}"
    )
    print(f"active_household nav={ah_nav:.2f} pnl={ah_pnl:.2f}")
    counts = pnl_history.get("counts") or {}
    print(
        f"pnl_history points household={counts.get('household')} "
        f"equity={counts.get('equity')} crypto={counts.get('crypto')} "
        f"active_household={counts.get('active_household')} "
        f"active_equity={counts.get('active_equity')} "
        f"active_crypto={counts.get('active_crypto')}"
    )
    print(str(HTML_OUT.resolve()))
    print(str(PNL_HISTORY_OUT.resolve()))
    # Value + quality shadow (2026-11-30): mark on every dashboard run, never fatal.
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from value_quality_shadow import mark as vq_mark
        vq_mark()
    except Exception as e:
        print(f"WARN: value_quality shadow mark failed: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
