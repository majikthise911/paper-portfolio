#!/usr/bin/env python3
"""2026-12-28 weekly pass: VQ satellite judge = KILL (paper only, never real trades).
Judge mark 09:31 ET (reports/shadows_result_2026-12-28.json): satellite -2.85% on cost vs momentum core +0.37% since 11/30, gap -3.22 pts, kill line -3.
Sells every position tagged book=vq_satellite at live yfinance 1m prices after the open. Proceeds stay as sleeve cash until the 2027-01-04 first-Monday rebalance."""
import json, sys
from datetime import datetime
from zoneinfo import ZoneInfo
import yfinance as yf
BOOK = "--book" in sys.argv
NY = ZoneInfo("America/New_York"); now = datetime.now(NY).replace(microsecond=0); D = now.date().isoformat()
def live(t):
    for per, iv in (("1d", "1m"), ("5d", "1m")):
        h = yf.Ticker(t).history(period=per, interval=iv)
        if not h.empty: return round(float(h["Close"].iloc[-1]), 4), h.index[-1].tz_convert(NY).isoformat()
    raise SystemExit("no price " + t)
pf = json.load(open("state/portfolio.json")); pos = pf["positions"]
sat = [t for t, p in pos.items() if p.get("book") == "vq_satellite"]
px = {t: live(t) for t in pos}
fills = []
for t in sat:
    p, bar = px[t]; sh = pos[t]["shares"]; d = round(sh * p, 2)
    fills.append(dict(ticker=t, side="SELL", shares=sh, price=p, dollars=d, bar=bar, book="vq_satellite", realized_pnl=round((p - pos[t]["avg_cost"]) * sh, 2)))
cash1 = round(pf["cash"] + sum(f["dollars"] for f in fills), 2)
newpos = {t: dict(q) for t, q in pos.items() if t not in sat}
for t, q in newpos.items(): q["last_price"] = px[t][0]; q["market_value"] = round(q["shares"] * px[t][0], 2)
nav1 = round(cash1 + sum(q["market_value"] for q in newpos.values()), 2)
cost = round(sum(pos[t]["cost_basis"] for t in sat), 2); proceeds = round(sum(f["dollars"] for f in fills), 2)
out = dict(ts=now.isoformat(), decision="KILL vq_satellite", fills=fills, sold_names=len(fills), cost=cost, proceeds=proceeds,
    realized=round(sum(f["realized_pnl"] for f in fills), 2), ret_on_cost_pct=round((proceeds / cost - 1) * 100, 2), cash_after=cash1, nav_after=nav1, cash_pct=round(cash1 / nav1 * 100, 2))
print(json.dumps({k: v for k, v in out.items() if k != "fills"}, indent=1))
if BOOK:
    json.dump(out, open(f"reports/kill_vq_{D}.json", "w"), indent=2)
    pf.update(positions=newpos, cash=cash1, nav=nav1, as_of=now.isoformat(), last_trade_batch=f"kill_vq_{D}",
        notes=f"{D}: VQ satellite killed at its judge (trailed the momentum core by 3.22 pts, kill line 3). All {len(fills)} names sold at live 1m prices after the open. Proceeds held as cash until the 2027-01-04 first-Monday rebalance.")
    pf["total_pnl"] = round(nav1 - pf["starting_capital"], 2); pf["total_pnl_pct"] = round(pf["total_pnl"] / pf["starting_capital"] * 100, 4)
    pf["peak_nav"] = max(pf["peak_nav"], nav1); pf["drawdown_pct"] = round((nav1 / pf["peak_nav"] - 1) * 100, 4)
    json.dump(pf, open("state/portfolio.json", "w"), indent=2)
    with open("state/ledger.jsonl", "a") as L:
        L.write(json.dumps(dict(ts=now.isoformat(), type="trade_batch", approval="Jordan standing order 2026-10-05; vq_satellite kill rule (judge 2026-12-28)", source=f"reports/kill_vq_{D}.json",
            price_source="yfinance 1m last close", last_trade_batch=f"kill_vq_{D}", fills=fills, cash_after=cash1, nav_after=nav1)) + "\n")
    r = json.load(open("config/rules.json"))
    r["vq_satellite"]["status"] = "killed"; r["vq_satellite"]["killed"] = D
    r["vq_satellite"]["killed_note"] = f"Killed {D} at its judge: -2.85% on cost vs momentum core +0.37% since 11/30 (gap -3.22 pts, kill line 3). Sale realized {out['realized']}. Budget returns to the momentum core at the 2027-01-04 rebalance."
    json.dump(r, open("config/rules.json", "w"), indent=2)
    print("BOOKED")
