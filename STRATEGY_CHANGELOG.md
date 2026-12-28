# Strategy change log

Approved tweaks to paper portfolio rules, universe, caps, or signal.
Trade fills stay in `state/ledger.jsonl`. This file is the human-readable history of strategy decisions.

Format per entry: date (America/New_York), what changed, why, Jordan approval note, effective when.

## 2026-11-30 (midday), Value + quality: new screen, live satellite replaces MR satellite, new shadow

- **Sleeve:** Momentum equity (rule_version 5). Momentum core (70%) untouched; next monthly rebalance 12/07.
- **Trigger:** Jordan 11/30 shared the @InTheAssembly "Best vs worst value" chart (485 S&P 500 names ranked on 4 valuation and 3 profitability measures) and said "if you think it's worth it then do it."
- **New screen:** `scripts/value_quality_screen.py` ranks today's S&P 500 (Wikipedia list) on earnings yield, sales/price, book/price, EBITDA/market cap, net margin, EBITDA margin and ROE (yfinance TTM), percentile ranks averaged within each group, combined = mean of the two. Output `reports/value_quality_screen.json` (502 of 503 ranked). Top 20 lines up with the chart's top-left cluster (APA, FIS, EIX, CF, EOG, FSLR, OXY, MU, NEM, ALL, EQT, TROW...).
- **Backtest (`reports/value_quality_backtest_2026-11-30.json`):** rough point-in-time, quarterly, 10 bps, 2023-04-03 to 2026-11-27, annual statements with a 90-day lag, market cap from split-adjusted price x today's share count. Top-20 CAGR 21.05% (max DD -17.51%, vol 17.5%) vs SPY 18.58% (-18.76%, 15.3%), live-like momentum 13.80% (-21.12%, 15.7%), and an equal-weight book of the same current constituents 20.59% (-17.84%, 14.3%). Last 2y: 20.51% vs SPY 11.60%, momentum 3.62%, EW universe 15.05%. Last 1y: 27.61% vs 9.13%, -4.57%, 20.23%. Lost to SPY and EW in 2023 (6.1% vs 17.0%). Biases: universe is today's members (survivorship; the EW-universe control nets most of it, and against it the edge is only +0.5 pt CAGR over the full window, +5 to +7 pts over the last 1 to 2 years); annual data is staler than TTM; yfinance restatements. Today's-top-20 held over trailing windows (look-ahead, bound only): 1y +33.2%, 3y +112.9%.
- **Decision:** beats SPY and momentum clearly on the rough point-in-time test, so it gets money, but only satellite money because most of the edge over SPY is shared with plain equal weight. The MR satellite (-2.6% on cost since 11/02, judge was 12/07) is retired a week early on capital-allocation grounds, since the satellite budget is capped at 10% and the momentum sleeve had only about $3.7k above its 20% cash floor. Free cash alone could not fund 15 names.
- **Trades 12:58 ET (yfinance 1m):** sold GLD, EEM, IWM, AVGO, GOOGL, QQQ, NVDA, JPM (all MR, realized $-283.15). Bought 15 VQ names at ~$658 each (9.83% of NAV), tagged book=vq_satellite. Post-trade cash 22.08%, max name 10.86%, max sector 22.77%, AAPL+MSFT+NVDA 18.65%, energy total 13.41% (XLE plus 5 VQ energy names). Details `reports/rebalance_vq_2026-11-30.json`.
- **New shadow:** `state/shadow_value_quality.json`, top 20 at 4% each (80% invested), started 12:59 ET from live equity NAV $99,202.18. Marked daily by `scripts/mark.py` and on every `scripts/dashboard.py` run (one row per date), shown on the scoreboard as kind `value_quality`.
- **Jordan approval:** Standing order 2026-10-05 plus 11/30 chat.
- **How we judge:** Checkpoint 12/14, judge 12/28. Satellite: kill if its return on cost trails the momentum core by >3 pts since 11/30 or it is down >8% on cost. Shadow: promote toward a 30-40% core slice at the 2027-01-04 rebalance if it leads live equity by >2 pts with no more than 1 pt extra drawdown; kill if it trails by >2 pts. Quarterly rebalance otherwise, next 2027-03-01.

## 2026-11-23, Weekly pass: RS alt filter dropped, new SPY-core equity shadow

- **Sleeve:** all (live rules unchanged: equity momentum v4 monthly + MR satellite, crypto v2, Active v9)
- **Trades (rule-following, not rule changes):** Crypto v2 sold ETH (252d -26.9% fails the -20% secondary filter). SOL and AVAX also fail, so only LINK qualifies and the second alt slot sits in cash (sleeve 35% cash). BTC and LINK held in band. MR satellite sold XLI (no longer bottom 8) and bought JPM. Momentum equity mark-only (next rebalance 12/07). Fills at yfinance 1m prices, 09:33 ET.
- **Decision, RS alt filter (judge date today):** DROPPED. Final mark: shadow -17.55% vs live v2 -16.88% since 10/26 (gap -0.67 pts; Monday drawdown -17.55% vs -17.07%). The gap swung from -0.28 to +0.79 to -0.67 pts within this one morning, so there is no edge separable from noise. It never approached the +1.5 pt promote bar in 4 weeks, and all it does in this tape is swap alts for more BTC, which is itself falling. The de-risk idea is tested better by the BTC 200d trend gate (judge 12/14). State file kept and marked closed.
- **Shadow fix (promised 11/16):** the weekly-vs-monthly drawdown readout is now like-for-like (both from Monday marks). 11/23: live -4.66% vs shadow -4.29%, gap -0.37 pts return and 0.37 pts drawdown, both inside the revert thresholds.
- **Owed items verified, not duplicated:** Active equity cash-starvation fix is rule v9 rotation funding (2026-11-02 entry above; `sleeves/active/equity/config/rules.json` rotation_funding enabled, max 1/day; experiments.json `active_rotation_funding`, judge 11/30). Kronos shadow exists (2026-11-02 entry above; `sleeves/crypto/state/shadow_kronos.json`; experiments.json `crypto_kronos_regime`, judge 12/07). Marvin was offline today, so Kronos was marked, not resized.
- **New shadow:** SPY core 40% + top-4 momentum at 10% each, 20% cash (`state/shadow_spy_core.json`), started from live equity NAV $97,352.77 at 09:33 ET: SPY 40%, BRK-B, AAPL, XLP, XLV 10% each. Backtest (`reports/equity_variants_backtest_2026-11-23.json`, monthly, 10 bps): 1y +0.59% vs control -1.85%; 2y +11.94% vs +4.86%; 3y +40.60% vs +34.30%; 5y +52.75% vs +47.26%; 3m and 6m about 0.3 pts worse. Drawdown about equal, turnover about 40% lower. Also tested and rejected: an absolute-momentum gate (5y +24.58% vs +47.26%, deeper drawdown) and a 63/126/252d blended rank (worse on every window under 3y).
- **Jordan approval:** Standing order 2026-10-05.
- **How we judge:** SPY core: checkpoint 12/07, judge 2027-01-04. Promote at that first-Monday rebalance if it leads live equity by >1 pt with no more than 1 pt extra Monday drawdown; kill if it trails by >1.5 pts.

