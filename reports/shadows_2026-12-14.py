#!/usr/bin/env python3
"""2026-12-14 shadow updates (never books live trades). Not a first Monday, so live equity is mark only.
Weekly shadow (weekly trade), BTC trend gate (JUDGE), SPY core (mark, no resize), VQ satellite checkpoint vs momentum core."""
import json, math, sys
from datetime import datetime
from zoneinfo import ZoneInfo
import yfinance as yf
NY = ZoneInfo("America/New_York"); now = datetime.now(NY).replace(microsecond=0); D = now.date().isoformat()
SAVE = "--save" in sys.argv
_c = {}
def lp(t):
    if t in _c: return _c[t]
    for per, iv in (("1d", "1m"), ("5d", "1m"), ("5d", "1d")):
        h = yf.Ticker(t).history(period=per, interval=iv)
        if not h.empty: _c[t] = round(float(h["Close"].iloc[-1]), 4); return _c[t]
def dd(vals):
    pk, m = vals[0], 0.0
    for v in vals: pk = max(pk, v); m = min(m, v / pk - 1)
    return round(m * 100, 2)
out = {}
live_pf = json.load(open("state/portfolio.json"))
live_nav = live_pf["cash"] + sum(p["shares"] * lp(t) for t, p in live_pf["positions"].items())
live_c = json.load(open("sleeves/crypto/state/portfolio.json"))
lc_nav = live_c["cash"] + sum(p["shares"] * lp(t) for t, p in live_c["positions"].items())
sc = json.load(open("reports/screen_latest.json")); rank = {r["ticker"]: r["rank"] for r in sc["rankings"]}
out["live"] = dict(equity_nav=round(live_nav, 2), crypto_nav=round(lc_nav, 2))
# weekly shadow
s = json.load(open("state/shadow_weekly.json"))
snav = s["cash"] + sum(n * lp(t) for t, n in s["shares"].items())
cash = float(s["cash"]); sh = dict(s["shares"]); trades = []
for t in [t for t in list(sh) if rank.get(t, 99) > 10]:
    cash += sh[t] * lp(t); trades.append(["SELL", t, sh.pop(t), lp(t)])
nsold = len(trades)
buys = [r["ticker"] for r in sc["rankings"][:8] if r["ticker"] not in sh][:nsold]
free = cash - 0.2 * snav
if buys and free > 0:
    per = free / len(buys)
    for t in buys:
        n = math.floor(per / lp(t))
        if n > 0: cash -= n * lp(t); sh[t] = sh.get(t, 0) + n; trades.append(["BUY", t, n, lp(t)])
snav_after = cash + sum(n * lp(t) for t, n in sh.items())
live_m = [s["start_nav"]] + [h["live_nav"] for h in s["history"] if "live_nav" in h] + [live_nav]
shad_m = [h["nav"] for h in s["history"]] + [snav]
lr = (live_nav / s["start_nav"] - 1) * 100; sr = (snav / s["start_nav"] - 1) * 100
out["weekly_shadow"] = dict(shadow_nav=round(snav, 2), shadow_ret_pct=round(sr, 2), live_ret_pct=round(lr, 2), gap_pts=round(lr - sr, 2),
    live_monday_dd_pct=dd(live_m), shadow_monday_dd_pct=dd(shad_m), trades=trades)
if SAVE:
    s["history"].append(dict(date=D, nav=round(snav, 2), nav_after=round(snav_after, 2), trades=trades, live_nav=round(live_nav, 2), gap_pts=out["weekly_shadow"]["gap_pts"]))
    s["shares"] = sh; s["cash"] = round(cash, 2); s["as_of"] = now.isoformat(); s["peak_nav"] = round(max(s.get("peak_nav", snav), snav_after), 2)
    json.dump(s, open("state/shadow_weekly.json", "w"), indent=2)
