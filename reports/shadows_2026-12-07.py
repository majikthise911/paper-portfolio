#!/usr/bin/env python3
"""2026-12-07 shadow updates and judges (never books live trades). Run after the live equity and crypto bookings.
Weekly shadow (judge), Kronos (judge), trend gate, gate+Kronos, equal-weight 80% (judge), SPY core (checkpoint + monthly
resize), VQ satellite readout vs momentum core."""
import json, math, sys
from datetime import datetime
from zoneinfo import ZoneInfo
import yfinance as yf
NY = ZoneInfo("America/New_York"); now = datetime.now(NY).replace(microsecond=0); D = now.date().isoformat()
SAVE = "--save" in sys.argv
KLOG = "/Volumes/Marvin SSD/Projects/kronos/regime_log/2026-12-07.json"
_c = {}
def lp(t):
    if t in _c: return _c[t]
    h = yf.Ticker(t).history(period="1d", interval="1m")
    if h.empty: h = yf.Ticker(t).history(period="5d", interval="1m")
    if h.empty: h = yf.Ticker(t).history(period="5d", interval="1d")
    _c[t] = round(float(h["Close"].iloc[-1]), 4); return _c[t]
def dd(vals):
    pk, m = vals[0], 0.0
    for v in vals: pk = max(pk, v); m = min(m, v / pk - 1)
    return round(m * 100, 2)
out = {}
live_pf = json.load(open("state/portfolio.json")); live_nav = live_pf["nav"]
pre = json.load(open(f"reports/rebalance_{D}.json")); live_nav_pre = pre["nav_before"]
live_c = json.load(open("sleeves/crypto/state/portfolio.json")); lc_nav = live_c["nav"]
sc = json.load(open("reports/screen_latest.json")); rank = {r["ticker"]: r["rank"] for r in sc["rankings"]}

# 1 weekly shadow + judge (live measured pre-rebalance at the same Monday prices)
s = json.load(open("state/shadow_weekly.json"))
snav = s["cash"] + sum(n * lp(t) for t, n in s["shares"].items())
cash = float(s["cash"]); sh = dict(s["shares"]); trades = []
for t in [t for t in list(sh) if rank.get(t, 99) > 10]:
    cash += sh[t] * lp(t); trades.append(["SELL", t, sh.pop(t), lp(t)])
nsold = sum(1 for x in trades if x[0] == "SELL")
buys = [r["ticker"] for r in sc["rankings"][:8] if r["ticker"] not in sh][:nsold]
free = cash - 0.2 * snav
if buys and free > 0:
    per = free / len(buys)
    for t in buys:
        n = math.floor(per / lp(t))
        if n > 0: cash -= n * lp(t); sh[t] = sh.get(t, 0) + n; trades.append(["BUY", t, n, lp(t)])
snav_after = cash + sum(n * lp(t) for t, n in sh.items())
live_m = [s["start_nav"]] + [h["live_nav"] for h in s["history"] if "live_nav" in h] + [live_nav_pre]
shad_m = [h["nav"] for h in s["history"]] + [snav]
lr = (live_nav_pre / s["start_nav"] - 1) * 100; sr = (snav / s["start_nav"] - 1) * 100
out["weekly_shadow"] = dict(shadow_nav=round(snav, 2), shadow_ret_pct=round(sr, 2), live_nav_pre=round(live_nav_pre, 2), live_ret_pct=round(lr, 2),
    gap_pts=round(lr - sr, 2), live_monday_dd_pct=dd(live_m), shadow_monday_dd_pct=dd(shad_m), trades=trades)
if SAVE:
    s["history"].append(dict(date=D, nav=round(snav, 2), nav_after=round(snav_after, 2), trades=trades, live_nav=round(live_nav_pre, 2), judge_gap_pts=out["weekly_shadow"]["gap_pts"]))
    s["shares"] = sh; s["cash"] = round(cash, 2); s["as_of"] = now.isoformat(); s["peak_nav"] = round(max(s.get("peak_nav", snav), snav_after), 2)
    json.dump(s, open("state/shadow_weekly.json", "w"), indent=2)

