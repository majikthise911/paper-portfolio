#!/usr/bin/env python3
"""2026-11-30 midday booking (paper only, Jordan standing order 2026-10-05 + 11/30 chat "if you think it's worth it then do it").
Momentum equity: retire the mean-reversion satellite (sell all 8 names) and fund a value + quality
satellite: top 15 of reports/value_quality_screen.json, equal weight, 10% of equity NAV total,
whole shares (rounded to nearest), tagged book=vq_satellite so allocate.py ignores them.
Momentum core (book=momentum) untouched. Caps checked. Usage: add --book to write state."""
import json, sys
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
sys.path.insert(0, "scripts")
from value_quality_shadow import live_prices

BOOK = "--book" in sys.argv
NY = ZoneInfo("America/New_York")
now = datetime.now(NY).replace(microsecond=0)
pf_p = Path("state/portfolio.json")
pf = json.load(open(pf_p))
scr = json.load(open("reports/value_quality_screen.json"))
meta = {r["ticker"]: r for r in scr["rankings"]}
pos = json.loads(json.dumps(pf["positions"]))
mom = {t for t, p in pos.items() if p.get("book", "momentum") == "momentum"}
top = [t for t in scr["top20"] if t not in mom][:15]
px = live_prices(sorted(set(pos) | set(top)))
missing = [t for t in set(pos) | set(top) if t not in px]
assert not missing, missing
cash0 = float(pf["cash"])
nav0 = round(cash0 + sum(p["shares"] * px[t] for t, p in pos.items()), 2)
fills = []
cash = cash0
for t in [t for t, p in pos.items() if p.get("book") == "mr_satellite"]:
    p = pos.pop(t); d = round(p["shares"] * px[t], 2); cash += d
    fills.append(dict(ticker=t, side="SELL", shares=p["shares"], price=px[t], dollars=d, ts=now.isoformat(),
                      book="mr_satellite", realized_pnl=round((px[t] - p["avg_cost"]) * p["shares"], 2)))
per = nav0 * 0.10 / len(top)
for t in top:
    n = max(1, round(per / px[t]))
    d = round(n * px[t], 2); cash -= d
    fills.append(dict(ticker=t, side="BUY", shares=n, price=px[t], dollars=d, ts=now.isoformat(), book="vq_satellite"))
    pos[t] = dict(shares=n, avg_cost=px[t], cost_basis=d, sector=meta[t]["gics_sector"].lower().replace(" ", "_"),
                  opened_at=now.isoformat(), book="vq_satellite")
cash = round(cash, 2)
for t, p in pos.items():
    p["last_price"] = px[t]; p["market_value"] = round(p["shares"] * px[t], 2)
inv = round(sum(p["market_value"] for p in pos.values()), 2)
nav1 = round(cash + inv, 2)
w = {t: p["market_value"] / nav1 * 100 for t, p in pos.items()}
secs = {}
for t, p in pos.items():
    secs[p["sector"]] = secs.get(p["sector"], 0) + w[t]
chk = dict(cash_pct=round(cash / nav1 * 100, 2), max_name=round(max(w.values()), 2), max_sector=round(max(secs.values()), 2),
           aapl_msft_nvda=round(sum(w.get(t, 0) for t in ("AAPL", "MSFT", "NVDA")), 2),
           momentum_pct=round(sum(w[t] for t, p in pos.items() if p.get("book", "momentum") == "momentum"), 2),
           vq_satellite_pct=round(sum(w[t] for t, p in pos.items() if p.get("book") == "vq_satellite"), 2),
           energy_total_pct=round(secs.get("energy", 0), 2))
assert chk["cash_pct"] >= 19.5 and chk["max_name"] <= 15.5 and chk["max_sector"] <= 40.5 and chk["aapl_msft_nvda"] <= 30.5, chk
realized = round(sum(f.get("realized_pnl", 0) for f in fills), 2)
out = dict(ts=now.isoformat(), nav_before=nav0, nav_after=nav1, cash_before=cash0, cash_after=cash, checks=chk,
           mr_satellite_realized_pnl=realized, fills=fills)
print(json.dumps(out, indent=1))
if BOOK:
    Path("reports/rebalance_vq_2026-11-30.json").write_text(json.dumps(out, indent=1) + "\n")
    pf["positions"] = pos; pf["cash"] = cash; pf["nav"] = nav1; pf["as_of"] = now.isoformat()
    pf["last_trade_batch"] = "vq_satellite_2026-11-30"
    pf["notes"] = ("2026-11-30 midday (standing order + Jordan 11/30 'if worth it, do it'): MR satellite retired "
                   "(8 names sold), value + quality satellite funded (top 15, ~10% of NAV). Momentum core untouched. Caps checked.")
    pf["total_pnl"] = round(nav1 - pf["starting_capital"], 2)
    pf["total_pnl_pct"] = round(pf["total_pnl"] / pf["starting_capital"] * 100, 3)
    pf["peak_nav"] = max(float(pf.get("peak_nav") or nav1), nav1)
    pf["drawdown_pct"] = round((nav1 / pf["peak_nav"] - 1) * 100, 2)
    pf_p.write_text(json.dumps(pf, indent=2) + "\n")
    with open("state/ledger.jsonl", "a") as L:
        L.write(json.dumps(dict(ts=now.isoformat(), type="trade_batch", approval="Jordan standing order 2026-10-05; 11/30 chat",
                                source="reports/rebalance_vq_2026-11-30.json", price_source="yfinance 1m last close",
                                last_trade_batch="vq_satellite_2026-11-30", fills=fills, cash_before=cash0,
                                cash_after=cash, nav_after=nav1, invested=inv)) + "\n")
    print("BOOKED")