## 2026-11-16, Weekly pass: no live rule changes, two shadow fixes, one new shadow

- **Sleeve:** all (live rules unchanged: equity momentum v4 monthly + MR satellite, crypto v2, Active v9)
- **Trades (rule-following, not rule changes):** Crypto v2 sold AVAX (252d -23% fails the -20% secondary filter), bought LINK to 15% (top eligible alt by 63d), topped up BTC to 50%. ETH held in band. MR satellite in band, no fills. Momentum equity mark-only (next rebalance 12/07).
- **Shadow fixes:** (1) RS-filter shadow now starts from v2's eligible top-2 (252d filter applied) instead of raw 63d ranks, so it compares like with like. (2) Equal-weight 80% shadow had no state file since 11/09; created `state/shadow_eq_weight_80.json` back-filled from 11/09 closes, and `scripts/scoreboard.py` now prices eq_weight_80, kronos, and trend_gate shadows on the Page.
- **New shadow:** BTC 200d trend gate (`sleeves/crypto/state/shadow_trend_gate.json`). When BTC is below its 200-day SMA at the Monday rebalance, hold 40% BTC and 60% cash, no alts. Backtest (`reports/crypto_trend_gate_backtest_2026-11-16.json`): 1y -21.97% (DD -25.34%) vs v2 -28.61% (DD -31.39%); 2y -34.27% vs -38.45%; 3y +14.07% vs +20.05%. Helps in bear tape, costs in bull runs, so shadow only.
- **Infra:** Marvin SSD hung on access this morning; ran on the box mirror. Kronos regime log unreadable, so the Kronos shadow was marked, not resized.
- **Jordan approval:** Standing order 2026-10-05.
- **How we judge:** Trend gate 2026-12-14: promote if it leads v2 by >1.5 pts with no more drawdown; kill if it trails by >1 pt.

## 2026-11-02, Mean-reversion satellite funded at 10% of momentum equity

- **Sleeve:** momentum equity
- **Change:** New sub-book `book: mr_satellite` inside `state/portfolio.json`. Holds the bottom-8 names by 63d return from the weekly screen, equal weight, total target 10% of equity NAV, rebalanced each Monday after the open with a 25% drift band (`scripts/mr_satellite.py`). Momentum names were trimmed pro-rata to 70% of NAV to fund it, so cash stays at or above 20%. `scripts/allocate.py` now ignores satellite positions when applying the rank buffer.
- **Observation:** Backtest 11/02: weekly bottom-8 mean reversion +16.79% 1y (DD -6.53%) vs monthly momentum -0.32% (DD -8.94%) and SPY +11.13%. It led every method for a fifth Monday. Turnover is high (10.8x).
- **Logic:** The 10/12 trial rule said fund up to 10% out of the 11/02 rebalance if it still leads. It does. Capped at 10% so a reversal costs little.
- **Jordan approval:** Standing order 2026-10-05; 10/20 allowance of up to 10% per sleeve for an experimental satellite.
- **Effective:** 2026-11-02 09:31 ET fills (GLD, EEM, IWM, XLI, XLC, AMZN, AVGO, GOOGL).
- **How we judge:** 2026-12-07. Keep if the satellite's return since 11/02 beats the momentum book's and the total equity sleeve drawdown is no worse than 1 pt beyond the momentum-only path; kill if it trails momentum by more than 2 pts.

## 2026-11-02, Equity monthly rebalance and first weekly-shadow judge

- **Sleeve:** momentum equity (rule v4 unchanged)
- **Change:** None to rules. First-Monday rebalance booked: NVDA out (outside top-10 buffer), TSLA in at 8.75% of NAV.
- **Observation:** Since 10/19 the live monthly book returned -1.63% vs the weekly shadow -1.16% (gap -0.47 pts). Monday-to-Monday drawdown live -1.63% vs shadow -1.16% (0.47 pts more).
- **Logic:** Both are inside the revert thresholds (1.5 pts return, 1 pt drawdown). Monthly stays. One checkpoint is noise.
- **How we judge:** Next checkpoint 12/07, then 1/04 and 2/01.

## 2026-11-02, Active equity rotation funding (rule v9)

- **Sleeve:** active equity
- **Change:** `sleeves/active/equity/config/rules.json` rule_version 8 to 9, new `rotation_funding` block (enabled, max_per_day 1, min_strength_margin 0.5). In `run_active.py`, when a qualifying daily entry would be skipped because cash above the 20% floor is below the $1,000 minimum order, the book sells its weakest holding (lowest EMA10/30 strength in ATR units, held at least the 3-day minimum) if the candidate's strength beats it by at least 0.5, then sizes the entry normally. One rotation per day; the pair counts against the 4-fill daily cap.
- **Observation:** From 10/23 to 10/30 Active skipped every equity entry (XLE, XLU, TLT, AAPL, MSFT, XLF, DIA, XLRE, SPY) because only about $57 to $100 sat above the cash floor. With 6 of 8 slots filled the book was frozen.
- **Logic:** A fully invested trend book has to rotate from weak trends into strong ones or it stops being active. Requiring a strength margin and the minimum hold limits churn. Dry run today: XLY out, XLE in.
- **Jordan approval:** Owed fix from the 10/26 review, under standing order 2026-10-05.
- **Effective:** 2026-11-02 3:23 PM ET evaluation.
- **How we judge:** 2026-11-30. Count skipped entries and rotations per week, and compare Active household vs Momentum and the 50/50 baseline. Kill if rotations lose money on net over 4 weeks and Active falls behind the baseline.

