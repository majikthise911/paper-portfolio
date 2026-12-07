#!/usr/bin/env python3
"""2026-12-07 weekly pass, crypto bookings (paper only, never real trades).
1) Momentum crypto v2 weekly rebalance from sleeves/crypto/reports/proposal_2026-12-07.json at live prices.
2) BTC accumulation satellite (Active, decided 12/04): target 10% of Active household NAV measured today,
   4 equal weekly tranches (12/07, 12/14, 12/21, 12/28) + one extra after the first daily BTC close < $40k.
   Funded from Active equity idle cash: cash transfer Active equity -> Active crypto, then BUY BTC-USD tagged
   book btc_accum (tracked as a lot inside the Active crypto BTC-USD position and in
   sleeves/active/btc_accum/state/book.json). starting_capital moves with the transfer so sleeve P&L stays honest;
   Active household totals are unchanged by the transfer.
   Floor choice: Active equity min_cash_pct is lowered by the transferred dollars (same dollar floor minus
   satellite); the satellite is exempt from the Active crypto 20% floor.
"""
import json, sys
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
import yfinance as yf

BOOK = "--book" in sys.argv
NY = ZoneInfo("America/New_York")
now = datetime.now(NY).replace(microsecond=0)
D = now.date().isoformat()
TR = "tranche_1"

def live(tks):
    out = {}
    for t in tks:
        h = yf.Ticker(t).history(period="1d", interval="1m")
        if h.empty:
            h = yf.Ticker(t).history(period="5d", interval="1m")
        if h.empty:
            h = yf.Ticker(t).history(period="5d", interval="1d")
        out[t] = (round(float(h["Close"].iloc[-1]), 4), h.index[-1].tz_convert(NY).isoformat())
    return out

cpf_p = Path("sleeves/crypto/state/portfolio.json"); cpf = json.load(open(cpf_p))
ae_p = Path("sleeves/active/equity/state/portfolio.json"); ae = json.load(open(ae_p))
ac_p = Path("sleeves/active/crypto/state/portfolio.json"); ac = json.load(open(ac_p))
ae_rules_p = Path("sleeves/active/equity/config/rules.json"); ae_rules = json.load(open(ae_rules_p))
book_p = Path("sleeves/active/btc_accum/state/book.json")
prop = json.load(open(f"sleeves/crypto/reports/proposal_{D}.json"))

tks = sorted(set(cpf["positions"]) | set(prop["targets"]) | set(ae["positions"]) | set(ac["positions"]) | {"BTC-USD"})
px = live(tks)
btc, btc_bar = px["BTC-USD"]

# ---- 1) Momentum crypto v2
cpos = json.loads(json.dumps(cpf["positions"])); ccash = float(cpf["cash"])
cnav0 = ccash + sum(p["shares"] * px[t][0] for t, p in cpos.items())
cfills = []
for tr in [x for x in prop["trades"] if x["side"] == "SELL"]:
    t = tr["ticker"]; sh = min(tr["shares"], cpos[t]["shares"]); p, bar = px[t]; d = round(sh * p, 2)
    cfills.append(dict(ticker=t, side="SELL", shares=sh, price=p, dollars=d, bar=bar, realized_pnl=round((p - cpos[t]["avg_cost"]) * sh, 2)))
    ccash = round(ccash + d, 2); cpos[t]["shares"] = round(cpos[t]["shares"] - sh, 6)
    if cpos[t]["shares"] <= 1e-9: del cpos[t]
    else: cpos[t]["cost_basis"] = round(cpos[t]["avg_cost"] * cpos[t]["shares"], 2)
cmid = ccash + sum(p["shares"] * px[t][0] for t, p in cpos.items())
for tr in [x for x in prop["trades"] if x["side"] == "BUY"]:
    t = tr["ticker"]; p, bar = px[t]
    want = prop["targets"][t] * cmid - cpos.get(t, {}).get("shares", 0) * p
    d0 = min(want, max(0.0, ccash - 0.20 * cmid))
    if d0 <= 0: continue
    sh = round(d0 / p, 6); d = round(sh * p, 2)
    cfills.append(dict(ticker=t, side="BUY", shares=sh, price=p, dollars=d, bar=bar))
    ccash = round(ccash - d, 2)
    if t in cpos:
        q = cpos[t]; q["cost_basis"] = round(q["cost_basis"] + d, 2); q["shares"] = round(q["shares"] + sh, 6); q["avg_cost"] = round(q["cost_basis"] / q["shares"], 4)
    else:
        cpos[t] = dict(shares=sh, avg_cost=p, cost_basis=d, sector="oracle" if t == "LINK-USD" else "layer1", opened_at=now.isoformat())
for t, q in cpos.items():
    q["last_price"] = px[t][0]; q["market_value"] = round(q["shares"] * px[t][0], 2)
cnav1 = round(ccash + sum(q["market_value"] for q in cpos.values()), 2)
ccash_pct = round(ccash / cnav1 * 100, 2)
assert ccash_pct >= 19.5, ccash_pct

