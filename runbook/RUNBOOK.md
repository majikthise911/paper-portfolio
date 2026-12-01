# Paper routine runbook

Shared rules for the daily mark, weekly mark, market-hours refresh, and end-of-day runs. Point routine prompts here instead of repeating this text. Do not change rules, trades, outputs, or schedules without Jordan's approval. Never place real trades.

## Host

Prefer Marvin at `/Volumes/Marvin SSD/Projects/paper-portfolio` (machineId `394debd9-d085-43e0-b11a-c6d68039a7c6`). If Marvin is unreachable, use the box mirror at `/home/box/agent-data/paper-portfolio`. Always run with `.venv/bin/python`.

## Sync guard

Before work: `git fetch`, then fast-forward only.

If `state/routine_runs.json` is the only dirty file, stash it, fast-forward, then stash pop. If the pop conflicts, `git checkout -- state/routine_runs.json` and continue.

If any other file is dirty or the branch has diverged, stop and treat it as a hard failure. Never resolve conflicts in `ledger.jsonl`, `portfolio.json`, or `pnl_history`.

After a run that commits: push `master` and `main`, then sync the other copy with the same guard.

## Dashboard (scoreboard Page)

The only live dashboard is the scoreboard Page:

- canvas id `ce597a51-23bb-4956-adcc-ee423ae7995f`
- https://cursor.com/canvas/store-e3fd25d4-c982-4f22-8434-84ee5463491b/ce597a51-23bb-4956-adcc-ee423ae7995f

GitHub Pages is retired. Never copy the HTML into `docs/` or link it.

Commit and push to `master` and `main`. Sync the box mirror.

Refresh the Page numbers on the box, after reports are current:

```
/home/box/agent-data/paper-portfolio/.venv/bin/python /home/box/agent-data/paper-canvas/page_refresh.py
```

- If it prints `SKIP`, the DATA line is unchanged. Do not call EditCanvas or ReadCanvas.
- If it prints `APPLY`, EditCanvas the Page. Replace the line between `// DATA:BEGIN` and `// DATA:END`. Use the exact contents of `/home/box/agent-data/paper-canvas/last_data_line.txt` as `old_string` and `/home/box/agent-data/paper-canvas/new_data_line.txt` as `new_string` (strip the trailing newline from each file). Then run:

```
/home/box/agent-data/paper-portfolio/.venv/bin/python /home/box/agent-data/paper-canvas/page_refresh.py --commit
```

- If EditCanvas reports a mismatch, ReadCanvas the Page, extract the current DATA line, write it to `last_data_line.txt`, and retry the edit. Then `--commit`.
- Call WriteCanvas with `build.sh` output only if the layout changed. Never create a new Page.

## Digests

Write full sentences. Do not use em dashes. Never place real trades.

Send only the daily mark (about 8:09 AM ET), the Monday weekly update, the 5:14 PM ET end-of-day summary, and hard failures Jordan must act on. Market-hours refreshes (11:23 AM and 3:23 PM ET) stay quiet unless something fails hard. Jordan does not want per-fill intraday messages.

## Satellites and shadows

Live Momentum equity satellite since 2026-11-30 is value + quality (top 15, about 10% of the sleeve). The mean-reversion satellite was retired the same day. Judge dates, kill rules, and shadow books live in `state/experiments.json`. Read that file at run time; do not hard-code results in prompts.

Open or live trials as of this runbook:

- Value + quality satellite (live): checkpoint 12/14, judge 12/28. Kill if it trails the momentum core by more than 3 points or drops more than 8% on cost.
- Value + quality top-20 at 80% invested (shadow): checkpoint 12/14, judge 12/28.
- BTC 200-day trend gate (shadow): judge 12/14.
- Trend gate plus Kronos BTC override (shadow): judge 12/28.
- Kronos regime, monthly vs weekly, equal-weight 80%: judge 12/07.
- SPY-core 40% plus top-4: checkpoint 12/07, judge 1/04.
- Mean-reversion satellite: killed 11/30.

## Price cache

`scripts/price_cache.py` stores last quotes in `cache/price_cache.json`, which is gitignored. A quote is reused if it is less than 20 minutes old and the market session still matches (US equity: premarket, regular hours, after hours, or closed; crypto: the ET calendar day).

Bypass the cache and fetch a fresh yfinance quote when:

- `fresh=True` is passed to `last_close` or `minute_last`
- `--fresh-prices` is on the command line
- env `PAPER_FRESH_PRICES=1` or `PAPER_PRICE_CACHE=off`
- the clock is in the weekday 3:00-4:00 PM ET Active evaluation window
- any booking or fill path (Active `last_price` in `ema_scan_lib.py` does not use this cache)

Historical yfinance series used for P&L charts and `bench_return_since` are not cached.