## 2026-11-02, Kronos regime-filter shadow for momentum crypto (not booked)

- **Sleeve:** momentum crypto (shadow only, live rule v2 unchanged)
- **Change:** Open-source Kronos-small (NeoQuasar/Kronos-small, tokenizer Kronos-Tokenizer-base) installed on Marvin at `/Volumes/Marvin SSD/Projects/kronos`. `sleeves/crypto/scripts/kronos_regime.py` samples 100 paths per coin for the next 10 days from 400 days of daily bars. A coin is trending if at least 65% of paths agree with the median direction and |median| / IQR is at least 0.5; otherwise choppy. Shadow book `sleeves/crypto/state/shadow_kronos.json`: v2, but an alt keeps its 15% only if trending and up; otherwise the slot goes to BTC. Daily run via Marvin cron at 07:35 ET writing to `kronos/regime_log/` outside the repo; the Monday pass re-sizes the shadow.
- **Observation:** First run 11/02: BTC, ETH, SOL, AVAX choppy with down medians (about -3% to -4% over 10 days); LINK trending down (-9.3%). The shadow starts 80% BTC, 20% cash.
- **Logic:** Alt momentum has lost to BTC in choppy tape (crypto 3m: top-4 -6.85% vs BTC +22.68%). A forward-looking dispersion read may sidestep alt whipsaw better than trailing returns.
- **Jordan approval:** Jordan asked for this shadow test; standing order 2026-10-05.
- **Effective:** Shadow starts 2026-11-02 from the live v2 NAV.
- **How we judge:** 2026-12-07. Promote if it leads live v2 by more than 1.5 pts with no more than 2 pts extra drawdown; kill if it trails by more than 1 pt or the regime label never changes.

## 2026-10-26, Crypto relative-strength filter shadow (not booked)

- **Sleeve:** momentum crypto (shadow only, live rule v2 unchanged)
- **Change:** New shadow book `sleeves/crypto/state/shadow_rs_filter.json` and backtest `scripts/crypto_rs_backtest.py`. Shadow rule: v2, but each top-2 alt slot is filled only if the alt's 63d return beats BTC's 63d return; otherwise that 15% goes to BTC.
- **Observation:** Backtest vs live v2: 1y -27.9% vs -31.5%, 6m +1.7% vs 0.0%, 3m +18.4% vs +9.6%. Drawdown worse on 1y (-42.2% vs -39.8%) and 6m (-23.5% vs -15.2%).
- **Logic:** Better return on every window but a real drawdown cost, and v2 is still on trial vs the old top-4 shadow through 11/09. Today the filter trades nothing (both alts beat BTC), so it runs as a shadow.
- **Jordan approval:** Standing order 2026-10-05 and the 2026-10-20 ask for one new shadow-tested idea each Monday.
- **Effective:** Shadow starts 2026-10-26 from the live book.
- **How we judge:** 2026-11-23. Promote if it leads live v2 by more than 1.5 pts with no more than 2 pts extra drawdown; kill if it trails by more than 1 pt or never diverges.

## 2026-10-20, Active equity moves from 15m EMA to daily-bar signals (rule v8)

- **Sleeve:** active equity only (Active crypto stays rule v7: 60% BTC core, 15m off)
- **Change:** `sleeves/active/equity/config/rules.json` rule_version 6 to 8, `signal_mode: daily`, strategy `equity_daily_ema_trend` (`sleeves/active/strategies/equity_daily_ema_trend.md`). EMA10/EMA30 on daily closes; long when EMA10 > EMA30 and price > EMA30. Evaluated once per day at the 3:23 PM ET refresh only; the 11:23 run marks only. Trend exits need a 3 trading day minimum hold; hard stop at -8% from average cost is always live at evaluation. `max_new_trades_per_day` 8 to 4, now counting all fills (hard stops exempt). Position caps unchanged.
- **Baseline added:** 50/50 SPY+BTC buy-and-hold household from 2026-09-20 at $125k ($62.5k each, no rebalance), series `bh_5050` in `pnl_history.json`, with cards on the dashboard Versus buy-and-hold section.
- **Observation:** The 15m version churned. On 10/19 to 10/20 it bought META and MSFT one afternoon and sold both the next morning for about -$379, and Active has trailed Momentum most of the experiment.
- **Logic:** Fewer, slower decisions with a hold period should cut whipsaw and fees-equivalent slippage while still trading more often than momentum.
- **Jordan approval:** Standing order 2026-10-05 (Paper decides rule changes and updates afterward; Jordan may override), and Jordan asked on 2026-10-20 for Paper to be proactive.
- **Effective:** 2026-10-21 (first evaluation at the 3:23 PM ET refresh). The 10/20 15m fills stand.
- **How we judge:** Compare Active household against Momentum and the 50/50 baseline on 11/02 and 11/30, plus fills per week.

## 2026-10-19, Equity momentum rebalances monthly (first Monday), weekly shadow kept

