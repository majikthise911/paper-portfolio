#!/usr/bin/env python3
"""2026-11-30 shadow updates (weekly, Kronos resize, trend gate, eq-weight, SPY core, MR satellite readout) (never books live trades).
Run after the 11/23 live booking (MR satellite + crypto v2) so live NAVs are post-trade."""
import json, math, sys, os
from datetime import datetime
from zoneinfo import ZoneInfo
import yfinance as yf

NY = ZoneInfo("America/New_York")
now = datetime.now(NY).replace(microsecond=0)
D = "2026-11-30"
SAVE = "--save" in sys.argv

def lp(t):
    h = yf.Ticker(t).history(period="1d", interval="1m")
    if h.empty:
        h = yf.Ticker(t).history(period="5d", interval="1m")
    if h.empty:
        h = yf.Ticker(t).history(period="5d", interval="1d")
    return round(float(h["Close"].iloc[-1]), 4)

def r63(t):
    c = yf.Ticker(t).history(period="6mo", interval="1d")["Close"].dropna()
    return float(c.iloc[-1] / c.iloc[-64] - 1)

def dd(vals):
    pk, m = vals[0], 0.0
    for v in vals:
        pk = max(pk, v); m = min(m, v / pk - 1)
    return round(m * 100, 2)

out = {}
live_pf = json.load(open("state/portfolio.json"))
live_nav = live_pf["nav"]
live_c = json.load(open("sleeves/crypto/state/portfolio.json"))
lc_nav = live_c["nav"]

# 1 weekly equity shadow (same procedure as 11/16) + like-for-like Monday drawdown
s = json.load(open("state/shadow_weekly.json"))
sc = json.load(open("reports/screen_latest.json"))
rank = {r["ticker"]: r["rank"] for r in sc["rankings"]}
needed = set(s["shares"]) | {r["ticker"] for r in sc["rankings"][:10]}
px = {t: lp(t) for t in needed}
snav = s["cash"] + sum(n * px[t] for t, n in s["shares"].items())
trades = []
cash = float(s["cash"]); sh = dict(s["shares"])
sold = [t for t in list(sh) if rank.get(t, 99) > 10]
for t in sold:
    cash += sh[t] * px[t]; trades.append(["SELL", t, sh.pop(t), px[t]])
buys = [r["ticker"] for r in sc["rankings"][:8] if r["ticker"] not in sh][: len(sold)]
free = cash - 0.2 * snav
if buys and free > 0:
    per = free / len(buys)
    for t in buys:
        n = math.floor(per / px[t])
        if n > 0:
            cash -= n * px[t]; sh[t] = sh.get(t, 0) + n; trades.append(["BUY", t, n, px[t]])
snav_after = cash + sum(n * px[t] for t, n in sh.items())
live_mondays = [s["start_nav"]] + [h["live_nav"] for h in s["history"] if "live_nav" in h] + [live_nav]
shad_mondays = [h["nav"] for h in s["history"]] + [snav]
live_ret = (live_nav / s["start_nav"] - 1) * 100
shad_ret = (snav / s["start_nav"] - 1) * 100
out["weekly_shadow"] = dict(shadow_nav_pre=round(snav, 2), shadow_nav_post=round(snav_after, 2),
    shadow_ret_pct=round(shad_ret, 2), live_nav=round(live_nav, 2), live_ret_pct=round(live_ret, 2),
    gap_pts=round(live_ret - shad_ret, 2), live_monday_dd_pct=dd(live_mondays),
    shadow_monday_dd_pct=dd(shad_mondays), dd_note="Like-for-like: both from Monday marks only (fix promised 11/16).",
    trades=trades)
if SAVE:
    s["history"].append(dict(date=D, nav=round(snav, 2), nav_after=round(snav_after, 2), trades=trades,
        live_nav=round(live_nav, 2), judge_gap_pts=out["weekly_shadow"]["gap_pts"]))
    s["shares"] = sh; s["cash"] = round(cash, 2); s["as_of"] = now.isoformat()
    s["peak_nav"] = round(max(s.get("peak_nav", snav), snav_after), 2)
    json.dump(s, open("state/shadow_weekly.json", "w"), indent=2)