coins = ["BTC-USD", "ETH-USD", "SOL-USD", "AVAX-USD", "LINK-USD"]; cp = {c: lp(c) for c in coins}
klog = json.load(open(KLOG)); prop = json.load(open(f"sleeves/crypto/reports/proposal_{D}.json"))
bc = yf.Ticker("BTC-USD").history(period="2y", interval="1d")["Close"].dropna(); sma = float(bc.iloc[-200:].mean()); below = cp["BTC-USD"] < sma
low40 = bc[bc.index >= "2026-12-04"]
out["btc_daily_closes_since_1204"] = {str(i.date()): round(float(v), 2) for i, v in low40.items()}

# 3 Kronos: mark + judge, resize
k = json.load(open("sleeves/crypto/state/shadow_kronos.json"))
knav = k["cash"] + sum(n * cp[c] for c, n in k["shares"].items())
ktw = {"BTC-USD": prop["targets"].get("BTC-USD", 0.5)}
for c, wt in prop["targets"].items():
    if c == "BTC-USD": continue
    g = klog["coins"].get(c, {})
    if g.get("regime") == "trending" and g.get("up"): ktw[c] = wt
    else: ktw["BTC-USD"] = round(ktw["BTC-USD"] + wt, 4)
out["kronos"] = dict(shadow_nav=round(knav, 2), ret_pct=round((knav / k["start_nav"] - 1) * 100, 2), live_v2_nav=round(lc_nav, 2),
    live_ret_pct=round((lc_nav / k["start_nav"] - 1) * 100, 2), gap_vs_v2_pts=round((knav - lc_nav) / k["start_nav"] * 100, 2), targets_next=ktw,
    regime={c: g["regime"] + (" up" if g["up"] else " down") for c, g in klog["coins"].items()},
    shadow_monday_dd_pct=dd([h["nav"] for h in k["history"]] + [knav]), v2_monday_dd_pct=dd([h["live_v2_nav"] for h in k["history"]] + [lc_nav]))
if SAVE:
    k["history"].append(dict(date=D, nav=round(knav, 2), live_v2_nav=round(lc_nav, 2), regime=out["kronos"]["regime"], note="Judge day mark. Regime log from a manual Kronos run on Marvin 08:54 ET (cron silent)."))
    k["as_of"] = now.isoformat(); k["regime_log"] = KLOG; k["regime_today"] = klog["coins"]; k["peak_nav"] = round(max(k["peak_nav"], knav), 2)
    k["final"] = True
    json.dump(k, open("sleeves/crypto/state/shadow_kronos.json", "w"), indent=2)

# 4 trend gate
tg = json.load(open("sleeves/crypto/state/shadow_trend_gate.json"))
tnav = tg["cash"] + sum(n * cp[c] for c, n in tg["shares"].items())
tw = {"BTC-USD": 0.4} if below else dict(prop["targets"])
tsh = {c: round(wt * tnav / cp[c], 6) for c, wt in tw.items()}; tcash = round(tnav - sum(n * cp[c] for c, n in tsh.items()), 2)
out["trend_gate"] = dict(nav=round(tnav, 2), ret_pct=round((tnav / tg["start_nav"] - 1) * 100, 2), live_v2_nav=round(lc_nav, 2),
    live_ret_pct=round((lc_nav / tg["start_nav"] - 1) * 100, 2), gap_vs_v2_pts=round((tnav - lc_nav) / tg["start_nav"] * 100, 2), btc=cp["BTC-USD"],
    sma200=round(sma, 2), btc_vs_sma200_pct=round((cp["BTC-USD"] / sma - 1) * 100, 2), targets=tw,
    shadow_monday_dd_pct=dd([h["nav"] for h in tg["history"]] + [tnav]), v2_monday_dd_pct=dd([h["live_v2_nav"] for h in tg["history"]] + [lc_nav]))