- **Sleeve:** momentum equity only (crypto stays weekly under rule v2)
- **Change:** `config/rules.json` rule_version 3 to 4. `rebalance.cadence` is now `monthly`, `schedule: first_monday_of_month`, first monthly rebalance 2026-11-02. Signal (63d return, 252d filter), top-10 rank buffer, buy-from-top-8, and all hard caps are unchanged. Non-first Mondays are mark and scorecard only, except a hard-cap breach can still force a trade. Today's AMZN to BRK-B rotation is the last weekly-cadence trade. A weekly shadow book (`state/shadow_weekly.json`) starts from the post-trade book on 2026-10-19 and is re-run each Monday under the old weekly rule, never booked.
- **Observation:** In the 1y walk-forward (`reports/method_backtest_2026-10-19.json`), monthly top 8 returned +4.45% vs +4.51% for the live weekly buffer (a tie), with a shallower drawdown (-7.82% vs -8.64%) and a third less turnover (4.3x vs 6.3x). Over the last 3 months monthly returned +3.35% vs -0.07% for weekly (SPY +3.11%).
- **Logic:** Options were keep weekly, go monthly, switch to weekly mean reversion (+17.04% 1y but 10.8x turnover and a different method), or drop to SPY. Monthly matches the 1y return with less churn and drawdown and leads over 3m. It changes cadence only, so the experiment still tests momentum. Mean reversion stays a shadow until the 11/02 checkpoint.
- **Jordan approval:** Chat 2026-10-05 standing order (Paper decides rule changes from research and updates afterward; Jordan may override).
- **Effective:** 2026-10-19. First monthly rebalance 2026-11-02.
- **How we judge:** Four monthly rebalances (2026-11-02, 12-07, 2027-01-04, 02-01) vs the weekly shadow. Revert to weekly if monthly trails the shadow by more than 1.5 pts or adds more than 1 pt of drawdown.

## 2026-10-19, Crypto sizing script now uses rule v2

- **Sleeve:** momentum crypto (tooling only, no rule change)
- **Change:** Rewrote `scripts/crypto_allocate.py` to size the v2 book: BTC core at `btc_core_pct` (50%), top `satellite_top_n` (2) names from `satellite_pool` by 63d return at `satellite_weight_pct` (15%) each, rest cash with the 20% floor. It now proposes deltas against the current book at live prices (sells first), with bands from `rules.json` (`core_band_pct` 1 pt, `satellite_band_pct` 2 pts, `min_trade_usd` $100), and scales buys down if cash would fall under the floor.
- **Observation:** On 2026-10-19 the old script still proposed the pre-10/12 strength-weighted top-5 book and ignored the BTC core, so the weekly trades had to be sized by hand.
- **Logic:** The sizing tool has to match the live rule or the weekly routine proposes the wrong book. Run on 2026-10-19 it reproduced the hand-sized trades (sell LINK, trim BTC to 50%, buy SOL to 15%, hold AVAX within band).
- **Jordan approval:** Standing order 2026-10-05.
- **Effective:** 2026-10-19.

## 2026-10-19, Active daily entry cap: audit and booking-time re-check

- **Sleeve:** active equity and crypto
- **Change:** `run_active.py` re-reads today's BUY entries from the ledger right before booking and drops any planned BUY beyond `max_new_trades_per_day` (note `entry_skip_daily_cap_recheck:<tickers>`). Reports now show entries and exits after the run separately. Added `sleeves/active/scripts/audit_daily_cap.py`, which lists entries and exits per day and exits nonzero if any day has more entries than the cap.
- **Observation:** The 10/14 (10 fills) and 10/16 (11 fills) summaries were read as cap breaches. The ledger shows 5 entries and 5 exits on 10/14 and 5 entries and 6 exits on 10/16. No day since 9/24 has had more than 8 equity entries or 6 crypto entries. Exits are exempt by design (rule v3, 2026-10-06), so the cap held. The real gap was that the cap was only checked against the ledger at the start of a run, so two overlapping runs (like the 10/9 stale-Marvin run) could each see a free budget.
- **Logic:** Keep the entries-only cap and close the overlap gap with a check at booking time. Report entries and exits separately so the daily summary does not count exits against the cap.
- **Jordan approval:** Standing order 2026-10-05, extended to Active.
- **Effective:** Next market-hours refresh after this commit.


## 2026-10-09, Active crypto 1h trend filter on entries

- **Sleeve:** active crypto only (equity unchanged)
- **Change:** Added `htf_filter: {enabled: true, interval: "1h", ema_fast: 8, ema_slow: 21}` to active crypto `rules.json` (rule_version 6). A new crypto BUY on the 15m EMA signal is allowed only if the 1h EMA8 is above the 1h EMA21, computed on closed 1h bars only (new `htf_trend` in `ema_scan_lib.py`, Freqtrade informative-pair style). Skips log `entry_skip_htf_trend:<ticker>` (or `:no_data` if 1h bars are unavailable, fail closed) and use no daily-cap slot or position slot. Exits (15m trend break / ATR stop / dust) are unchanged.
- **Observation:** 15m crypto signals churned all week. On 10/9 LINK was sold at 9:40 from the overnight buy, then bought and sold again 1:05 to 1:32 and 3:24 to 3:34. BTC round-tripped repeatedly (10/6 sold 10:20, rebought 10:37, sold 11:42; 10/9 bought 10:57, sold 12:41).
- **Logic:** Requiring the higher timeframe trend to agree is a standard way to cut lower-timeframe whipsaw. Replay of the 11 actual Active crypto BUYs from 10/06 to 10/09 against closed 1h bars: the filter would have allowed 5 (realized -$601.49, mostly the 10/6 AVAX entry at -$472.90) and blocked 6 (realized +$13.68). Of the 5 entries closed within 2 hours, it blocks 2 (both 10/9 LINK, -$21.72) and allows 3 (10/6 LINK, 10/6 BTC, 10/9 BTC, -$31.08). It would also have blocked the four 10/8 evening entries, which netted +$35.40. So the replay shows a small improvement on churn, not a big one, and the 13:05 LINK block was marginal (1h EMAs within 0.05%).
- **Jordan approval:** Chat 2026-10-05 standing order for Active (Paper decides rule changes from research and updates afterward; Jordan may override), extended explicitly to Active ("same thing goes for active").
- **Effective:** Next market-hours refresh after this commit on 2026-10-09. No trades booked by this change.
- **How we judge:** At the Monday review, alongside a backtest of a 1h-bar crypto strategy. Keep the filter if it cuts round trips without missing clear trends; replace it if the 1h-bar strategy does better outright.


## 2026-10-08, Active equity skip entries in first 30 minutes after the open