# 2 crypto prices (RS filter closed 11/23)
coins = ["BTC-USD", "ETH-USD", "SOL-USD", "AVAX-USD", "LINK-USD"]
cp = {c: lp(c) for c in coins}

# 3 Kronos: mark, then resize from today's regime log (manual run on Marvin 08:53 ET; cron silent since 11/09)
k = json.load(open("sleeves/crypto/state/shadow_kronos.json"))
klog = json.load(open("/tmp/kr/2026-11-30.json"))
knav = k["cash"] + sum(n * cp[c] for c, n in k["shares"].items())
prop = json.load(open(f"sleeves/crypto/reports/proposal_{D}.json"))
ktw = {"BTC-USD": prop["targets"].get("BTC-USD", 0.5)}
for c, w in prop["targets"].items():
    if c == "BTC-USD":
        continue
    g = klog["coins"].get(c, {})
    if g.get("regime") == "trending" and g.get("up"):
        ktw[c] = w
    else:
        ktw["BTC-USD"] = round(ktw["BTC-USD"] + w, 4)
ksh = {c: round(w * knav / cp[c], 6) for c, w in ktw.items()}
kcash = round(knav - sum(n * cp[c] for c, n in ksh.items()), 2)
k_series = [h["nav"] for h in k["history"]] + [knav]
kv_series = [h["live_v2_nav"] for h in k["history"]] + [lc_nav]
out["kronos"] = dict(health="manual_run_ok_cron_silent_since_1109", shadow_nav=round(knav, 2),
    ret_pct=round((knav / k["start_nav"] - 1) * 100, 2), live_v2_nav=round(lc_nav, 2),
    live_ret_pct=round((lc_nav / k["start_nav"] - 1) * 100, 2),
    gap_vs_v2_pts=round((knav - lc_nav) / k["start_nav"] * 100, 2), targets=ktw,
    regime={c: g["regime"] + (" up" if g["up"] else " down") for c, g in klog["coins"].items()},
    shadow_monday_dd_pct=dd(k_series), v2_monday_dd_pct=dd(kv_series))
if SAVE:
    k["history"].append(dict(date=D, nav=round(knav, 2), live_v2_nav=round(lc_nav, 2), targets=ktw,
        regime=out["kronos"]["regime"], note="Regime log from a manual Kronos run on Marvin; daily cron has written nothing since 11/09."))
    k["shares"] = ksh; k["cash"] = kcash; k["as_of"] = now.isoformat()
    k["regime_log"] = "/Volumes/Marvin SSD/Projects/kronos/regime_log/2026-11-30.json"; k["regime_today"] = klog["coins"]
    k["peak_nav"] = round(max(k["peak_nav"], knav), 2)
    json.dump(k, open("sleeves/crypto/state/shadow_kronos.json", "w"), indent=2)

# 4 BTC 200d trend gate: mark, re-check gate, resize to target
tg = json.load(open("sleeves/crypto/state/shadow_trend_gate.json"))
bc = yf.Ticker("BTC-USD").history(period="2y", interval="1d")["Close"].dropna()
sma = float(bc.iloc[-200:].mean())
below = cp["BTC-USD"] < sma
tnav = tg["cash"] + sum(n * cp[c] for c, n in tg["shares"].items())
if below:
    tw = {"BTC-USD": 0.4}
else:
    prop = json.load(open(f"sleeves/crypto/reports/proposal_{D}.json"))
    tw = dict(prop["targets"])
tsh = {c: round(w * tnav / cp[c], 6) for c, w in tw.items()}
tcash = round(tnav - sum(n * cp[c] for c, n in tsh.items()), 2)
t_series = [h["nav"] for h in tg["history"]] + [tnav]
tv_series = [h["live_v2_nav"] for h in tg["history"]] + [lc_nav]
out["trend_gate"] = dict(nav=round(tnav, 2), ret_pct=round((tnav / tg["start_nav"] - 1) * 100, 2),
    live_v2_nav=round(lc_nav, 2), live_ret_pct=round((lc_nav / tg["start_nav"] - 1) * 100, 2),
    gap_vs_v2_pts=round((tnav - lc_nav) / tg["start_nav"] * 100, 2), btc=cp["BTC-USD"], sma200=round(sma, 2),
    btc_vs_sma200_pct=round((cp["BTC-USD"] / sma - 1) * 100, 2), targets=tw,
    shadow_monday_dd_pct=dd(t_series), v2_monday_dd_pct=dd(tv_series))
