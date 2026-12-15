#!/usr/bin/env python3
"""Weekly pass gates for 5x Mode. Read-only. Never trades, never writes state.

Prints:
- whether today (ET) is the first Monday of the month
- BACKTEST RUN (first Monday) or BACKTEST REUSE plus the last stored
  reports/method_backtest_<date>.json numbers with their date
- open trials from state/experiments.json with judge date, checkpoint dates,
  and whether a keep/kill/promote decision is due today
- KRONOS_SKIP: the manual Kronos regime run is retired (both Kronos trials
  were killed on 2026-12-07; nothing live depends on it)

Usage:
  .venv/bin/python scripts/weekly_gate.py [--date YYYY-MM-DD]
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
TZ = ZoneInfo("America/New_York")
OPEN_STATUSES = {"running", "shadow", "live"}


def is_first_monday(d: date) -> bool:
    return d.weekday() == 0 and d.day <= 7


def stored_backtests() -> list[tuple[str, Path]]:
    out = []
    for p in (ROOT / "reports").glob("method_backtest_*.json"):
        m = re.match(r"method_backtest_(\d{4}-\d{2}-\d{2})\.json$", p.name)
        if m:
            out.append((m.group(1), p))
    return sorted(out)


def fmt_pct(v) -> str:
    return "n/a" if v is None else f"{float(v):+.2f}%"


def print_backtest(d: date) -> None:
    files = stored_backtests()
    if is_first_monday(d):
        print("BACKTEST RUN: first Monday of the month. Run .venv/bin/python scripts/method_backtest.py "
              f"and keep reports/method_backtest_{d.isoformat()}.json.")
        return
    if not files:
        print("BACKTEST REUSE: no stored method_backtest file found.")
        return
    last_date, path = files[-1]
    print(f"BACKTEST REUSE: not the first Monday. Last stored 1-year backtest is from {last_date} "
          f"({path.relative_to(ROOT)}). Do not rerun.")
    data = json.loads(path.read_text())
    for key in ("equity_1y", "crypto_1y"):
        block = data.get(key) or {}
        rows = block.get("results") or []
        if not rows:
            continue
        parts = []
        for r in rows:
            s = f"{r.get('method')} {fmt_pct(r.get('total_ret'))}"
            if r.get("max_dd") is not None:
                s += f" (max dd {float(r['max_dd']):.2f}%)"
            parts.append(s)
        print(f"  {key} {block.get('start')} to {block.get('end', 'n/a')}: " + "; ".join(parts) + ".")


def print_trials(d: date) -> None:
    exp = json.loads((ROOT / "state" / "experiments.json").read_text())
    rows = exp.get("experiments") or []
    print("OPEN TRIALS (score shadows weekly; decide only when JUDGE DUE):")
    due = []
    for e in rows:
        status = str(e.get("status") or "")
        if status not in OPEN_STATUSES:
            continue
        decide = str(e.get("decide") or "")
        text = json.dumps(e)
        checkpoints = sorted(set(re.findall(r"[Cc]heckpoint (\d{1,2}/\d{1,2})", text)))
        flag = ""
        try:
            dd = date.fromisoformat(decide)
            if dd == d:
                flag = " JUDGE DUE TODAY"
                due.append(e.get("id"))
            elif dd < d:
                flag = " JUDGE DATE PASSED, check whether it was recorded"
        except ValueError:
            pass
        cp = f", checkpoint {' and '.join(checkpoints)}" if checkpoints else ""
        print(f"  {e.get('id')}: {status}, judge {decide}{cp}.{flag}")
        rule = e.get("rule")
        if rule:
            print(f"    rule: {rule}")
    print("JUDGE DUE TODAY: " + (", ".join(due) if due else "none") + ".")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--date", help="ET date to evaluate, YYYY-MM-DD (default today)")
    args = ap.parse_args()
    d = date.fromisoformat(args.date) if args.date else datetime.now(TZ).date()
    print(f"WEEKLY GATE for {d.isoformat()} ({d.strftime('%A')})")
    print("FIRST MONDAY: " + ("yes" if is_first_monday(d) else "no"))
    print_backtest(d)
    print_trials(d)
    print("KRONOS_SKIP: manual Kronos regime run retired 2026-12-15 (5x Mode). "
          "Keep sleeves/crypto/scripts/kronos_regime.py and the Kronos shadow files; do not call them.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