- **Sleeve:** active equity only (crypto unchanged)
- **Change:** Added `position_caps.entry_open_delay_minutes: 30` to active equity `rules.json` (rule_version 6). In `run_active.py`, when that delay is set and the sleeve requires RTH (equity), new BUY entries are blocked from 09:30 ET until 09:30+delay (so before 10:00 ET with delay 30). Skips log `entry_skip_opening_window:delay_<N>m` and use no daily-cap slot and no position slot. Exits (trend break / ATR stop / dust) still run any time during RTH. Crypto keeps delay 0 / unset and is unaffected. Helper: `in_entry_opening_window`.
- **Observation:** On 10/8 Active bought GOOGL and AMZN at the 9:33 refresh and sold both at 9:56 (GOOGL stopped out at -$95.53, AMZN trend break at -$19.35). On 10/6, JPM bought at 9:51 was sold at 10:47.
- **Logic:** 15m EMA signals off the opening bars are noisy (opening auction and gap volatility), and skipping the first 30 minutes is a common intraday filter. Signal, stops, sizing, cooldown, and dust rules are unchanged.
- **Jordan approval:** Chat 2026-10-05 standing order for Active (Paper decides rule changes from research and updates afterward; Jordan may override), extended explicitly to Active ("same thing goes for active").
- **Effective:** Next market-hours refresh after this commit on 2026-10-08. No trades booked by this change.
- **How we judge:** At the Monday review, compare the hit rate of opening-window trades so far vs later entries; drop the rule if it misses clear trends.


## 2026-10-06, Active per-ticker re-entry cooldown (1 hour)

- **Sleeve:** active (equity + crypto)
- **Change:** Added `position_caps.reentry_cooldown_bars: 4` to both active `rules.json` files (rule_version 5). After any SELL of a ticker, `run_active.py` blocks new BUYs of that same ticker for 4 bars of 15m (1 hour). Last exit time comes from ledger SELL fills (new `last_exit_times` in `ema_scan_lib.py`). Skips log `entry_skip_cooldown:<ticker>:<minutes_left>m` and use no cap slot or position slot. Modeled on Freqtrade's CooldownPeriod protection. Exits are not affected.
- **Observation:** On 10/6 Active crypto round-tripped within 20 to 40 minutes three times: AVAX sold at 11.41 and rebought at 11.43; LINK bought 9:51, sold 10:10, rebought 10:37 at 14.02; BTC sold at 86,041.72 at 10:20 and rebought at 86,206.53 at 10:37.
- **Logic:** 15m EMA crosses whipsaw in chop, so the sleeve sells and then buys back the same name a bar or two later at a worse price. A cooldown is the standard Freqtrade protection for this and costs little in real trends, since a genuine trend is still in place an hour later. Signal, stops, sizing, caps, and the dust rules are unchanged.
- **Jordan approval:** Chat 2026-10-05 standing order for Active (Paper decides rule changes from research and updates afterward; Jordan may override), extended explicitly to Active ("same thing goes for active").
- **Effective:** Next market-hours refresh after this commit on 2026-10-06. No trades booked by this change.
- **How we judge:** At the Monday review, compare Active realized P&L and fill count against the prior week. Drop or shorten the cooldown if it causes clearly missed trends.


## 2026-10-06, Active exits uncapped and $1,000 minimum order

- **Sleeve:** active (equity + crypto)
- **Change:** In `sleeves/active/scripts/run_active.py`, exits (EMA trend break, bearish cross, ATR stop) no longer count against `max_new_trades_per_day` and always run even when the cap is hit (equity exits still only during RTH). Only BUY entries count toward the cap (equity 8, crypto 6), via new `count_entries_today` in `ema_scan_lib.py`. Added `position_caps.min_order_usd: 1000` to both active `rules.json` files: any buy under $1,000 notional is skipped with an `entry_skip_below_min_order` note and uses no cap slot or position slot. Added `daily_cap_counts: entries_only` and `exits_exempt_from_daily_cap: true`. Bumped active equity and crypto `rule_version` 2 to 3.
- **Observation:** On 10/5 the equity cap filled with morning churn and then blocked an MSFT exit signal all afternoon. On 10/6 at 9:51 ET the sleeve booked 1-share XLP ($81) and XLU ($41) top-ups that used two cap slots (and two of eight position slots) for almost no exposure.
- **Logic:** Exits are risk control and should never be capped; a spam cap exists to limit new risk, not to trap a position the rules say to close. Dust orders add churn and burn cap slots without meaningful exposure, so a $1,000 floor (about 1% of equity NAV, 4% of crypto NAV) filters them while leaving normal entries untouched. Signal, stops, and sizing caps are unchanged.
- **Jordan approval:** Chat 2026-10-05 standing order for Active (Paper decides rule changes from research and updates afterward; Jordan may override). Jordan extended the same standing order explicitly to Active ("same thing goes for active").
- **Effective:** Next market-hours refresh after this commit on 2026-10-06. No trades booked by this change. Existing 1-share XLP and XLU positions stay until their own exit signals fire.
- **Follow-up (rule_version 4, same day):** Open positions worth less than `min_order_usd` are now dust. Dust does not count toward `max_concurrent_positions` and, with `liquidate_dust_positions: true`, is sold as an uncapped exit on the next run (equity during RTH, crypto any time), logged as `exit_dust_below_min_order:<ticker>`. This frees the two slots held by the 1-share XLP and XLU positions; the next scheduled refresh books those sells.
- **How we judge:** Over the next two weeks, count exits that would have been blocked under the old cap (target: zero blocked) and sub-$1,000 buys (target: zero). Compare Active household vs Momentum on the same marks. Revisit the floor if it skips more than a few otherwise valid entries per week.


## 2026-10-05, Active sleeve live daily EMA paper trading

