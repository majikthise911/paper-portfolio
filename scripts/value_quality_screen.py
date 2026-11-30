#!/usr/bin/env python3
"""Value + quality screen of the S&P 500 (after the @InTheAssembly "Best vs worst value" chart).

Valuation (4): earnings yield (E/P), sales/price, book/price, EBITDA/market cap.
Profitability (3): net margin, EBITDA margin, return on equity.
All trailing 12 months from yfinance .info. Each measure is percentile-ranked across the
universe (higher is better), valuation rank = mean of the 4, profitability rank = mean of the 3,
combined = mean of the two. A name needs at least 3 of 4 valuation and 2 of 3 profitability
measures to be ranked. Missing measures are skipped, not zero-filled.

Evidence only, never trades. Writes reports/value_quality_screen.json.
.info pulls are cached per ticker per day in cache/value_quality/ (gitignored) so reruns and
rate-limit retries are cheap.
"""
from __future__ import annotations

import io
import json
import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests
import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "cache" / "value_quality"
OUT = ROOT / "reports" / "value_quality_screen.json"
NY = ZoneInfo("America/New_York")
WIKI = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
UA = {"User-Agent": "Mozilla/5.0 (paper-portfolio research script)"}
FIELDS = ["currentPrice", "regularMarketPrice", "marketCap", "trailingPE", "trailingEps",
          "totalRevenue", "priceToSalesTrailing12Months", "priceToBook", "bookValue", "ebitda",
          "profitMargins", "ebitdaMargins", "returnOnEquity", "sector", "shortName"]
VAL = ["earnings_yield", "sales_price", "book_price", "ebitda_mcap"]
PROF = ["net_margin", "ebitda_margin", "roe"]


def constituents():
    CACHE.mkdir(parents=True, exist_ok=True)
    day = datetime.now(NY).strftime("%Y-%m-%d")
    cf = CACHE / f"sp500_{day}.json"
    if cf.exists():
        return json.loads(cf.read_text())
    html = requests.get(WIKI, headers=UA, timeout=30).text
    df = pd.read_html(io.StringIO(html), attrs={"id": "constituents"})[0]
    rows = [{"ticker": str(s).replace(".", "-"), "name": n, "gics_sector": g}
            for s, n, g in zip(df["Symbol"], df["Security"], df["GICS Sector"])]
    cf.write_text(json.dumps(rows))
    return rows


def _num(x):
    try:
        x = float(x)
        return None if math.isnan(x) or math.isinf(x) else x
    except (TypeError, ValueError):
        return None


def fetch_info(t: str, day: str, tries: int = 4):
    cf = CACHE / day / f"{t}.json"
    if cf.exists():
        return json.loads(cf.read_text())
    err = None
    for k in range(tries):
        try:
            info = yf.Ticker(t).info or {}
            rec = {f: info.get(f) for f in FIELDS}
            if rec.get("marketCap") is None and k < tries - 1:
                raise ValueError("empty info")
            cf.parent.mkdir(parents=True, exist_ok=True)
            cf.write_text(json.dumps(rec))
            return rec
        except Exception as e:  # rate limit or transient
            err = e
            time.sleep(2 * (k + 1) ** 2)
    print(f"WARN {t}: {err}", file=sys.stderr)
    return None


def measures(rec):
    if not rec:
        return {}
    px = _num(rec.get("currentPrice")) or _num(rec.get("regularMarketPrice"))
    mcap = _num(rec.get("marketCap"))
    m = {}
    pe, eps = _num(rec.get("trailingPE")), _num(rec.get("trailingEps"))
    if eps is not None and px:
        m["earnings_yield"] = eps / px          # negative earnings rank at the bottom
    elif pe:
        m["earnings_yield"] = 1 / pe
    rev = _num(rec.get("totalRevenue"))
    ps = _num(rec.get("priceToSalesTrailing12Months"))
    if rev and mcap:
        m["sales_price"] = rev / mcap
    elif ps:
        m["sales_price"] = 1 / ps
    bv, pb = _num(rec.get("bookValue")), _num(rec.get("priceToBook"))
    if bv is not None and px:
        m["book_price"] = bv / px               # negative book ranks at the bottom
    elif pb:
        m["book_price"] = 1 / pb
    eb = _num(rec.get("ebitda"))
    if eb is not None and mcap:
        m["ebitda_mcap"] = eb / mcap
    for k, f in [("net_margin", "profitMargins"), ("ebitda_margin", "ebitdaMargins"), ("roe", "returnOnEquity")]:
        v = _num(rec.get(f))
        if v is not None:
            m[k] = v
    return m


def rank_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Percentile ranks (0..100, higher better) plus combined scores. Pure function, reused by the backtest."""
    r = pd.DataFrame(index=df.index)
    for c in VAL + PROF:
        if c in df:
            r[c] = df[c].rank(pct=True) * 100
    nv = r[[c for c in VAL if c in r]].notna().sum(axis=1)
    npf = r[[c for c in PROF if c in r]].notna().sum(axis=1)
    r["valuation_rank"] = r[[c for c in VAL if c in r]].mean(axis=1)
    r["profitability_rank"] = r[[c for c in PROF if c in r]].mean(axis=1)
    r = r[(nv >= 3) & (npf >= 2)].copy()
    r["combined"] = (r["valuation_rank"] + r["profitability_rank"]) / 2
    return r.sort_values("combined", ascending=False)


def main():
    day = datetime.now(NY).strftime("%Y-%m-%d")
    cons = constituents()
    meta = {c["ticker"]: c for c in cons}
    recs, failed = {}, []
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(fetch_info, t, day): t for t in meta}
        for f in as_completed(futs):
            t = futs[f]
            rec = f.result()
            (recs.__setitem__(t, rec) if rec else failed.append(t))
    df = pd.DataFrame({t: measures(r) for t, r in recs.items()}).T
    ranked = rank_frame(df)
    rows = []
    for i, (t, r) in enumerate(ranked.iterrows(), 1):
        raw = df.loc[t]
        rows.append({
            "rank": i, "ticker": t, "name": meta[t]["name"], "gics_sector": meta[t]["gics_sector"],
            "combined": round(r["combined"], 2), "valuation_rank": round(r["valuation_rank"], 2),
            "profitability_rank": round(r["profitability_rank"], 2),
            "raw": {k: (round(float(raw[k]), 4) if pd.notna(raw.get(k)) else None) for k in VAL + PROF},
            "price": _num(recs[t].get("currentPrice")) or _num(recs[t].get("regularMarketPrice")),
        })
    out = {
        "as_of": datetime.now(NY).isoformat(timespec="seconds"),
        "source": "Wikipedia S&P 500 constituents + yfinance .info (TTM). Not point-in-time.",
        "method": __doc__.strip().split("\n\n")[1].replace("\n", " "),
        "universe": len(meta), "ranked": len(rows), "unranked_missing_data": sorted(set(recs) - set(ranked.index)),
        "fetch_failed": sorted(failed),
        "top20": [r["ticker"] for r in rows[:20]],
        "bottom20": [r["ticker"] for r in rows[-20:]],
        "rankings": rows,
    }
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(f"ranked {len(rows)}/{len(meta)}; failed {len(failed)}; top20 {out['top20']}")


if __name__ == "__main__":
    main()
