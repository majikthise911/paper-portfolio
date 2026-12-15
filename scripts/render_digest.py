#!/usr/bin/env python3
"""Render the fixed numeric sections of the paper-portfolio digests from state files.

Read-only. Never trades, never writes state, never fetches prices.

Kinds:
  daily   morning mark (Tue-Fri): vs the prior trading day's close mark
  eod     5:14 PM end-of-day summary: vs the prior trading day's close mark,
          fills since that close, Active lead vs the prior close
  weekly  Monday update: NAVs, benchmarks, baselines, fills since the prior
          Monday close, scorecard lines from reports/scoreboard.json

Data sources:
  reports/pnl_history.json                 household, sleeve, benchmark and baseline series
  reports/scoreboard.json                  weekly scorecard lines
  ledgers (Momentum equity/crypto, Active equity/crypto) for fills
  git history of the four portfolio.json books for per-position movers

Usage:
  .venv/bin/python scripts/render_digest.py --kind daily|eod|weekly
  .venv/bin/python scripts/render_digest.py --kind eod --as-of 2026-12-14T15:25:31-05:00
  .venv/bin/python scripts/render_digest.py --kind daily --prior 2026-12-14T15:25:31-05:00
"""
from __future__ import annotations

import argparse
import json
import subprocess
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
TZ = ZoneInfo("America/New_York")
START = 125000.0

BOOKS = [
    ("Momentum", "equity", "state/portfolio.json"),
    ("Momentum", "crypto", "sleeves/crypto/state/portfolio.json"),
    ("Active", "equity", "sleeves/active/equity/state/portfolio.json"),
    ("Active", "crypto", "sleeves/active/crypto/state/portfolio.json"),
]
LEDGERS = [
    ("Momentum", "equity", "state/ledger.jsonl"),
    ("Momentum", "crypto", "sleeves/crypto/state/ledger.jsonl"),
    ("Active", "equity", "sleeves/active/equity/state/ledger.jsonl"),
    ("Active", "crypto", "sleeves/active/crypto/state/ledger.jsonl"),
]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def ts(s: str) -> datetime:
    d = datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=TZ)


def money(v: float) -> str:
    return f"${v:,.2f}"


def signed(v: float) -> str:
    if abs(v) < 0.005:
        return "$0.00"
    return ("+" if v > 0 else "-") + f"${abs(v):,.2f}"


def pct(v: float) -> str:
    return f"{v:+.2f}%"


def label(d: datetime) -> str:
    d = d.astimezone(TZ)
    h = d.hour % 12 or 12
    ap = "AM" if d.hour < 12 else "PM"
    return f"{DAYS[d.weekday()]} {d.month}/{d.day:02d} {h}:{d.minute:02d} {ap} ET"


def short_day(d: datetime) -> str:
    d = d.astimezone(TZ)
    return f"{DAYS[d.weekday()]} {d.month}/{d.day:02d}"


def load_series() -> dict:
    return json.loads((ROOT / "reports" / "pnl_history.json").read_text())["series"]


def cluster_end(series: dict, t: datetime, window_s: int = 600) -> datetime:
    """One run writes sleeve marks a few seconds apart. Extend t to the last point
    of the same run (within 10 minutes, same ET date) so every series is included."""
    end = t
    day = t.astimezone(TZ).date()
    for pts in series.values():
        for p in pts:
            d = ts(p["ts"])
            if t < d <= t + timedelta(seconds=window_s) and d.astimezone(TZ).date() == day:
                end = max(end, d)
    return end


def at_or_before(points: list[dict], t: datetime) -> dict | None:
    best = None
    for p in points:
        if ts(p["ts"]) <= t:
            best = p
        else:
            break
    return best


def close_marks(points: list[dict]) -> list[dict]:
    """Last mark at or after 3:00 PM ET on each weekday."""
    by_day: dict = {}
    for p in points:
        d = ts(p["ts"]).astimezone(TZ)
        if d.weekday() < 5 and d.hour >= 15:
            by_day[d.date()] = p
    return [by_day[k] for k in sorted(by_day)]


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def snapshot_commit(t: datetime) -> str | None:
    """Latest commit whose state/portfolio.json as_of is at or before t (within 1 minute after)."""
    best = None
    for line in git("log", "--format=%H %cI", "--", "state/portfolio.json").splitlines():
        h, _ = line.split()
        try:
            pf = json.loads(git("show", f"{h}:state/portfolio.json"))
            a = ts(pf["as_of"])
        except Exception:
            continue
        if a <= t or (a - t).total_seconds() <= 60:
            if best is None or a > best[1]:
                best = (h, a)
    return best[0] if best else None


def positions_at(commit: str | None) -> dict:
    out = {}
    for hh, sleeve, path in BOOKS:
        try:
            raw = (ROOT / path).read_text() if commit is None else git("show", f"{commit}:{path}")
            pf = json.loads(raw)
        except Exception:
            continue
        for t, p in (pf.get("positions") or {}).items():
            if float(p.get("shares") or 0):
                out[(hh, sleeve, t)] = p
    return out


