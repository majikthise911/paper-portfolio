#!/usr/bin/env python3
"""2026-12-14 weekly pass: BTC accumulation tranche 2 (paper only, never real trades).
Same mechanics as reports/book_2026-12-07_crypto.py part 2: fixed tranche from book.json, cash transfer
Active equity -> Active crypto, BUY BTC-USD into lot btc_accum, Active equity min_cash_pct lowered by the
transferred dollars. Also checks the extra-tranche trigger (any completed daily BTC close < $40,000 since 12/04)."""
import json, sys
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
import yfinance as yf
BOOK = "--book" in sys.argv
NY = ZoneInfo("America/New_York"); now = datetime.now(NY).replace(microsecond=0); D = now.date().isoformat()
def live(t):
    for per, iv in (("1d", "1m"), ("5d", "1m"), ("5d", "1d")):
        h = yf.Ticker(t).history(period=per, interval=iv)
        if not h.empty: return round(float(h["Close"].iloc[-1]), 4), h.index[-1].tz_convert(NY).isoformat()
    raise SystemExit("no price " + t)
ae_p = Path("sleeves/active/equity/state/portfolio.json"); ae = json.load(open(ae_p))
ac_p = Path("sleeves/active/crypto/state/portfolio.json"); ac = json.load(open(ac_p))
rp = Path("sleeves/active/equity/config/rules.json"); rules = json.load(open(rp))
bp = Path("sleeves/active/btc_accum/state/book.json"); book = json.load(open(bp))
assert D in book["schedule"] and not any(t["date"] == D for t in book["tranches"]), "not a tranche day or already booked"
closes = yf.Ticker("BTC-USD").history(period="1mo", interval="1d")["Close"].dropna()
closes = {str(i.date()): round(float(v), 2) for i, v in closes.items() if "2026-12-04" <= str(i.date()) < D}
extra = (not book["extra_tranche"]["used"]) and any(v < 40000 for v in closes.values())
n_tr = 2 if extra else 1
px = {t: live(t) for t in sorted(set(ae["positions"]) | set(ac["positions"]) | {"BTC-USD"})}
btc, bar = px["BTC-USD"]
ae_nav = round(float(ae["cash"]) + sum(p["shares"] * px[t][0] for t, p in ae["positions"].items()), 2)
fills = []; adol_tot = 0.0
apos = json.loads(json.dumps(ac["positions"])); b = apos["BTC-USD"]; lot = b["lots"]["btc_accum"]
for i in range(n_tr):
    tid = "tranche_2" if i == 0 else "extra_tranche"
    sh = round(book["tranche_usd"] / btc, 6); d = round(sh * btc, 2); adol_tot += d
    lot["shares"] = round(lot["shares"] + sh, 6); lot["cost_basis"] = round(lot["cost_basis"] + d, 2)
    fills.append(dict(ticker="BTC-USD", side="BUY", shares=sh, price=btc, dollars=d, bar=bar, book="btc_accum", tranche=tid))
adol_tot = round(adol_tot, 2)
assert float(ae["cash"]) >= adol_tot, (ae["cash"], adol_tot)
lot["avg_cost"] = round(lot["cost_basis"] / lot["shares"], 4)
b["shares"] = round(sum(l["shares"] for l in b["lots"].values()), 6); b["cost_basis"] = round(sum(l["cost_basis"] for l in b["lots"].values()), 2); b["avg_cost"] = round(b["cost_basis"] / b["shares"], 4)
for t, q in apos.items(): q["last_price"] = px[t][0]; q["market_value"] = round(q["shares"] * px[t][0], 2)
old_floor = float(rules["position_caps"]["min_cash_pct"]); ae_nav_after = round(ae_nav - adol_tot, 2)
new_floor = round(max(0.0, (old_floor * ae_nav - adol_tot) / ae_nav_after), 4)
ae_cash1 = round(float(ae["cash"]) - adol_tot, 2); ac_cash1 = round(float(ac["cash"]), 2)
ac_nav1 = round(ac_cash1 + sum(q["market_value"] for q in apos.values()), 2)
out = dict(ts=now.isoformat(), btc=btc, bar=bar, closes_since_1204=closes, extra_triggered=extra, fills=fills, dollars=adol_tot,
    ae_cash_before=float(ae["cash"]), ae_cash_after=ae_cash1, ae_nav_after=ae_nav_after, ac_nav_after=ac_nav1, floor_before=old_floor, floor_after=new_floor,
    lot=lot, lot_value=round(lot["shares"] * btc, 2), lot_pnl_vs_cash=round(lot["shares"] * btc - lot["cost_basis"], 2))