# trend gate judge
prop = json.load(open(f"sleeves/crypto/reports/proposal_{D}.json"))
bc = yf.Ticker("BTC-USD").history(period="2y", interval="1d")["Close"].dropna(); sma = float(bc.iloc[-200:].mean()); btc = lp("BTC-USD"); below = btc < sma
tg = json.load(open("sleeves/crypto/state/shadow_trend_gate.json"))
tnav = tg["cash"] + sum(n * lp(c) for c, n in tg["shares"].items())
tw = {"BTC-USD": 0.4} if below else dict(prop["targets"])
tsh = {c: round(wt * tnav / lp(c), 6) for c, wt in tw.items()}; tcash = round(tnav - sum(n * lp(c) for c, n in tsh.items()), 2)
out["trend_gate"] = dict(nav=round(tnav, 2), ret_pct=round((tnav / tg["start_nav"] - 1) * 100, 2), live_v2_ret_pct=round((lc_nav / tg["start_nav"] - 1) * 100, 2),
    gap_vs_v2_pts=round((tnav - lc_nav) / tg["start_nav"] * 100, 2), btc=btc, sma200=round(sma, 2), btc_vs_sma200_pct=round((btc / sma - 1) * 100, 2), targets=tw,
    shadow_monday_dd_pct=dd([h["nav"] for h in tg["history"]] + [tnav]), v2_monday_dd_pct=dd([h["live_v2_nav"] for h in tg["history"]] + [lc_nav]))
if SAVE:
    tg["history"].append(dict(date=D, nav=round(tnav, 2), live_v2_nav=round(lc_nav, 2), targets=tw))
    tg["shares"] = tsh; tg["cash"] = tcash; tg["as_of"] = now.isoformat(); tg["peak_nav"] = round(max(tg["peak_nav"], tnav), 2)
    tg["gate_state"] = dict(btc_below_sma200=bool(below), btc_vs_sma200_pct=out["trend_gate"]["btc_vs_sma200_pct"])
    json.dump(tg, open("sleeves/crypto/state/shadow_trend_gate.json", "w"), indent=2)
# SPY core mark
sst = json.load(open("state/shadow_spy_core.json"))
snv = sst["cash"] + sum(n * lp(t) for t, n in sst["shares"].items())
s_l = [sst["start_nav"]] + [h["live_nav"] for h in sst["history"]] + [live_nav]; s_s = [sst["start_nav"]] + [h["nav"] for h in sst["history"]] + [snv]
out["spy_core"] = dict(nav=round(snv, 2), ret_pct=round((snv / sst["start_nav"] - 1) * 100, 2), live_ret_pct=round((live_nav / sst["start_nav"] - 1) * 100, 2),
    gap_pts=round((snv - live_nav) / sst["start_nav"] * 100, 2), shadow_monday_dd_pct=dd(s_s), live_monday_dd_pct=dd(s_l))
if SAVE:
    sst["history"].append(dict(date=D, nav=round(snv, 2), live_nav=round(live_nav, 2), targets=sst["targets"])); sst["as_of"] = now.isoformat(); sst["peak_nav"] = round(max(sst["peak_nav"], snv), 2)
    json.dump(sst, open("state/shadow_spy_core.json", "w"), indent=2)
# VQ satellite checkpoint: core return chained 11/30 close -> 12/07 pre-rebalance (-2.03%, from shadows_result_2026-12-07) -> 12/07 daily close basket of current core -> now
sat = {t: p for t, p in live_pf["positions"].items() if p.get("book") == "vq_satellite"}
sat_val = sum(p["shares"] * lp(t) for t, p in sat.items()); sat_cost = sum(p["cost_basis"] for p in sat.values())
core = {t: p["shares"] for t, p in live_pf["positions"].items() if p.get("book") != "vq_satellite"}
base = {t: float(yf.Ticker(t).history(start="2026-12-07", end="2026-12-08", interval="1d")["Close"].iloc[-1]) for t in core}
leg2 = sum(n * lp(t) for t, n in core.items()) / sum(n * base[t] for t, n in core.items()) - 1
prev = json.load(open("reports/shadows_result_2026-12-07.json"))["vq_satellite"]["momentum_core_ret_since_1130_close_pct"] / 100
core_ret = ((1 + prev) * (1 + leg2) - 1) * 100; sat_ret = (sat_val / sat_cost - 1) * 100
out["vq_satellite"] = dict(value=round(sat_val, 2), cost=round(sat_cost, 2), ret_on_cost_pct=round(sat_ret, 2), momentum_core_ret_since_1130_pct=round(core_ret, 2),
    core_since_1207_close_pct=round(leg2 * 100, 2), gap_pts=round(sat_ret - core_ret, 2), core_names=sorted(core))
vqs = json.load(open("state/shadow_value_quality.json"))
out["vq_shadow_keys"] = list(vqs.keys())[:20]
print(json.dumps(out, indent=1))
if SAVE:
    json.dump(out, open(f"reports/shadows_result_{D}.json", "w"), indent=2); print("SAVED")