def movers(cur_commit: str | None, prior_commit: str | None) -> dict:
    cur = positions_at(cur_commit)
    pri = positions_at(prior_commit)
    res: dict = {"Momentum": [], "Active": [], "changed": []}
    for key in set(cur) | set(pri):
        hh, sleeve, t = key
        a, b = pri.get(key), cur.get(key)
        name = t.replace("-USD", "")
        if a and b and abs(float(a["shares"]) - float(b["shares"])) < 1e-9:
            pa, pb = float(a["last_price"]), float(b["last_price"])
            delta = float(a["shares"]) * (pb - pa)
            res[hh].append((round(delta, 2), name, (pb / pa - 1) * 100 if pa else 0.0))
        else:
            res["changed"].append(f"{hh} {name}")
    for hh in ("Momentum", "Active"):
        res[hh].sort(key=lambda r: r[0])
    return res


def fills_between(t0: datetime, t1: datetime) -> list[dict]:
    out = []
    for hh, sleeve, path in LEDGERS:
        p = ROOT / path
        if not p.exists():
            continue
        for line in p.read_text().splitlines():
            if not line.strip():
                continue
            e = json.loads(line)
            if e.get("type") not in ("trade_batch",) or not e.get("fills"):
                continue
            t = ts(e["ts"])
            if t0 < t <= t1:
                for f in e["fills"]:
                    out.append({"hh": hh, "sleeve": sleeve, "ts": t, **f})
    out.sort(key=lambda f: f["ts"])
    return out


def fill_sentence(f: dict) -> str:
    side = str(f.get("side", "")).capitalize()
    sh = float(f["shares"])
    shs = f"{sh:,.0f}" if abs(sh - round(sh)) < 1e-9 else f"{sh:.6f}"
    name = str(f["ticker"]).replace("-USD", "")
    s = f"{side} {shs} {name} at {money(float(f['price']))} (about {money(float(f.get('dollars') or sh * float(f['price'])))})"
    if f.get("book"):
        s += f", book {f['book']}"
    if f.get("reason"):
        s += f", {str(f['reason']).replace('_', ' ')}"
    if f.get("realized_pnl") is not None:
        r = float(f["realized_pnl"])
        s += f", realized {'gain' if r >= 0 else 'loss'} of {money(abs(r))}"
    return s + "."


def navs(series: dict, t: datetime) -> dict:
    out = {}
    for k in ("household", "equity", "crypto", "active_household", "active_equity", "active_crypto",
              "spy", "btc", "bh_5050", "household_bh"):
        p = at_or_before(series.get(k) or [], t)
        out[k] = p
    return out


def since_start(p: dict) -> float:
    base = float(p.get("starting_capital") or START)
    return (float(p["nav"]) / base - 1) * 100