print(json.dumps(out, indent=1))
if BOOK:
    for f in fills:
        book["tranches"].append(dict(id=f["tranche"], date=D, ts=now.isoformat(), shares=f["shares"], price=btc, dollars=f["dollars"], bar=bar,
            active_equity_min_cash_pct_before=old_floor, active_equity_min_cash_pct_after=new_floor))
    if extra: book["extra_tranche"]["used"] = True; book["extra_tranche"]["used_on"] = D
    book.update(shares=lot["shares"], cost_basis=lot["cost_basis"], avg_cost=lot["avg_cost"], market_value=out["lot_value"], pnl_vs_cash=out["lot_pnl_vs_cash"], as_of=now.isoformat())
    ae["cash"] = ae_cash1; ae["nav"] = ae_nav_after; ae["as_of"] = now.isoformat()
    ae["starting_capital"] = round(float(ae["starting_capital"]) - adol_tot, 2); ae["peak_nav"] = round(float(ae["peak_nav"]) - adol_tot, 2)
    ae.setdefault("transfers", []).append(dict(ts=now.isoformat(), to="active_crypto", dollars=adol_tot, purpose="btc_accum " + "+".join(f["tranche"] for f in fills)))
    ae["total_pnl"] = round(ae_nav_after - ae["starting_capital"], 2); ae["total_pnl_pct"] = round(ae["total_pnl"] / ae["starting_capital"] * 100, 4)
    ae["drawdown_pct"] = round((ae_nav_after / ae["peak_nav"] - 1) * 100, 4)
    json.dump(ae, open(ae_p, "w"), indent=2)
    with open("sleeves/active/equity/state/ledger.jsonl", "a") as L:
        L.write(json.dumps(dict(ts=now.isoformat(), type="trade_batch", sleeve="active_equity", fills=[], transfer=dict(to="active_crypto", dollars=adol_tot, purpose="btc_accum"),
            approval="Jordan 2026-12-04 BTC accumulation decision", cash_after=ae_cash1, nav_after=ae_nav_after, starting_capital_after=ae["starting_capital"])) + "\n")
    rules["position_caps"]["min_cash_pct"] = new_floor
    rules["position_caps"]["min_cash_note"] = f"{D}: lowered from {old_floor} by the btc_accum transfer (same dollar floor minus satellite cash). Recomputed each tranche. See sleeves/active/btc_accum/state/book.json."
    json.dump(rules, open(rp, "w"), indent=2)
    ac["positions"] = apos; ac["cash"] = ac_cash1; ac["nav"] = ac_nav1; ac["as_of"] = now.isoformat()
    ac["starting_capital"] = round(float(ac["starting_capital"]) + adol_tot, 2); ac["peak_nav"] = round(float(ac["peak_nav"]) + adol_tot, 2)
    ac.setdefault("transfers", []).append(dict(ts=now.isoformat(), frm="active_equity", dollars=adol_tot, purpose="btc_accum"))
    ac["total_pnl"] = round(ac_nav1 - ac["starting_capital"], 2); ac["total_pnl_pct"] = round(ac["total_pnl"] / ac["starting_capital"] * 100, 4)
    ac["drawdown_pct"] = round((ac_nav1 / ac["peak_nav"] - 1) * 100, 4); ac["btc_last_close"] = btc; ac["last_trade_batch"] = f"btc_accum_{D}"
    json.dump(ac, open(ac_p, "w"), indent=2)
    with open("sleeves/active/crypto/state/ledger.jsonl", "a") as L:
        L.write(json.dumps(dict(ts=now.isoformat(), type="trade_batch", sleeve="active_crypto", approval="Jordan 2026-12-04 BTC accumulation decision",
            transfer=dict(frm="active_equity", dollars=adol_tot), fills=fills, price_source="yfinance 1m last close", last_trade_batch=f"btc_accum_{D}",
            cash_after=ac_cash1, nav_after=ac_nav1, starting_capital_after=ac["starting_capital"])) + "\n")
    json.dump(book, open(bp, "w"), indent=2)
    with open("sleeves/active/btc_accum/state/ledger.jsonl", "a") as L:
        for t in book["tranches"][-n_tr:]: L.write(json.dumps({**t, "type": "tranche"}) + "\n")
    json.dump(out, open(f"reports/btc_accum_{D}.json", "w"), indent=2)
    print("BOOKED")
