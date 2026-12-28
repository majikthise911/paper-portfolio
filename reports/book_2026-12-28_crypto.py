#!/usr/bin/env python3
"""2026-12-28 Momentum crypto v3 weekly top-up (paper only). Books sleeves/crypto/reports/proposal_2026-12-28.json at live prices.
Also advances shadow_v2_plain.json is done in shadows script."""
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
px = {t: live(t) for t in set(pf["positions"]) | {x["ticker"] for x in prop["trades"]}}
pos = json.loads(json.dumps(pf["positions"])); cash = float(pf["cash"]); fills = []
for tr in prop["trades"]:
    t = tr["ticker"]; p, bar = px[t]
    if tr["side"] == "BUY":
        sh = round(tr["dollars"] / p, 6); d = round(sh * p, 2); assert d <= cash
        q = pos.setdefault(t, dict(shares=0.0, cost_basis=0.0, avg_cost=0.0)); q["shares"] = round(q["shares"] + sh, 6); q["cost_basis"] = round(q["cost_basis"] + d, 2); q["avg_cost"] = round(q["cost_basis"] / q["shares"], 4)
        cash = round(cash - d, 2); fills.append(dict(ticker=t, side="BUY", shares=sh, price=p, dollars=d, bar=bar))
    else:
        sh = min(round(tr["shares"], 6), pos[t]["shares"]); d = round(sh * p, 2); rp = round((p - pos[t]["avg_cost"]) * sh, 2)
        q = pos[t]; q["shares"] = round(q["shares"] - sh, 6); q["cost_basis"] = round(q["avg_cost"] * q["shares"], 2)
        cash = round(cash + d, 2); fills.append(dict(ticker=t, side="SELL", shares=sh, price=p, dollars=d, bar=bar, realized_pnl=rp))
for t, q in pos.items(): q["last_price"] = px.get(t, (q.get("last_price"),))[0]; q["market_value"] = round(q["shares"] * q["last_price"], 2)
nav1 = round(cash + sum(q["market_value"] for q in pos.values()), 2)
out = dict(ts=now.isoformat(), fills=fills, cash_after=cash, nav_after=nav1, cash_pct=round(cash / nav1 * 100, 2), btc_pct=round(pos["BTC-USD"]["market_value"] / nav1 * 100, 2), gate=prop.get("trend_gate"))
print(json.dumps(out, indent=1))
if BOOK:
    json.dump(out, open(f"reports/rebalance_{D}_crypto.json", "w"), indent=2)
    pf.update(positions=pos, cash=cash, nav=nav1, as_of=now.isoformat(), last_trade_batch=f"crypto_v3_{D}")
    pf["total_pnl"] = round(nav1 - pf["starting_capital"], 2); pf["total_pnl_pct"] = round(pf["total_pnl"] / pf["starting_capital"] * 100, 3)
    pf["drawdown_pct"] = round((nav1 / pf["peak_nav"] - 1) * 100, 2); pf["btc_last_close"] = px["BTC-USD"][0]
    json.dump(pf, open(cp, "w"), indent=2)
    with open("sleeves/crypto/state/ledger.jsonl", "a") as L:
        L.write(json.dumps(dict(ts=now.isoformat(), type="trade_batch", sleeve="crypto", approval="Jordan standing order 2026-10-05; rule v3 weekly trim to target",
            source=f"reports/rebalance_{D}_crypto.json", price_source="yfinance 1m last close", last_trade_batch=f"crypto_v3_{D}", fills=fills, cash_after=cash, nav_after=nav1)) + "\n")
    print("BOOKED")