def render(kind: str, as_of: str | None, prior: str | None) -> str:
    series = load_series()
    hh = series["household"]
    if as_of:
        cur_t = ts(as_of)
    else:
        cur_t = ts(hh[-1]["ts"])
    cur_t = cluster_end(series, cur_t)
    cur = navs(series, cur_t)
    cur_t = ts(cur["household"]["ts"])

    if prior:
        pri_t = ts(prior)
    elif kind == "weekly":
        closes = [c for c in close_marks(hh) if ts(c["ts"]) < cur_t and ts(c["ts"]).astimezone(TZ).weekday() == 0]
        if not closes:
            closes = [c for c in close_marks(hh) if ts(c["ts"]) < cur_t]
        pri_t = ts(closes[-1]["ts"]) if closes else None
    else:
        closes = [c for c in close_marks(hh) if ts(c["ts"]).astimezone(TZ).date() < cur_t.astimezone(TZ).date()]
        pri_t = ts(closes[-1]["ts"]) if closes else None
    if pri_t:
        pri_t = cluster_end(series, pri_t)
    pri = navs(series, pri_t) if pri_t else None
    if pri_t:
        pri_t = ts(pri["household"]["ts"])

    mom = float(cur["household"]["nav"])
    act = float(cur["active_household"]["nav"])
    base = float(cur["bh_5050"]["nav"])
    L: list[str] = []
    title = {"daily": "Paper daily mark", "eod": "End of day", "weekly": "Weekly update"}[kind]
    L.append(f"{title} for {short_day(cur_t)}, as of {label(cur_t).split(' ', 2)[2]}.")
    L.append("")

    # Momentum
    eq, cr = cur["equity"], cur["crypto"]
    s = (f"Momentum household is at {money(mom)}")
    if pri:
        d = mom - float(pri["household"]["nav"])
        s += f", {'up' if d >= 0 else 'down'} {money(abs(d))} since the {label(pri_t)} mark"
    s += f", and {'up' if mom >= START else 'down'} {money(abs(mom - START))} ({pct(since_start(cur['household']))}) since the {money(START)} start."
    L.append(s)
    spy_r = since_start(cur["spy"])
    btc_r = since_start(cur["btc"])
    eq_r = since_start(eq)
    cr_r = since_start(cr)
    L.append(
        f"Equity is at {money(float(eq['nav']))} ({pct(eq_r)} since start), {abs(eq_r - spy_r):.2f} points "
        f"{'ahead of' if eq_r >= spy_r else 'behind'} SPY, which is {pct(spy_r)}. "
        f"Crypto is at {money(float(cr['nav']))} ({pct(cr_r)} since start), {abs(cr_r - btc_r):.2f} points "
        f"{'ahead of' if cr_r >= btc_r else 'behind'} BTC, which is {pct(btc_r)}."
    )
    # Active
    s = f"Active household is at {money(act)}"
    if pri:
        d = act - float(pri["active_household"]["nav"])
        s += f", {'up' if d >= 0 else 'down'} {money(abs(d))} since the {label(pri_t)} mark"
    s += f", and {'up' if act >= START else 'down'} {money(abs(act - START))} ({pct(since_start(cur['active_household']))}) since start."
    lead = act - mom
    s += f" Active {'leads' if lead >= 0 else 'trails'} Momentum by {money(abs(lead))}"
    if pri and kind == "eod":
        plead = float(pri["active_household"]["nav"]) - float(pri["household"]["nav"])
        s += f" (was {money(plead)} at the {label(pri_t)} mark)"
    L.append(s + ".")
    # Baselines
    sb = (f"Against the 50/50 SPY+BTC baseline ({money(base)}, {pct(since_start(cur['bh_5050']))}), "
          f"Momentum is {'ahead' if mom >= base else 'behind'} by {money(abs(mom - base))} and "
          f"Active is {'ahead' if act >= base else 'behind'} by {money(abs(act - base))}.")
    if kind == "weekly":
        hb = float(cur["household_bh"]["nav"])
        sb += (f" Stacked SPY+BTC buy-and-hold is at {money(hb)} ({pct(since_start(cur['household_bh']))}).")
        dl = (date(cur_t.astimezone(TZ).year, 12, 31) - cur_t.astimezone(TZ).date()).days
        if dl >= 0:
            sb += f" {dl} days left to 12/31."
    L.append(sb)

    # Fills
    L.append("")
    if pri_t:
        fl = fills_between(pri_t, cur_t + (cur_t - cur_t))
        # include fills up to the end of the current mark minute cluster
        fl = fills_between(pri_t, max(cur_t, ts(cur["active_household"]["ts"])))
    else:
        fl = []
    if not fl:
        L.append("No paper fills since the prior mark." if pri_t else "No prior mark found.")
    else:
        for h in ("Active", "Momentum"):
            fs = [f for f in fl if f["hh"] == h]
            if not fs:
                continue
            realized = sum(float(f.get("realized_pnl") or 0) for f in fs)
            L.append(f"{h} booked {len(fs)} paper fill{'s' if len(fs) != 1 else ''}, net realized P&L {signed(realized)}:")
            for f in fs:
                L.append(f"  {label(f['ts'])}: " + fill_sentence(f))

    # Movers
    if pri_t and kind in ("daily", "eod"):
        cc = snapshot_commit(cur_t)
        pc = snapshot_commit(pri_t)
        mv = movers(cc, pc)
        L.append("")
        L.append(f"Biggest movers since the {label(pri_t)} mark:")
        for h in ("Momentum", "Active"):
            rows = mv[h]
            downs = [r for r in rows if r[0] < 0][:3]
            ups = [r for r in rows[::-1] if r[0] > 0][:1]
            parts = [f"{n} {signed(d)} ({pct(p)})" for d, n, p in downs]
            uparts = [f"{n} {signed(d)} ({pct(p)})" for d, n, p in ups]
            line = f"  {h}: "
            line += ("down: " + ", ".join(parts)) if parts else "down: none"
            line += ("; up: " + ", ".join(uparts)) if uparts else "; up: none"
            L.append(line + ".")
        if mv["changed"]:
            L.append("  Positions opened, closed or resized in the span (excluded from movers): "
                     + ", ".join(sorted(mv["changed"])) + ".")

    # Scorecard
    if kind == "weekly":
        L.append("")
        L.append("Scorecard:")
        try:
            sbj = json.loads((ROOT / "reports" / "scoreboard.json").read_text())
            for e in sbj.get("experiments") or []:
                if e.get("status") in ("running", "shadow", "live"):
                    L.append(f"  {e.get('name')} [{e.get('status')}, judge {e.get('decide')}]: {e.get('result')}")
        except Exception as ex:
            L.append(f"  scoreboard unavailable: {ex}")
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kind", choices=["daily", "eod", "weekly"], required=True)
    ap.add_argument("--as-of", help="ISO timestamp of the mark to render (default: latest)")
    ap.add_argument("--prior", help="ISO timestamp of the comparison mark (default: prior close, or prior Monday close for weekly)")
    a = ap.parse_args()
    out = render(a.kind, a.as_of, a.prior)
    if "\u2014" in out or "\u2013" in out:
        out = out.replace("\u2014", ", ").replace("\u2013", "-")
    print(out, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