if SAVE:
    tg["history"].append(dict(date=D, nav=round(tnav, 2), live_v2_nav=round(lc_nav, 2), targets=tw))
    tg["shares"] = tsh; tg["cash"] = tcash; tg["as_of"] = now.isoformat()
    tg["gate_state"] = dict(btc_below_sma200=bool(below), btc_vs_sma200_pct=out["trend_gate"]["btc_vs_sma200_pct"]); tg["peak_nav"] = round(max(tg["peak_nav"], tnav), 2)
    json.dump(tg, open("sleeves/crypto/state/shadow_trend_gate.json", "w"), indent=2)

# 5 gate + Kronos override
gk = json.load(open("sleeves/crypto/state/shadow_gate_kronos.json"))
gnav = gk["cash"] + sum(n * cp[c] for c, n in gk["shares"].items())
kb = klog["coins"]["BTC-USD"]; tight_up = kb["regime"] == "trending" and kb["up"]
gw = ({"BTC-USD": 0.5 if tight_up else 0.4}) if below else dict(prop["targets"])
gsh = {c: round(wt * gnav / cp[c], 6) for c, wt in gw.items()}; gcash = round(gnav - sum(n * cp[c] for c, n in gsh.items()), 2)
out["gate_kronos"] = dict(nav=round(gnav, 2), ret_pct=round((gnav / gk["start_nav"] - 1) * 100, 2), trend_gate_ret_since_1130_pct=None,
    live_v2_ret_pct=round((lc_nav / gk["start_nav"] - 1) * 100, 2), targets=gw, kronos_btc=f"{kb['regime']} {'up' if kb['up'] else 'down'} (agree {kb['agree']:.2f}, snr {kb['snr']}, median {kb['median_ret']*100:+.1f}% over 10d)",
    shadow_monday_dd_pct=dd([h["nav"] for h in gk["history"]] + [gnav]))
tg_1130 = [h for h in tg["history"] if h["date"] == "2026-11-30"]
if tg_1130:
    base = tg_1130[0]["nav"]; out["gate_kronos"]["trend_gate_ret_since_1130_pct"] = round((tnav / base - 1) * 100, 2)
    out["gate_kronos"]["gap_vs_plain_gate_pts"] = round(out["gate_kronos"]["ret_pct"] - out["gate_kronos"]["trend_gate_ret_since_1130_pct"], 2)
if SAVE:
    gk["history"].append(dict(date=D, nav=round(gnav, 2), live_v2_nav=round(lc_nav, 2), trend_gate_nav=round(tnav, 2), targets=gw))
    gk["shares"] = gsh; gk["cash"] = gcash; gk["targets"] = gw; gk["as_of"] = now.isoformat(); gk["peak_nav"] = round(max(gk["peak_nav"], gnav), 2)
    gk["gate_state"] = dict(btc_below_sma200=bool(below), btc_vs_sma200_pct=out["trend_gate"]["btc_vs_sma200_pct"], kronos_btc=out["gate_kronos"]["kronos_btc"])
    json.dump(gk, open("sleeves/crypto/state/shadow_gate_kronos.json", "w"), indent=2)

# 6 equal-weight 80% judge (mark only; resize decided after judge)
ep = "state/shadow_eq_weight_80.json"; est = json.load(open(ep))
enav = est["cash"] + sum(n * lp(t) for t, n in est["shares"].items())
e_l = [est["start_nav"]] + [h["live_nav"] for h in est["history"]] + [live_nav_pre]; e_s = [h["nav"] for h in est["history"]] + [enav]
out["eq_weight_80"] = dict(nav=round(enav, 2), ret_pct=round((enav / est["start_nav"] - 1) * 100, 2), live_ret_pct=round((live_nav_pre / est["start_nav"] - 1) * 100, 2),
    gap_pts=round((enav - live_nav_pre) / est["start_nav"] * 100, 2), shadow_monday_dd_pct=dd(e_s), live_monday_dd_pct=dd(e_l))
