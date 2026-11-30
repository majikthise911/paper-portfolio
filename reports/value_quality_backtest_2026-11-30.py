#!/usr/bin/env python3
"""2026-11-30 value + quality backtest. Evidence only, never trades.

Test A (rough point-in-time): quarterly (63 trading day) rebalance from 2023-04-03. At each date use the
latest ANNUAL statements (yfinance income_stmt/balance_sheet, FY2022+) whose fiscal year ended at least
90 days earlier. Market cap at date = split-adjusted close x today's share count (no historical share
counts in free data; buyback drift of a few % is ignored). Same 7 measures and ranking as
scripts/value_quality_screen.py. Hold top-N equal weight, 10 bps per side.
Known biases: (1) universe is TODAY's S&P 500 (survivorship: names added after rallies, delisted losers
missing); (2) annual data is staler than the chart's TTM; (3) yfinance restatements. To net out (1) the
honest control is an equal-weight book of the same current constituents (EW_univ).
Test B (biased, look-ahead): today's top-N held over trailing windows. Uses today's fundamentals, so it
knows the future. Shown only to bound the optimistic case.
Momentum control: live-like v4 approx (top-8 by 63d, 252d>-20%, top-10 buffer, 10% each = 80% invested,
21d rebalance) on config/universe.json, same window."""
import json, math, sys, warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
warnings.filterwarnings("ignore")
import numpy as np, pandas as pd, yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from value_quality_screen import rank_frame  # noqa: E402

CACHE = ROOT / "cache" / "value_quality" / "fin"
CACHE.mkdir(parents=True, exist_ok=True)
scr = json.load(open(ROOT / "reports" / "value_quality_screen.json"))
day_dir = ROOT / "cache" / "value_quality" / scr["as_of"][:10]
TICKERS = [r["ticker"] for r in scr["rankings"]]
info = {t: json.loads((day_dir / f"{t}.json").read_text()) for t in TICKERS if (day_dir / f"{t}.json").exists()}

def row(df, names):
    for n in names:
        if n in df.index:
            return df.loc[n]
    return None

def fin(t):
    cf = CACHE / f"{t}.json"
    if cf.exists():
        return json.loads(cf.read_text())
    for k in range(4):
        try:
            tk = yf.Ticker(t); i, b = tk.income_stmt, tk.balance_sheet
            out = {}
            for col in i.columns:
                g = lambda df, ns: (None if (s := row(df, ns)) is None or col not in s.index or pd.isna(s[col]) else float(s[col]))
                out[str(col.date())] = dict(
                    ni=g(i, ["Net Income Common Stockholders", "Net Income"]),
                    rev=g(i, ["Total Revenue", "Operating Revenue"]),
                    ebitda=g(i, ["EBITDA", "Normalized EBITDA"]),
                    eq=g(b, ["Stockholders Equity", "Common Stock Equity"]) if col in b.columns else None)
            cf.write_text(json.dumps(out)); return out
        except Exception as e:
            import time; time.sleep(2 * (k + 1) ** 2); err = e
    print("WARN fin", t, err, file=sys.stderr); return {}

with ThreadPoolExecutor(6) as ex:
    FIN = dict(zip(TICKERS, ex.map(fin, TICKERS)))

uni = json.load(open(ROOT / "config/universe.json"))
MOM = list(dict.fromkeys(uni["etfs"] + uni["mega_caps"]))
allt = sorted(set(TICKERS) | set(MOM))
raw = yf.download(allt, start="2022-01-01", auto_adjust=False, progress=False, threads=True)
PX = raw["Close"].ffill()          # split-adjusted, not dividend-adjusted: for market cap
TR = raw["Adj Close"].ffill()      # total return: for P&L
R = TR.pct_change().fillna(0)
dates = TR.index
shares_now = {t: (info[t]["marketCap"] / (info[t].get("currentPrice") or info[t].get("regularMarketPrice")))
              for t in info if info[t].get("marketCap") and (info[t].get("currentPrice") or info[t].get("regularMarketPrice"))}

def pit_ranks(d):
    rows = {}
    for t in TICKERS:
        f = FIN.get(t) or {}
        ok = [k for k in f if pd.Timestamp(k) + pd.Timedelta(days=90) <= d]
        if not ok or t not in shares_now or t not in PX or pd.isna(PX.at[d, t]):
            continue
        x = f[max(ok)]; mcap = PX.at[d, t] * shares_now[t]
        m = {}
        if x["ni"] is not None: m["earnings_yield"] = x["ni"] / mcap
        if x["rev"]: m["sales_price"] = x["rev"] / mcap
        if x["eq"] is not None: m["book_price"] = x["eq"] / mcap
        if x["ebitda"] is not None: m["ebitda_mcap"] = x["ebitda"] / mcap
        if x["rev"] and x["ni"] is not None: m["net_margin"] = x["ni"] / x["rev"]
        if x["rev"] and x["ebitda"] is not None: m["ebitda_margin"] = x["ebitda"] / x["rev"]
        if x["eq"] and x["eq"] > 0 and x["ni"] is not None: m["roe"] = x["ni"] / x["eq"]
        rows[t] = m
    return rank_frame(pd.DataFrame(rows).T)