# ---- 2) BTC accumulation tranche 1
ae_nav = round(float(ae["cash"]) + sum(p["shares"] * px[t][0] for t, p in ae["positions"].items()), 2)
ac_nav = round(float(ac["cash"]) + sum(p["shares"] * px[t][0] for t, p in ac["positions"].items()), 2)
hh = round(ae_nav + ac_nav, 2)
target = round(0.10 * hh, 2)
tranche = round(target / 4, 2)
assert float(ae["cash"]) >= tranche, (ae["cash"], tranche)
ash = round(tranche / btc, 6); adol = round(ash * btc, 2)
old_floor = float(ae_rules["position_caps"]["min_cash_pct"])
ae_nav_after = round(ae_nav - adol, 2)
new_floor = round(max(0.0, (old_floor * ae_nav - adol) / ae_nav_after), 4)

ae_cash1 = round(float(ae["cash"]) - adol, 2)
apos = json.loads(json.dumps(ac["positions"]))
b = apos["BTC-USD"]
if "lots" not in b:
    b["lots"] = {"core": dict(shares=b["shares"], cost_basis=round(b.get("cost_basis") or b["shares"] * b["avg_cost"], 2), avg_cost=b["avg_cost"])}
lot = b["lots"].get("btc_accum", dict(shares=0.0, cost_basis=0.0))
lot["shares"] = round(lot["shares"] + ash, 6); lot["cost_basis"] = round(lot["cost_basis"] + adol, 2); lot["avg_cost"] = round(lot["cost_basis"] / lot["shares"], 4)
b["lots"]["btc_accum"] = lot
b["shares"] = round(sum(l["shares"] for l in b["lots"].values()), 6)
b["cost_basis"] = round(sum(l["cost_basis"] for l in b["lots"].values()), 2)
b["avg_cost"] = round(b["cost_basis"] / b["shares"], 4)
for t, q in apos.items():
    q["last_price"] = px[t][0]; q["market_value"] = round(q["shares"] * px[t][0], 2)
ac_cash1 = round(float(ac["cash"]), 2)  # transfer in == buy
ac_nav1 = round(ac_cash1 + sum(q["market_value"] for q in apos.values()), 2)
afill = dict(ticker="BTC-USD", side="BUY", shares=ash, price=btc, dollars=adol, bar=btc_bar, book="btc_accum", tranche=TR)

book = json.load(open(book_p)) if book_p.exists() else dict(
    id="btc_accum", sleeve="Active", decided="2026-12-04", started=D, judge="2027-03-01",
    measured_on=D, active_household_nav_at_measure=hh, target_usd=target, tranche_usd=tranche,
    schedule=["2026-12-07", "2026-12-14", "2026-12-21", "2026-12-28"],
    extra_tranche=dict(trigger="first Monday after any daily BTC-USD close below $40,000", used=False, max=1),
    stop=None, funding="Active equity idle cash, transferred to Active crypto",
    holding="lot 'btc_accum' inside sleeves/active/crypto/state/portfolio.json positions['BTC-USD']",
    floor_choice="Active equity min_cash_pct lowered by the transferred dollars each tranche; satellite exempt from the Active crypto 20% floor",
    control="hold the same cash (0% return)", tranches=[])
book["tranches"].append(dict(id=TR, date=D, ts=now.isoformat(), shares=ash, price=btc, dollars=adol, bar=btc_bar,
    active_equity_min_cash_pct_before=old_floor, active_equity_min_cash_pct_after=new_floor))
book["shares"] = lot["shares"]; book["cost_basis"] = lot["cost_basis"]; book["avg_cost"] = lot["avg_cost"]
book["market_value"] = round(lot["shares"] * btc, 2); book["pnl_vs_cash"] = round(book["market_value"] - book["cost_basis"], 2)
book["as_of"] = now.isoformat()

out = dict(ts=now.isoformat(), crypto_v2=dict(fills=cfills, nav_before=round(cnav0, 2), nav_after=cnav1, cash_after=ccash, cash_pct=ccash_pct),
    btc_accum=dict(active_equity_nav=ae_nav, active_crypto_nav=ac_nav, active_household=hh, target=target, tranche=tranche,
    fill=afill, ae_cash_after=ae_cash1, ae_nav_after=ae_nav_after, ac_nav_after=ac_nav1, floor_before=old_floor, floor_after=new_floor))
print(json.dumps(out, indent=1))