- **Sleeve:** active (equity + crypto)
- **Change:** Wired `sleeves/active/scripts/run_active.py` to scan 15m bars, apply locked EMA entry/exit rules, and auto-book paper fills into active equity/crypto ledgers. Added `scripts/market_hours_refresh.py` (active then dashboard). Per-day fill caps: equity 8, crypto 6. Updated active rules to rule_version 2 (auto_book under standing order). Momentum books unchanged.
- **Observation:** Jordan clarified Active was supposed to be a daily trading strategy vs weekly momentum. Instead it had only booked Sep 24 opens (META/XLP/XLV + LINK) and been mark-to-market only since. That froze the experiment and made Trade history look empty for Active.
- **Logic:** Scanners already existed but wrote proposals with `executed: false` and never booked. Standing order 2026-10-05 authorizes Paper to decide and book. Wire scanners to book fills on signal, respect cash/caps/stops, and run inside the market-hours refresh path so Active actually turns over across days.
- **Jordan approval:** Chat 2026-10-05 standing order (decide and update) plus explicit clarification that Active must trade daily. Implemented immediately.
- **Effective:** 2026-10-05T10:55:09-04:00. First live scan booked on this date if signals fired.
- **How we judge:** Active trade count and Trade history fills across days; same-window Active household vs Momentum and vs Household B&H. Drop or retune only with research + standing order (or Jordan override).


## 2026-10-05, Buy-and-hold baselines on scorecard and dashboard

- **Sleeve:** household (momentum + active compare)
- **Change:** Added live buy-and-hold baselines from experiment start 2026-09-20: equity SPY 100% invested ($100k), crypto BTC 100% invested ($25k), and household B&H as the stack of those two ($125k). Wired into `reports/pnl_history.json` series (`spy`, `btc`, `household_bh`), the chart **vs B&H** toggle (view-aware: household / equity / crypto), Versus buy-and-hold cards, Current strategy copy, and the Monday method scorecard shadow list. No positions changed.
- **Observation:** Jordan asked whether we should track "just buy the stack and hold" against momentum and the active sleeve. The chart already had a SPY series at $100k 100% invested; it was missing BTC and the stacked household line, and the Monday scorecard SPY-at-80% shadow is a different peer (cash-matched rough analog for the 80% invested book).
- **Logic:** Buy-and-hold is the cleanest zero-skill control. Keep SPY-at-80% as a separate Monday shadow for the backtest/scorecard. Show 100% invested SPY/BTC/household B&H on the live dashboard so Momentum household, Active household, and Household B&H share one chart.
- **Jordan approval:** Chat 2026-10-05 standing order (decide from research and update afterward). Question posed by Jordan; Paper agreed and implemented.
- **Effective:** 2026-10-05T10:39:30-04:00. Series rebuild on each dashboard run. No trades.
- **How we judge:** Compare live Momentum household and Active household to Household B&H (and sleeve-level SPY/BTC B&H) on each mark and each Monday scorecard. Informational only; does not change the live method.


## 2026-10-05, Equity momentum top-10 rank buffer

- **Sleeve:** equity (momentum)
- **Change:** Added `rebalance.rank_buffer` in `config/rules.json` (rule_version 3): keep a holding while it stays in the top 10 on the 63-day screen; fill open slots from the top 8. No positions changed this week.
- **Observation:** Caps were clean (tech mega-cap 29.74%, cash 20.98%, META 14.37%). The screen kept 7 of 8 holdings in its top 8. The only cohort swap wanted was XLV (rank 9, +3.00%) out for QQQ (rank 7, +3.81%), a 0.81 pt gap, at about $29.9k gross turnover (~30% of equity NAV). QQQ also overlaps MSFT, NVDA, AAPL, META, and AMZN already held. Walk-forward 1y: weekly top 8 +3.66% with 9.0x turnover vs top-10 buffer +5.54% with 6.2x; last 3m buffer slightly worse (-3.22% vs -2.71%).
- **Logic:** Options were (1) book the full allocate.py rebalance, (2) hold with no rule change, (3) adopt the top-10 rank buffer and hold this week. Chose (3): standard momentum practice for cutting churn on near-tie ranks, keeps the 63d signal unchanged, and 1y evidence is positive. Crypto deltas were only ~$694 of drift and were skipped. Method stays weekly momentum. Monday scorecard now tracks mean reversion and SPY-at-80% as shadow lines, plus a no-buffer shadow for this judge window.
- **Jordan approval:** Chat 2026-10-05 ~10:16 ET standing order: Paper decides trade and rule changes from research, books what seems best, and updates afterward. Jordan can still override. This week's Monday recommendation is applied under that order.
- **Effective:** Rule locked 2026-10-05T10:18:11-04:00. Positions unchanged (hold both sleeves).
- **How we judge:** Over the next four Mondays, track weekly turnover, equity vs SPY, and a shadow no-buffer book in the scorecard. Drop the buffer if it trails that shadow by more than 1 pt over the window.


## 2026-09-21, Equity tech mega-cap sleeve cap 30%

- **Sleeve:** equity
- **Change:** Added hard cap: combined AAPL + MSFT + NVDA weight max 30% of equity NAV. Tickers listed in `config/rules.json` as `tech_megacap_tickers`.
- **Why:** Reduce single-factor tech concentration while keeping the 63-day momentum signal. Combined weight was about 31% at initiation.
- **Jordan approval:** Chat 2026-09-21: lock rule now; execute trim on weekly pass after approving exact paper trades.
- **Effective:** Rule locked 2026-09-21T08:54:41-04:00. No positions changed yet. First trim awaits Monday weekly proposal + yes.
- **How we judge:** Equity max drawdown and vs-SPY over the next four Monday marks versus the pre-cap book.


## 2026-09-24, Active 15m paper experiment sleeve (parallel)

- **Sleeve:** active (new parallel)
- **Change:** Add active 15m paper experiment with $100,000 US equities + $25,000 crypto under `sleeves/active/` (household $125k). Separate config/state/reports from momentum books.
- **Observation:** Jordan wants apples-to-apples vs weekly momentum household; Freqtrade-style higher activity on 15m bars without switching the momentum method.
- **Logic:** Parallel sleeve, not a method switch on momentum books. Keep root equity and `sleeves/crypto/` untouched. Scaffold cash-only books; no fills until strategy yes.
- **Jordan approval:** Chat 2026-09-24 widget, both universes, 15m, $125k split ($100k+$25k).
- **Effective:** Scaffold only as of 2026-09-24T09:11:09-04:00. No fills until Jordan approves starter strategies.
- **How we judge:** Same-window NAV / P&L / drawdown for active household vs momentum household; equity active vs SPY; crypto active vs BTC.


## 2026-09-24, Active starter strategies locked (equity + crypto 15m EMA trend)