if SAVE:
    tg["history"].append(dict(date=D, nav=round(tnav, 2), live_v2_nav=round(lc_nav, 2), targets=tw))
    tg["shares"] = tsh; tg["cash"] = tcash; tg["as_of"] = now.isoformat()
    tg["gate_state"] = dict(btc_below_sma200=bool(below), btc_vs_sma200_pct=out["trend_gate"]["btc_vs_sma200_pct"])
    tg["peak_nav"] = round(max(tg["peak_nav"], tnav), 2)
    json.dump(tg, open("sleeves/crypto/state/shadow_trend_gate.json", "w"), indent=2)

# 5 equal-weight 80% shadow: mark
ep = "state/shadow_eq_weight_80.json"
est = json.load(open(ep))
for t in est["shares"]:
    if t not in px:
        px[t] = lp(t)
enav = est["cash"] + sum(n * px[t] for t, n in est["shares"].items())
out["eq_weight_80"] = dict(nav=round(enav, 2), ret_pct=round((enav / est["start_nav"] - 1) * 100, 2),
    live_nav=round(live_nav, 2), live_ret_pct=round((live_nav / est["start_nav"] - 1) * 100, 2),
    gap_pts=round((enav - live_nav) / est["start_nav"] * 100, 2))
if SAVE:
    est["history"].append(dict(date=D, nav=round(enav, 2), live_nav=round(live_nav, 2)))
    est["peak_nav"] = round(max(est["peak_nav"], enav), 2); est["as_of"] = now.isoformat()
    json.dump(est, open(ep, "w"), indent=2)

# 6 SPY core shadow: mark (checkpoint 12/07, judge 01/04)
sp = "state/shadow_spy_core.json"
sst = json.load(open(sp))
for t in sst["shares"]:
    if t not in px:
        px[t] = lp(t)
snv = sst["cash"] + sum(n * px[t] for t, n in sst["shares"].items())
out["spy_core"] = dict(nav=round(snv, 2), ret_pct=round((snv / sst["start_nav"] - 1) * 100, 2),
    live_nav=round(live_nav, 2), live_ret_pct=round((live_nav / sst["start_nav"] - 1) * 100, 2),
    gap_pts=round((snv - live_nav) / sst["start_nav"] * 100, 2))
if SAVE:
    sst["history"].append(dict(date=D, nav=round(snv, 2), live_nav=round(live_nav, 2)))
    sst["peak_nav"] = round(max(sst["peak_nav"], snv), 2); sst["as_of"] = now.isoformat()
    json.dump(sst, open(sp, "w"), indent=2)

# 7 MR satellite readout vs momentum book (since 11/02): realized + unrealized over cost
led = [json.loads(l) for l in open("state/ledger.jsonl")]
sat_real = sum(f.get("realized_pnl", 0) for e in led if e.get("type") == "trade_batch" and e.get("ts", "") >= "2026-11-02"
               for f in e.get("fills", []) if f.get("book") == "mr_satellite")
pos = live_pf["positions"]
sat = {t: p for t, p in pos.items() if p.get("book") == "mr_satellite"}
mom = {t: p for t, p in pos.items() if p.get("book", "momentum") == "momentum"}
for t in list(sat) + list(mom):
    if t not in px:
        px[t] = lp(t)
sat_unrl = sum((px[t] - p["avg_cost"]) * p["shares"] for t, p in sat.items())
sat_cost = sum(p["cost_basis"] for p in sat.values())
mom_val = sum(px[t] * p["shares"] for t, p in mom.items())
out["mr_satellite"] = dict(holdings=sorted(sat), cost=round(sat_cost, 2), unrealized=round(sat_unrl, 2),
    realized_since_1102=round(sat_real, 2), pnl_pct_of_cost=round((sat_unrl + sat_real) / sat_cost * 100, 2) if sat_cost else None,
    momentum_book_value=round(mom_val, 2))

print(json.dumps(out, indent=1))
if SAVE:
    json.dump(out, open(f"reports/shadows_result_{D}.json", "w"), indent=2)
    print("SAVED")
