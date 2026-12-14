#!/usr/bin/env python3
"""2026-12-14 Momentum crypto v3 (BTC 200d trend gate promoted) booking at live prices. Paper only.
Books sleeves/crypto/reports/proposal_2026-12-14.json (sells only: trim BTC to 40%, exit LINK).
Starts shadow_v2_plain.json from the pre-trade book (plain v2 control for the v3 kill rule)."""
import json, sys
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
import yfinance as yf
BOOK = "--book" in sys.argv
NY = ZoneInfo("America/New_York"); now = datetime.now(NY).replace(microsecond=0); D = now.date().isoformat()
def live(t):
    for per, iv in (("1d", "1m"), ("5d", "1m")):
        h = yf.Ticker(t).history(period=per, interval=iv)
        if not h.empty: return round(float(h["Close"].iloc[-1]), 4), h.index[-1].tz_convert(NY).isoformat()
cp = Path("sleeves/crypto/state/portfolio.json"); pf = json.load(open(cp)); prop = json.load(open(f"sleeves/crypto/reports/proposal_{D}.json"))
assert all(t["side"] == "SELL" for t in prop["trades"])
px = {t: live(t) for t in pf["positions"]}
nav0 = pf["cash"] + sum(p["shares"] * px[t][0] for t, p in pf["positions"].items())
shadow = dict(method="Plain crypto v2 (BTC 50% core + top-2 alts 15%, 252d filter, no trend gate), simulated weekly at Monday prices, never booked. Control for live v3.",
    start=D, start_nav=round(nav0, 2), shares={t: p["shares"] for t, p in pf["positions"].items()}, cash=pf["cash"], peak_nav=round(nav0, 2), as_of=now.isoformat(),
    history=[dict(date=D, nav=round(nav0, 2), live_v3_nav=round(nav0, 2), targets={"BTC-USD": 0.5, "LINK-USD": 0.15})],
    judge="2027-01-11: revert live to plain v2 if live v3 trails this shadow by more than 2 pts.")
pos = json.loads(json.dumps(pf["positions"])); cash = float(pf["cash"]); fills = []
for tr in prop["trades"]:
    t = tr["ticker"]; p, bar = px[t]; sh = min(tr["shares"], pos[t]["shares"]); d = round(sh * p, 2)
    fills.append(dict(ticker=t, side="SELL", shares=sh, price=p, dollars=d, bar=bar, realized_pnl=round((p - pos[t]["avg_cost"]) * sh, 2)))
    cash = round(cash + d, 2); pos[t]["shares"] = round(pos[t]["shares"] - sh, 6)
    if pos[t]["shares"] <= 1e-6: del pos[t]
    else: pos[t]["cost_basis"] = round(pos[t]["avg_cost"] * pos[t]["shares"], 2)
for t, q in pos.items(): q["last_price"] = px[t][0]; q["market_value"] = round(q["shares"] * px[t][0], 2)
nav1 = round(cash + sum(q["market_value"] for q in pos.values()), 2)
out = dict(ts=now.isoformat(), nav_before=round(nav0, 2), fills=fills, cash_after=cash, nav_after=nav1, cash_pct=round(cash / nav1 * 100, 2),
    btc_pct=round(pos["BTC-USD"]["market_value"] / nav1 * 100, 2), gate=prop["trend_gate"], realized=round(sum(f["realized_pnl"] for f in fills), 2))
print(json.dumps(out, indent=1))
if BOOK:
    json.dump(out, open(f"reports/rebalance_{D}_crypto.json", "w"), indent=2)
    json.dump(shadow, open("sleeves/crypto/state/shadow_v2_plain.json", "w"), indent=2)
    pf.update(positions=pos, cash=cash, nav=nav1, as_of=now.isoformat(), last_trade_batch=f"crypto_v3_{D}",
        notes=f"Rule v3 {D}: BTC 200d trend gate promoted from shadow. BTC {prop['trend_gate']['btc_vs_sma_pct']}% vs its 200d SMA, so 40% BTC, 60% cash, no alts. Trimmed BTC, sold LINK.")
    pf["total_pnl"] = round(nav1 - pf["starting_capital"], 2); pf["total_pnl_pct"] = round(pf["total_pnl"] / pf["starting_capital"] * 100, 3)
    pf["drawdown_pct"] = round((nav1 / pf["peak_nav"] - 1) * 100, 2); pf["btc_last_close"] = px["BTC-USD"][0]
    json.dump(pf, open(cp, "w"), indent=2)
    with open("sleeves/crypto/state/ledger.jsonl", "a") as L:
        L.write(json.dumps(dict(ts=now.isoformat(), type="trade_batch", sleeve="crypto", approval="Jordan standing order 2026-10-05; trend gate promoted at its 12/14 judge",
            source=f"reports/rebalance_{D}_crypto.json", price_source="yfinance 1m last close", last_trade_batch=f"crypto_v3_{D}", fills=fills, cash_after=cash, nav_after=nav1)) + "\n")
    print("BOOKED")