- **Sleeve:** active (equity + crypto)
- **Change:** Lock starter strategies `equity_15m_ema_trend` and `crypto_15m_ema_trend` under `sleeves/active/strategies/`. Params locked: EMA_fast=8, EMA_slow=21, ATR period 14; equity stop 1.5×ATR (RTH only); crypto stop 2×ATR (24/7). Config mirror: `sleeves/active/config/locked_strategies.json`.
- **Observation:** Strategies were scaffold-proposed earlier the same day; Jordan locked both active starters (chat 2026-09-24). Books remain all-cash; no paper fills yet.
- **Logic:** Strategy lock authorizes scanning and writing proposals with `executed: false`. It does **not** authorize booking fills into `sleeves/active/*/state/portfolio.json`. Propose-before-fill governance unchanged: each trade batch still needs Jordan yes. Alternatives considered: (1) lock + auto-fill first signals (rejected, breaks propose-before-fill), (2) lock + first paper signal pass as proposals only (chosen).
- **Jordan approval:** Chat 2026-09-24, lock both active starter strategies. Still no fills until trade-batch yes.
- **Effective:** Strategies locked 2026-09-24T09:13:00-04:00. Positions unchanged (all cash). First proposals may be written the same day for Jordan yes/no.
- **How we judge:** After first approved fill batch (if any), track same-window active vs momentum household NAV/P&L/drawdown; until then, judge process compliance (proposals written, books untouched without yes).


## 2026-10-12: Momentum crypto rule v2, BTC core 50% + top-2 momentum alts

**Observation:** Momentum crypto trailed BTC two Mondays running (-1.55% vs BTC +1.67% since 9/20). The 9/29 SOL-for-BTC swap cost about 6.8 pts. scripts/btc_core_backtest.py: BTC 50% + top-2 beat the top-4 method on 1y (-32.0% vs -44.7%), 6m (+10.8% vs +5.8%) and 3m (+20.6% vs +5.8%) with lower 1y drawdown.

**Logic:** BTC-only exception to the 25% single-name cap: BTC fixed at 50% NAV, rebalanced weekly. 63d momentum top 2 of ETH/SOL/AVAX/LINK at 15% each (today AVAX +69%, LINK +58%), other names max 15%, 20% cash floor unchanged. Booked at live prices: sold all SOL and ETH, trimmed AVAX and LINK, bought 0.14908 BTC. A frozen shadow of the old top-4 book sits in sleeves/crypto/state/portfolio.json (shadow_old_top4). Judge Mondays 10/19, 10/26, 11/2, 11/9; revert if the new book trails the shadow by more than 2 pts.

## 2026-10-12: Active crypto rule v7, core/satellite

**Observation:** The 15m EMA crypto book is -0.98% since 9/24 with many whipsaw round trips; v3 to v6 filters helped only marginally (HTF replay: blocked buys netted +$13.68, allowed buys lost $601.49). Holding BTC beat it.

**Logic:** 60% NAV BTC core bought at live price (0.180075 BTC). Satellite up to 20% on 4h EMA 8/21 with 2.5x ATR stop, 20% cash floor. The 15m crypto scanner is disabled in run_active.py (legacy_15m_entries_enabled=false), so the market-hours refresh no longer trades 15m crypto. The 4h satellite logic is not implemented yet, so satellite_enabled=false and the sleeve holds 60% BTC and 40% cash until it is built.

## 2026-11-09 — Weekly pass (crypto v2 kept; MR satellite rebalance)

**Observation:** Crypto v2 (BTC 50% + top-2 alts) finished its 10/12 to 11/09 trial ahead of the frozen old top-4 shadow by 3.8 pts (-11.38% vs -15.18% on the shared start NAV). Equity is not a first-Monday, so momentum stayed mark-only. The MR satellite rotated out XLC and AMZN (no longer bottom-8) into QQQ and NVDA. Method backtest still shows equal-weight 80% monthly (+9.70% 1y) far ahead of monthly momentum (-0.16% 1y).

**Logic:** Standing trial rule said keep v2 unless it trailed old top-4 by more than 2 pts; it led, so v2 stays and the old top-4 control is retired. Booked the MR weekly rebalance and the crypto v2 weekly rotation (SOL out, ETH in) at live 1m prices under the 10/05 standing order. Started an equal-weight-80% equity shadow (decide 12/07) rather than changing the live book mid-month. Active equity left untouched outside the 3 to 4 PM ET entry window.

**How to judge:** Crypto v2 is closed (won). RS filter decides 11/23. Weekly-vs-monthly, MR satellite, Kronos, and the new equal-weight shadow decide 12/07. Active v9 decides 11/30.



## 2026-11-30: Weekly pass (Active v9 kept; Kronos re-run; gate + Kronos shadow)

**Observation:** Active v9 rotation funding hit its judge date. Two rotations in four weeks (AMZN to XLRE, XLB to XLU). Rotation sells realized +$770.89, the bought legs gave back about $542, so the pairs net about +$229. Active equity is -1.74% vs SPY -4.62% since its start, and Active household is $13,059 ahead of the 50/50 baseline. The Kronos cron on Marvin has written no regime log since 11/09; a manual run at 08:53 ET worked (BTC, ETH, SOL, AVAX tight and up; LINK choppy down). BTC is 17.1% below its 200d SMA.

**Logic:** v9 kill rule (net loss AND behind baseline) is not met on either leg, so v9 stays as a permanent Active rule. Crypto v2 weekly rebalance booked under the 10/05 standing order: BUY 0.006478 BTC @ $59,290.79 ($384.09) to restore the 50% core; LINK held in band; ETH, SOL, AVAX still fail the 252d filter so the second alt slot stays cash. MR satellite: bottom 8 unchanged and all inside the 25% band, no fills. Momentum equity mark-only (rule v4, next rebalance 12/07). Kronos shadow resized from the new log (65% BTC, 35% cash). New shadow started: BTC trend gate plus Kronos BTC override (50% BTC instead of 40% when Kronos BTC paths are tight and up).

