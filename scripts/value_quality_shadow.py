#!/usr/bin/env python3
"""Value + quality shadow book for the equity sleeve (started 2026-11-30). Simulated, never booked.

Method: top 20 of reports/value_quality_screen.json (4 valuation + 3 profitability percentile ranks,
S&P 500, TTM), equal weight 4% each = 80% invested, 20% cash, fractional shares. Start NAV = live
momentum equity NAV at start. Quarterly rebalance (first Monday of Mar/Jun/Sep/Dec) by rerunning
scripts/value_quality_screen.py. Hard caps (15% name, 40% sector, 30% AAPL+MSFT+NVDA, 20% cash) are
satisfied by construction. Judge 2026-12-28, checkpoint 2026-12-14.

mark() is called by scripts/mark.py (daily) and scripts/dashboard.py (refreshes). It upserts one
history row per date, so repeated calls in a day overwrite that day's row with the latest mark.
It also records the live vq_satellite book (positions tagged book=vq_satellite) for comparison.

Usage: .venv/bin/python scripts/value_quality_shadow.py --init   (one time, writes state)
       .venv/bin/python scripts/value_quality_shadow.py          (mark)
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "state" / "shadow_value_quality.json"
NY = ZoneInfo("America/New_York")
N, INVESTED = 20, 0.80


def live_prices(tickers):
    import yfinance as yf
    out = {}
    for t in tickers:
        try:
            h = yf.Ticker(t).history(period="1d", interval="1m")
            if h.empty:
                h = yf.Ticker(t).history(period="5d", interval="1d")
            if not h.empty:
                out[t] = round(float(h["Close"].dropna().iloc[-1]), 4)
        except Exception as e:  # keep going; stale names fall back to last price
            print(f"WARN vq price {t}: {e}", file=sys.stderr)
    return out


def _dd(vals):
    pk, m = vals[0], 0.0
    for v in vals:
        pk = max(pk, v)
        m = min(m, v / pk - 1)
    return round(m * 100, 2)


def init():
    if STATE.exists():
        raise SystemExit("shadow_value_quality.json already exists")
    scr = json.loads((ROOT / "reports" / "value_quality_screen.json").read_text())
    pf = json.loads((ROOT / "state" / "portfolio.json").read_text())
    top = scr["top20"][:N]
    px = live_prices(top + ["SPY"])
    nav = float(pf["nav"])
    shares = {t: round(nav * INVESTED / N / px[t], 6) for t in top}
    cash = round(nav - sum(shares[t] * px[t] for t in top), 2)
    now = datetime.now(NY).replace(microsecond=0).isoformat()
    st = dict(
        method=__doc__.strip().split("\n\n")[1].replace("\n", " "),
        start="2026-11-30", start_ts=now, start_nav=round(nav, 2), start_spy=px.get("SPY"),
        start_prices={t: px[t] for t in top}, targets={t: round(INVESTED / N, 4) for t in top},
        shares=shares, cash=cash, peak_nav=round(nav, 2),
        history=[dict(date="2026-11-30", ts=now, nav=round(nav, 2), live_nav=round(nav, 2))],
        screen="reports/value_quality_screen.json", backtest="reports/value_quality_backtest_2026-11-30.json",
        next_rebalance="2027-03-01",
        judge="Checkpoint 2026-12-14, judge 2026-12-28. Promote (raise the live vq_satellite toward a 30-40% "
              "core slice at the 2027-01-04 rebalance) if the shadow leads live equity by >2 pts with no more than "
              "1 pt extra drawdown; kill the shadow if it trails live equity by >2 pts.",
        as_of=now)
    STATE.write_text(json.dumps(st, indent=2) + "\n")
    print(json.dumps(st, indent=1))


def mark(quiet=False):
    if not STATE.exists():
        return None
    st = json.loads(STATE.read_text())
    pf = json.loads((ROOT / "state" / "portfolio.json").read_text())
    sat = {t: p for t, p in (pf.get("positions") or {}).items() if p.get("book") == "vq_satellite"}
    px = live_prices(sorted(set(st["shares"]) | set(sat) | {"SPY"}))
    for t in st["shares"]:
        px.setdefault(t, st.get("last_prices", {}).get(t, st["start_prices"].get(t)))
    nav = round(st["cash"] + sum(n * px[t] for t, n in st["shares"].items()), 2)
    live_nav = float(pf["nav"])
    now = datetime.now(NY).replace(microsecond=0)
    day = now.strftime("%Y-%m-%d")
    row = dict(date=day, ts=now.isoformat(), nav=nav, live_nav=round(live_nav, 2))
    if sat:
        cost = sum(float(p["cost_basis"]) for p in sat.values())
        val = sum(float(p["shares"]) * px.get(t, float(p.get("last_price") or 0)) for t, p in sat.items())
        row["vq_satellite_value"] = round(val, 2)
        row["vq_satellite_ret_on_cost_pct"] = round((val / cost - 1) * 100, 2) if cost else None
    if px.get("SPY") and st.get("start_spy"):
        row["spy_ret_pct"] = round((px["SPY"] / st["start_spy"] - 1) * 100, 2)
    st["history"] = [h for h in st["history"] if h["date"] != day] + [row]
    st["last_prices"] = {t: px[t] for t in st["shares"]}
    st["peak_nav"] = round(max(float(st.get("peak_nav") or nav), nav), 2)
    st["as_of"] = now.isoformat()
    sr = (nav / st["start_nav"] - 1) * 100
    lr = (live_nav / st["start_nav"] - 1) * 100
    st["latest"] = dict(shadow_ret_pct=round(sr, 2), live_ret_pct=round(lr, 2), lead_pts=round(sr - lr, 2),
                        shadow_dd_pct=_dd([h["nav"] for h in st["history"]]),
                        live_dd_pct=_dd([h["live_nav"] for h in st["history"]]))
    STATE.write_text(json.dumps(st, indent=2) + "\n")
    if not quiet:
        print(f"vq_shadow nav={nav} ret={sr:+.2f}% live={lr:+.2f}% lead={sr - lr:+.2f} pts")
    return st["latest"]


if __name__ == "__main__":
    init() if "--init" in sys.argv else mark()
