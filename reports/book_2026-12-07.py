#!/usr/bin/env python3
"""2026-12-07 first-Monday equity momentum v4 monthly rebalance (paper only, never real trades).
Rank buffer: keep momentum names ranked <= 10 (with 252d filter ok); fill open slots (8 names) from the top 8
at 8.75% NAV each (momentum target 70% NAV). VQ satellite untouched (quarterly, next 2027-03-01).
Buys scaled to keep cash >= 20% NAV. Caps checked."""
import json, math, sys
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
import yfinance as yf
BOOK = "--book" in sys.argv
NY = ZoneInfo("America/New_York"); now = datetime.now(NY).replace(microsecond=0); D = now.date().isoformat()
pf_p = Path("state/portfolio.json"); pf = json.load(open(pf_p)); sc = json.load(open("reports/screen_latest.json"))
rules = json.load(open("config/rules.json"))
rank = {r["ticker"]: r["rank"] for r in sc["rankings"]}; ok = {r["ticker"]: r.get("secondary_ok", True) for r in sc["rankings"]}
sector = {r["ticker"]: r["sector"] for r in sc["rankings"]}
HOLD = rules["rebalance"]["rank_buffer"]["hold_if_rank_at_most"]; TOP = rules["rebalance"]["rank_buffer"]["buy_from_top"]; N = 8; W = 0.0875
def live(tks):
    out = {}
    for t in tks:
        h = yf.Ticker(t).history(period="1d", interval="1m")
        if h.empty: h = yf.Ticker(t).history(period="5d", interval="1m")
        out[t] = (round(float(h["Close"].iloc[-1]), 4), h.index[-1].tz_convert(NY).isoformat())
    return out
pos = pf["positions"]
mom = [t for t, p in pos.items() if p.get("book", "momentum") == "momentum"]
px = live(sorted(set(pos) | {r["ticker"] for r in sc["rankings"][:TOP]}))
for t, (p, bar) in px.items():
    assert bar[:10] == D and bar[11:16] >= "09:30", (t, bar)
cash0 = float(pf["cash"]); nav = cash0 + sum(p["shares"] * px[t][0] for t, p in pos.items())
fills = []
def fill(t, side, sh):
    p, bar = px[t]; d = round(sh * p, 2); f = dict(ticker=t, side=side, shares=sh, price=p, dollars=d, bar=bar, book="momentum")
    if side == "SELL": f["realized_pnl"] = round((p - pos[t]["avg_cost"]) * sh, 2)
    fills.append(f)
sells = [t for t in mom if rank.get(t, 99) > HOLD or not ok.get(t, True)]
for t in sells: fill(t, "SELL", pos[t]["shares"])
keep = [t for t in mom if t not in sells]
buys = [r["ticker"] for r in sc["rankings"][:TOP] if r["ticker"] not in pos and r.get("secondary_ok", True)][: max(0, N - len(keep))]
cash = cash0 + sum(f["dollars"] for f in fills)
per = W * nav
room = cash - 0.20 * nav
scale = min(1.0, room / (per * len(buys))) if buys else 1.0
for t in buys:
    n = math.floor(per * scale / px[t][0])
    if n > 0: fill(t, "BUY", n)
cash1 = round(cash0 + sum(f["dollars"] for f in fills if f["side"] == "SELL") - sum(f["dollars"] for f in fills if f["side"] == "BUY"), 2)
newpos = json.loads(json.dumps(pos))
for f in fills:
    t = f["ticker"]
    if f["side"] == "SELL": del newpos[t]
    else: newpos[t] = dict(shares=f["shares"], avg_cost=f["price"], cost_basis=f["dollars"], sector=sector.get(t, "other"), opened_at=now.isoformat(), book="momentum")
for t, p in newpos.items():
    p["last_price"] = px[t][0]; p["market_value"] = round(p["shares"] * px[t][0], 2)
inv = round(sum(p["market_value"] for p in newpos.values()), 2); nav1 = round(cash1 + inv, 2)
w = {t: round(p["market_value"] / nav1 * 100, 2) for t, p in newpos.items()}
etf = {t for t in newpos if t.startswith("XL")}
chk = dict(cash_pct=round(cash1 / nav1 * 100, 2), max_name=max(w.values()), sector_etf_pct=round(sum(w[t] for t in etf), 2),
    aapl_msft_nvda=round(sum(w.get(t, 0) for t in ("AAPL", "MSFT", "NVDA")), 2),
    momentum_pct=round(sum(w[t] for t, p in newpos.items() if p.get("book", "momentum") == "momentum"), 2),
    vq_pct=round(sum(w[t] for t, p in newpos.items() if p.get("book") == "vq_satellite"), 2))
assert chk["cash_pct"] >= 19.9 and chk["max_name"] <= 15.5 and chk["sector_etf_pct"] <= 40.5 and chk["aapl_msft_nvda"] <= 30.5, chk
out = dict(ts=now.isoformat(), nav_before=round(nav, 2), sells=sells, keep=keep, buys=buys, buy_scale=round(scale, 4), fills=fills,
    cash_before=cash0, cash_after=cash1, nav_after=nav1, weights=w, checks=chk)
print(json.dumps(out, indent=1))
if BOOK:
    json.dump(out, open(f"reports/rebalance_{D}.json", "w"), indent=2)
    pf.update(positions=newpos, cash=cash1, nav=nav1, as_of=now.isoformat(), last_trade_batch=f"rebalance_{D}",
        notes=f"First-Monday monthly rebalance {D} (rule v4, standing order 2026-10-05): sold {', '.join(sells) or 'none'} (rank > {HOLD}); bought {', '.join(buys) or 'none'} at 8.75% NAV each. VQ satellite untouched. Live yfinance 1m prices after the open. Caps checked.")
    pf["total_pnl"] = round(nav1 - pf["starting_capital"], 2); pf["total_pnl_pct"] = round(pf["total_pnl"] / pf["starting_capital"] * 100, 3)
    pf["peak_nav"] = max(float(pf.get("peak_nav") or nav1), nav1); pf["drawdown_pct"] = round((nav1 / pf["peak_nav"] - 1) * 100, 2)
    json.dump(pf, open(pf_p, "w"), indent=2)
    with open("state/ledger.jsonl", "a") as L:
        L.write(json.dumps(dict(ts=now.isoformat(), type="trade_batch", approval="Jordan standing order 2026-10-05", source=f"reports/rebalance_{D}.json",
            price_source="yfinance 1m last close", last_trade_batch=f"rebalance_{D}", fills=fills, cash_before=cash0, cash_after=cash1, nav_after=nav1, invested=inv)) + "\n")
    print("BOOKED")