**How to judge:** Gate + Kronos shadow judged 2026-12-28 against the plain trend gate (promote if it leads by >1 pt with no more than 1 pt extra drawdown; kill if it trails by >1 pt or the Kronos label is missing on 2 Mondays). Weekly shadow, MR satellite, equal-weight 80%, and Kronos judge 12/07. Trend gate 12/14. SPY core checkpoint 12/07, judge 2027-01-04.


## 2026-12-07: Weekly pass (first-Monday rebalance, BTC accumulation tranche 1, three trials closed)

**Observation:** BTC fell about 21% in a week ($59,291 on 11/30 to about $46,650), now 34.6% below its 200d SMA. Equity screen: MSFT (rank 23), XLE (11) and XLK (27) fell out of the top 10. Monthly vs weekly judge at the same 09:32 prices: live -4.59% vs weekly shadow -3.15% (gap -1.44 pts, line -1.5; drawdown +0.37 pts, line 1). Kronos regime shadow trails v2 by 1.92 pts; gate + Kronos trails the plain gate by 2.2 pts; equal-weight 80% is flat to live (+0.02 pts). SPY core leads live equity by 1.24 pts at its checkpoint. VQ satellite leads the momentum core by 1.39 pts. The Kronos cron is still silent; ran it by hand at 08:54 ET.

**Logic:** Equity v4 monthly rebalance booked after the open: sold MSFT, XLE, XLK (realized $-1,981.86); bought XLP 91, XLY 72, XLU 191 at 8.75% NAV each. Cash 20.5%. Monthly cadence kept (inside the line by 0.06 pts). Crypto v2: BUY 0.015663 BTC ($730.63) toward the 50% core; LINK held; other alts fail the 252d filter. BTC accumulation satellite built (decided 12/04): tranche 1 BUY 0.061882 BTC @ $46,646.72 ($2,886.59) funded by transfer from Active equity cash; Active equity min_cash_pct 0.20 to 0.1755. Killed Kronos regime and gate + Kronos (both past kill lines; Kronos labels look like artifacts). Dropped equal-weight 80% (no edge in 4 weeks).

**How to judge:** BTC accumulation vs cash on 2027-03-01. Trend gate 12/14 (already past its promote bar). VQ checkpoint 12/14, judge 12/28. SPY core and monthly vs weekly 2027-01-04.

## 2026-12-14 weekly pass

- Momentum crypto rule v3: BTC 200d trend gate promoted from shadow at its judge date (gap +5.77 pts vs v2, smaller drawdown). Below the 200d SMA the sleeve holds 40% BTC and 60% cash with no alts. scripts/crypto_allocate.py applies it from sleeves/crypto/config/rules.json trend_gate. Booked: sold 0.035536 BTC and all LINK. Plain v2 shadow started as the control, judge 2027-01-11 (revert if v3 trails by >2 pts).
- BTC accumulation tranche 2 booked in Active ($2,886.55). Active equity min_cash_pct 0.1755 to 0.1492.
- No equity trades (not a first Monday). Weekly shadow now past the revert line (-1.71 pts, +1.71 pts drawdown); judged at 01/04 per config/rules.json.

## 2026-12-21 weekly pass

- No equity trades (not a first Monday); equity marked only. Active equity untouched by the pass (BRK-B entry on 12/18 stands).
- Crypto v3 weekly top-up: BUY 0.003572 BTC ($160.97) to hold the 40% gate target; BTC 34.4% below its 200d SMA so no alts. v3 trails the plain v2 shadow by 0.49 pts (revert line 2, judge 1/11).
- BTC accumulation tranche 3 booked in Active: BUY 0.064056 BTC at $45,063.06 ($2,886.56). Active equity min_cash_pct 0.1492 to 0.1219. Extra tranche not triggered (no daily close below $40,000).
- Proposal (watching, not booked). Observation: live monthly trails the weekly shadow by 0.71 pts, and Monday drawdown is 1.71 pts worse than the shadow, past the 1 pt line; the VQ satellite trails the core by 2.12 pts, inside the 3 pt kill line. Logic: monthly rebalancing is carrying a drawdown cost in a falling tape, but one more weekly sample is noise at 4 rebalances. How to judge: at the 1/04 first-Monday judge, switch live to weekly if live still trails by more than 1.5 pts or adds more than 1 pt drawdown; VQ kill test 12/28.

## 2026-12-28 weekly pass

- VQ satellite KILLED at its judge. 09:31 ET mark: satellite -2.85% on cost vs Momentum core +0.37% since 11/30 (gap -3.22 pts, kill line 3). Sold all 15 names at 09:32 ET live prices: proceeds $9,467.00 on cost $9,752.48, realized -$285.48. config/rules.json vq_satellite disabled. Cash (29.8% of the sleeve) waits for the 2027-01-04 first-Monday rebalance.
- VQ top-20 80% shadow DROPPED at its judge: trailed live equity by 1.39 pts (bars +2 / -2). No edge, and the live version just lost.
- Crypto v3: BTC still 28.8% below its 200d SMA, gate on. Trimmed 0.006062 BTC ($294.48, realized -$172.52) back to the 40% target. v3 trails the plain v2 shadow by 0.82 pts (revert line 2, judge 1/11).
- BTC accumulation tranche 4 (last scheduled) booked in Active: BUY 0.059404 BTC at $48,592.26 ($2,886.57). Lot 0.24679 BTC on cost $11,546.30. Active equity min_cash_pct 0.1219 to 0.0935. Extra tranche still armed (no daily close below $40,000).
- No other equity trades (not a first Monday). Weekly shadow gap -0.40 pts (line 1.5), Monday drawdown still 1.71 pts worse (line 1); judged 1/04.
- Proposal (watching). Observation: with the satellite gone, Momentum equity holds about 30% cash for one week, and the 1/04 rebalance has three live questions (monthly vs weekly, SPY-core, where the freed 10% goes). Logic: fold the freed 10% back into the momentum core at 1/04 (80% invested, no new equity satellite) unless SPY-core is promoted, in which case it goes to the SPY slice. A new satellite only starts with a funded test and a judge date. How to judge: on 1/04, compare live vs weekly shadow and SPY-core per their rules; then track the 80% core against the SPY-core shadow to 2027-02-01.