def stats(s):
    s = s.dropna(); yrs = (s.index[-1] - s.index[0]).days / 365.25
    r = s.pct_change().dropna()
    return dict(total_pct=round((s.iloc[-1] / s.iloc[0] - 1) * 100, 2),
                cagr_pct=round(((s.iloc[-1] / s.iloc[0]) ** (1 / yrs) - 1) * 100, 2),
                max_dd_pct=round((s / s.cummax() - 1).min() * 100, 2),
                vol_pct=round(r.std() * math.sqrt(252) * 100, 2),
                sharpe0=round(r.mean() / r.std() * math.sqrt(252), 2) if r.std() else None)

def run(start, weight_fn, every):
    w = pd.Series(0.0, index=TR.columns); nav = 1.0; navs = []; state = {}
    i0 = dates.get_indexer([start], method="bfill")[0]
    for k, i in enumerate(range(i0, len(dates))):
        if k > 0:
            r = (w * R.iloc[i]).sum(); nav *= 1 + r
            w = w * (1 + R.iloc[i]) / (1 + r)
        if k % every == 0:
            nw = weight_fn(dates[i], state).reindex(TR.columns).fillna(0)
            nav *= 1 - (nw - w).abs().sum() * 0.001; w = nw
        navs.append(nav)
    return pd.Series(navs, index=dates[i0:])

def vq(n, invested=1.0):
    def f(d, st):
        top = list(pit_ranks(d).index[:n]); st.setdefault("picks", []).append([str(d.date()), top])
        return pd.Series(invested / n, index=top)
    return f

def ew_univ(d, st):
    ok = [t for t in TICKERS if t in TR and not pd.isna(TR.at[d, t])]
    return pd.Series(1 / len(ok), index=ok)

def spy(d, st):
    return pd.Series({"SPY": 1.0})

def mom(d, st):
    i = dates.get_loc(d); P = TR[[c for c in MOM if c in TR]]
    r63 = P.iloc[i] / P.iloc[i - 63] - 1; r12 = P.iloc[i] / P.iloc[i - 252] - 1
    s = r63[r12 > -0.2].dropna().sort_values(ascending=False)
    held = st.get("held", []); keep = [h for h in held if h in list(s.index[:10])]
    top = keep + [t for t in s.index if t not in keep][: 8 - len(keep)]; st["held"] = top
    return pd.Series(0.1, index=top)

START = pd.Timestamp("2023-04-03")
out = {"as_of": str(dates[-1].date()), "doc": __doc__, "test_a_point_in_time_rough": {}, "test_b_biased": {}}
books = {"vq_top20": run(START, vq(20), 63), "vq_top15": run(START, vq(15), 63),
         "vq_top20_80pct": run(START, vq(20, 0.8), 63), "vq_top50": run(START, vq(50), 63),
         "ew_universe": run(START, ew_univ, 63), "spy": run(START, spy, 10**9),
         "momentum_v4_80pct": run(pd.Timestamp("2023-04-03"), mom, 21)}
for lbl, yrs in [("full", None), ("2y", 2), ("1y", 1)]:
    st = START if yrs is None else dates[-1] - pd.DateOffset(years=yrs)
    out["test_a_point_in_time_rough"][lbl] = {k: stats(v[v.index >= st]) for k, v in books.items()}
# calendar-year returns
out["test_a_calendar"] = {k: {str(y): round((g.iloc[-1] / g.iloc[0] - 1) * 100, 2) for y, g in v.groupby(v.index.year)}
                          for k, v in books.items()}
# Test B: today's top N, buy-and-hold over trailing windows (look-ahead)
top_now = scr["top20"]
for lbl, yrs in [("1y", 1), ("3y", 3)]:
    st = dates[-1] - pd.DateOffset(years=yrs); sub = TR[TR.index >= st]
    b = (sub[top_now] / sub[top_now].iloc[0]).mean(axis=1)
    ew = (sub[TICKERS].dropna(axis=1) / sub[TICKERS].dropna(axis=1).iloc[0]).mean(axis=1)
    out["test_b_biased"][lbl] = {"today_top20_bh": stats(b), "ew_universe_bh": stats(ew),
                                 "spy": stats(sub["SPY"] / sub["SPY"].iloc[0])}
# leakage check: how much of today's top 20 the PIT model would pick on the last date
pit_now = list(pit_ranks(dates[-1]).index[:20])
out["pit_top20_today_annual_data"] = pit_now
out["overlap_with_ttm_top20"] = sorted(set(pit_now) & set(top_now))
st = {}; vq(20)(START, st); out["first_picks"] = st["picks"]
p = ROOT / "reports" / "value_quality_backtest_2026-11-30.json"
p.write_text(json.dumps(out, indent=1, default=str) + "\n")
print(json.dumps({k: out[k] for k in ["test_a_point_in_time_rough", "test_a_calendar", "test_b_biased", "overlap_with_ttm_top20"]}, indent=1))