if SAVE:
    est["history"].append(dict(date=D, nav=round(enav, 2), live_nav=round(live_nav_pre, 2))); est["peak_nav"] = round(max(est["peak_nav"], enav), 2); est["as_of"] = now.isoformat()
    json.dump(est, open(ep, "w"), indent=2)

# 7 SPY core checkpoint + first-Monday resize (top-4, top-6 buffer)
sp = "state/shadow_spy_core.json"; sst = json.load(open(sp))
snv = sst["cash"] + sum(n * lp(t) for t, n in sst["shares"].items())
held = [t for t in sst["targets"] if t != "SPY"]
keepn = [t for t in held if rank.get(t, 99) <= 6]
adds = [r["ticker"] for r in sc["rankings"] if r["ticker"] not in keepn and r["ticker"] != "SPY" and r.get("secondary_ok", True)][: 4 - len(keepn)]
stg = {"SPY": 0.4, **{t: 0.1 for t in keepn + adds}}
ssh = {t: round(wt * snv / lp(t), 6) for t, wt in stg.items()}; scash = round(snv - sum(n * lp(t) for t, n in ssh.items()), 2)
s_l = [sst["start_nav"]] + [h["live_nav"] for h in sst["history"]] + [live_nav_pre]; s_s = [sst["start_nav"]] + [h["nav"] for h in sst["history"]] + [snv]
out["spy_core"] = dict(nav=round(snv, 2), ret_pct=round((snv / sst["start_nav"] - 1) * 100, 2), live_ret_pct=round((live_nav_pre / sst["start_nav"] - 1) * 100, 2),
    gap_pts=round((snv - live_nav_pre) / sst["start_nav"] * 100, 2), targets_next=stg, shadow_monday_dd_pct=dd(s_s), live_monday_dd_pct=dd(s_l))
if SAVE:
    sst["history"].append(dict(date=D, nav=round(snv, 2), live_nav=round(live_nav_pre, 2), targets=stg)); sst["targets"] = stg; sst["shares"] = ssh; sst["cash"] = scash
    sst["peak_nav"] = round(max(sst["peak_nav"], snv), 2); sst["as_of"] = now.isoformat()
    json.dump(sst, open(sp, "w"), indent=2)

# 8 VQ satellite vs momentum core since 11/30 (core = momentum names held 11/30 to the pre-rebalance mark; 11/30 daily close as base)
pre_pos = {f["ticker"]: f for f in pre["fills"]}
sat = {t: p for t, p in live_pf["positions"].items() if p.get("book") == "vq_satellite"}
sat_val = sum(p["shares"] * lp(t) for t, p in sat.items()); sat_cost = sum(p["cost_basis"] for p in sat.values())
core_names = pre["keep"] + pre["sells"]
core_sh = {}
for t in core_names:
    if t in live_pf["positions"]: core_sh[t] = live_pf["positions"][t]["shares"]
    else: core_sh[t] = pre_pos[t]["shares"]
base = {}
for t in core_names:
    h = yf.Ticker(t).history(start="2026-11-30", end="2026-12-01", interval="1d")["Close"]; base[t] = float(h.iloc[-1])
core_ret = (sum(core_sh[t] * lp(t) for t in core_names) / sum(core_sh[t] * base[t] for t in core_names) - 1) * 100
out["vq_satellite"] = dict(value=round(sat_val, 2), cost=round(sat_cost, 2), ret_on_cost_pct=round((sat_val / sat_cost - 1) * 100, 2),
    momentum_core_ret_since_1130_close_pct=round(core_ret, 2), gap_pts=round((sat_val / sat_cost - 1) * 100 - core_ret, 2))
print(json.dumps(out, indent=1))
if SAVE:
    json.dump(out, open(f"reports/shadows_result_{D}.json", "w"), indent=2); print("SAVED")