if BOOK:
    Path("sleeves/active/btc_accum/state").mkdir(parents=True, exist_ok=True)
    json.dump(out, open(f"reports/rebalance_{D}_crypto.json", "w"), indent=2)
    # momentum crypto
    cpf.update(positions=cpos, cash=ccash, nav=cnav1, as_of=now.isoformat(), last_trade_batch=f"crypto_v2_{D}",
        notes=f"Rule v2 weekly rebalance {D}: BTC core topped up toward 50%; LINK held in band; ETH, SOL, AVAX fail the 252d filter so the second alt slot sits in cash.")
    cpf["total_pnl"] = round(cnav1 - cpf["starting_capital"], 2); cpf["total_pnl_pct"] = round(cpf["total_pnl"] / cpf["starting_capital"] * 100, 3)
    cpf["peak_nav"] = max(float(cpf.get("peak_nav") or cnav1), cnav1); cpf["drawdown_pct"] = round((cnav1 / cpf["peak_nav"] - 1) * 100, 2)
    cpf["btc_last_close"] = btc
    json.dump(cpf, open(cpf_p, "w"), indent=2)
    with open("sleeves/crypto/state/ledger.jsonl", "a") as L:
        L.write(json.dumps(dict(ts=now.isoformat(), type="trade_batch", sleeve="crypto", approval="Jordan standing order 2026-10-05",
            source=f"reports/rebalance_{D}_crypto.json#crypto_v2", price_source="yfinance 1m last close", last_trade_batch=f"crypto_v2_{D}",
            fills=cfills, cash_before=float(json.load(open("sleeves/crypto/reports/proposal_" + D + ".json")).get("cash_before", 0) or 0), cash_after=ccash, nav_after=cnav1)) + "\n")
    # active equity: transfer out
    ae["cash"] = ae_cash1; ae["nav"] = ae_nav_after; ae["as_of"] = now.isoformat()
    ae["starting_capital"] = round(float(ae["starting_capital"]) - adol, 2)
    ae.setdefault("transfers", []).append(dict(ts=now.isoformat(), to="active_crypto", dollars=adol, purpose=f"btc_accum {TR}"))
    ae["peak_nav"] = round(float(ae["peak_nav"]) - adol, 2)
    ae["total_pnl"] = round(ae_nav_after - ae["starting_capital"], 2); ae["total_pnl_pct"] = round(ae["total_pnl"] / ae["starting_capital"] * 100, 4)
    ae["drawdown_pct"] = round((ae_nav_after / ae["peak_nav"] - 1) * 100, 4)
    json.dump(ae, open(ae_p, "w"), indent=2)
    with open("sleeves/active/equity/state/ledger.jsonl", "a") as L:
        L.write(json.dumps(dict(ts=now.isoformat(), type="trade_batch", sleeve="active_equity", fills=[], transfer=dict(to="active_crypto", dollars=adol, purpose=f"btc_accum {TR}"),
            approval="Jordan 2026-12-04 BTC accumulation decision", cash_after=ae_cash1, nav_after=ae_nav_after, starting_capital_after=ae["starting_capital"])) + "\n")
    ae_rules["position_caps"]["min_cash_pct"] = new_floor
    ae_rules["position_caps"]["min_cash_note"] = f"{D}: lowered from {old_floor} by the btc_accum transfer (same dollar floor minus satellite cash). Recomputed each tranche. See sleeves/active/btc_accum/state/book.json."
    json.dump(ae_rules, open(ae_rules_p, "w"), indent=2)
    # active crypto: transfer in + buy
    ac["positions"] = apos; ac["cash"] = ac_cash1; ac["nav"] = ac_nav1; ac["as_of"] = now.isoformat()
    ac["starting_capital"] = round(float(ac["starting_capital"]) + adol, 2)
    ac["peak_nav"] = round(float(ac["peak_nav"]) + adol, 2)
    ac.setdefault("transfers", []).append(dict(ts=now.isoformat(), frm="active_equity", dollars=adol, purpose=f"btc_accum {TR}"))
    ac["total_pnl"] = round(ac_nav1 - ac["starting_capital"], 2); ac["total_pnl_pct"] = round(ac["total_pnl"] / ac["starting_capital"] * 100, 4)
    ac["drawdown_pct"] = round((ac_nav1 / ac["peak_nav"] - 1) * 100, 4); ac["btc_last_close"] = btc
    ac["last_trade_batch"] = f"btc_accum_{D}_{TR}"
    ac["btc_accum_note"] = "BTC accumulation satellite lot lives in positions['BTC-USD'].lots.btc_accum. Exempt from the 20% cash floor; floor math uses NAV excluding this lot."
    json.dump(ac, open(ac_p, "w"), indent=2)
    with open("sleeves/active/crypto/state/ledger.jsonl", "a") as L:
        L.write(json.dumps(dict(ts=now.isoformat(), type="trade_batch", sleeve="active_crypto", approval="Jordan 2026-12-04 BTC accumulation decision",
            transfer=dict(frm="active_equity", dollars=adol), fills=[afill], price_source="yfinance 1m last close",
            last_trade_batch=f"btc_accum_{D}_{TR}", cash_after=ac_cash1, nav_after=ac_nav1, starting_capital_after=ac["starting_capital"])) + "\n")
    json.dump(book, open(book_p, "w"), indent=2)
    with open("sleeves/active/btc_accum/state/ledger.jsonl", "a") as L:
        L.write(json.dumps({**book["tranches"][-1], "type": "tranche"}) + "\n")
    print("BOOKED")
