# Decisions log

Mid-run choices, one line each, with the reason.

## Exit-rule test (2026-11-05, branch `research/exit-rule-test`)
- Base book = equal-weight, monthly, all local current-S&P names (user choice at intake): the legacy BL backtest covers only ~8 rebalances and needs live yfinance.
- Window ends 2026-06-05 (user choice): refreshing the price store would change raw data.
- Sector ETF = best-fit by t−1 correlation (user choice): no point-in-time sector labels exist.
- Intercept excluded from the expected return: an estimated alpha over 252 days is mostly noise and would leak into the residual.
- 21-day per-stock cooldown in the event study only: stops one episode from counting many times; the portfolio rules still act on every shock.
- Portfolio cause rule uses 8-K days {t−1, t} only, event study uses ±1: an 8-K on t+1 is not known at the close of t.
- Size proxy = 63-day mean dollar volume: point-in-time from local data; market cap needs share counts that are not on the price basis for every name.
- Rule D funding = cash first, then pro-rata sales of other holdings: equal-weight books hold no spare cash, so without funding D would equal C.
- 10 tickers have no EDGAR CIK match (AVB, BK, CTRA, EA, EQR, HOLX, MER, PSKY, SHLD, WBD): they stay in the book; their shocks count as 'other'. Reversible: a later CIK fix re-runs with the same locked settings.
- A rule signal whose next open is a rebalance day is dropped: the rebalance trades the same name at the same open, so the exit would be undone at once.
- Review #1 (Ask-user, not changed): names whose EDGAR CIK changed (e.g. BLK, LIN, DIS, CI, AVGO, DD; XOM has no 2.02 filings) lack early 8-Ks, so their earnings shocks count as 'other' in those years (~3% of name-years). Kept as a stated limit; a fix needs predecessor CIKs.
- Review #6 (no-op): events and the IS/OOS cut start at the first rebalance (2016-02-01), not at the first valid z (2016-01): one study window for both the event study and the portfolios.
- Review #2/#4/#5/#7 fixed before publication: same-day rule-D adds are funded together and buys net of cost never exceed target; exits keep the real signal day; OOS turnover/costs/exits start at the first OOS day; size window needs a full 63 days. The first run (exit-eval-20261105_230008.json) predates these fixes and is superseded.

## Exit-rule test 2b (2026-11-05, branch `research/exit-rule-test-2b`)
- PR #31 (Phase 2) was not merged at approval, so 2b is built on a branch from `research/exit-rule-test` and its draft PR is stacked on that branch; it retargets `main` after #31 merges. Reversible.
- Spec defaults approved by the user: one initial buy at 2016-02-01 for all timings; 5-part decomposition (selection, exposure, drift, costs, compounding); DTB3 discount basis ACT/360 at t−1; entry resets only at rebalances; P2 SPY sleeve funds D top-ups first; residual post-exit window starts at the signal close.
- DTB3 range contract is [-1, 20] %, not the spec's [0, 20]: FRED shows real negative 3-month bill yields (2015-09/10 down to -0.02 %, 2020-03-25/26 down to -0.05 %). Values are used as published.
- First 2b development run (exit-eval-2b-20261105_233410.json) had a rebalance-day bug in the 5 non-primary timings (Feb/Aug picked 2016-02-02); caught by a new unit test before any review or publication; file deleted; not a published result.
- 2b same-day order under P1: sale proceeds pay for D top-ups first, then the rest is reinvested pro-rata (avoids a sell-then-buy round trip on the same open). Review #6.
- 2b: a name held but not eligible at a rebalance (no open or no prior close) keeps entry = NaN, so B cannot stop it until it is eligible again. Rare; no change. Review #7.
- 2b review #1 (Ask-user, not changed): coarse-cluster CIs keep the locked mean ± 1.96·SE; with 6 (OOS half-year) to 41 clusters this is too narrow. The report adds a supplementary t(G−1) CI.

## 2026-11-08 C1 pre-registration (spec 2026-11-08-c1-announcement-pead-design.md)
- Multi-8-K quarters: keep the LATEST matching Item 2.02 8-K, not the earliest. Reason: the reviewer found 1,063/20,544 periods with 2+ matches (median gap 15 days); the earlier one is usually a preannouncement without full net income. Latest is conservative (preannouncement information is already in price). Reversible before approval.
- SUE entry at close d+1 (one close after the reaction day), EAR at d+2. Reason: no fill at a price the trader could not get; matches the #5 lag pattern.
- New `c1-eval` subcommand instead of a `pead-eval` flag. Reason: keeps study #5 byte-identical and reproducible.
- Reviewer findings 1, 3-11 applied as wording fixes inside the four user decisions (first-filing rule kept, real-time forward-test limits, verdict = INCONCLUSIVE per verdict.py, universe/window/denominator definitions, extra tests).

## 2026-11-08 C1 final review triage (after the locked run; verdict not affected)
- Doc fixes: the EAR "filing-window effect" claim replaced by "cause not identified"; "earlier clock" replaced by measured counts (8-K entry earlier 53%, same close 38%, later 8%; filing >= 2 days after d for 46%); H=20 "3x cost" claim removed (not in artifact).
- Spec §6 late-clock counts (pre-open release accepted >= 16:00; 10-Q accepted before an after-close 8-K) were NOT made: the caches have no press-release time and no 10-Q acceptance time. Stated in the results doc.
- Filing-clock EAR diagnostic has a one-close look-ahead for 1,701 events (filing the day before d). Footnoted only; the code is not changed after the locked run, so code and artifact stay in agreement. Gated EAR-a is not affected.
- excluded_days counts SPY calendar days since 1993; the min-leg exclusion count and events/day were not reported separately. Noted in the results doc; not re-run.
- Spec §10 names tests/test_readme_commands.py; this repo's README command test is tests/test_cli_help.py (c1-eval --help test added there). Documentation-only mismatch; spec text not changed.
- Added a DATA NO-GO stop (run raises before returns; --probe exits 4) and tests for the stop, the 2015-02-01 window cut, and the INCONCLUSIVE path. The fork passed (97.0%), so the locked run is unaffected.

## 2026-11-25 DCA RSI(2) timing pre-registration (spec 2026-11-25-dca-rsi2-timing-design.md)
- User intake: repo layout (src/research + main.py dca-eval), new store data/historical/dca/prices/ (ts store untouched), a pre-registered gate (90% CI lower bound of the annualised gain > 0 vs both B and C), 12-month circular block bootstrap.
- Annualised gain = (1 + G)^(1/T) - 1 with T the money-weighted mean holding time: it can be bootstrapped from the monthly advantages (IRR cannot), and IRR is reported as a descriptive check.
- Months: complete calendar months only (1993-02 to the month before the newest bar), so A, B and C buy in the same months.
- DCA: QPM has no Hypothesis dependency; the no-look-ahead test uses 30 seeded (seed, cut) cases instead of adding a dependency.
- DCA: first study month = the month after the month of the first bar (1993-01-29 -> 1993-02), the same as the spec text for this data and safe for any start.
- 2026-11-25 DCA locked run (dca-eval-20261125_200153.json, lost after the merge; the results doc is the record): FAIL. A vs B g +0.003%/yr (90% CI -0.012..+0.011); A vs C g +0.030%/yr (CI +0.013..+0.040). Data fetched 19:01 UTC, partial 2026-11-25 bar dropped by the session rule.
- DCA review (11 findings, none changes FAIL): auto-fix: download tool refuses to overwrite without --force (1; a reviewer --help run had replaced the store, re-checked in memory: same verdict, see the results doc); INCONCLUSIVE path before the bootstrap + exit-3 test (6); tests for raw-vs-adjusted and one shared bootstrap draw (7); results doc notes on the bootstrap centring (2), share-weighted T (4), same-close signal (5), "first-day DCA" wording (8), hypotheses marked (9). No-op: sign of g follows G (3), first-month rule already logged (11). Ask-user: add the DCA FAIL to the README/CLAUDE edge tables (10). The user approved it on 2026-11-25: study #7 in both tables ("seven negatives"); the user then approved changing the old "five" counts in the README intro and CLAUDE.md to "seven".

## 2026-11-26 cli-exit-abort

- Problem: on the GitHub Linux runner, a `main.py` process that read parquet with `pandas.read_parquet` sometimes aborted after all Python code was done (SIGABRT, "terminate called without an active exception"; faulthandler: main thread only, no Python frame). The exit code became -6, so exit 3 (INCONCLUSIVE) or exit 0 read as a crash. First seen in `test_too_few_months_is_inconclusive_and_exits_3` (run 45703945623).
- CI probe (temporary test, removed before merge): without the fix 18 of 1,080 parquet-reading runs aborted (about 1.7 %): `dca-eval` 8/360, `pd.read_parquet` + `sys.exit(3)` 4/360, the same with `pyarrow.fs.finalize_s3()` 5/160, `OMP_NUM_THREADS=1` 1/200. `pq.read_table` alone 0/160 and `import main; sys.exit(3)` 0/200. Not reproduced in 230 local Linux container runs.
- Fix: `src/cli_exit.run_and_exit` runs `main()`, maps `SystemExit` with the Python rules, prints the traceback of an uncaught `Exception` (exit 1), runs the atexit handlers (logging, the yfinance cache), flushes stdout and stderr, then calls `os._exit`. Only the native teardown is skipped. KeyboardInterrupt is not caught. With the fix: `dca-eval` 0/300 and `read_parquet` + `run_and_exit` 0/200 (control 1/200 in the same run).
- Main alternative: replace `pd.read_parquet` in the stores with `pq.read_table(...).to_pandas()`. Not chosen: it fixes one call path only, and the trigger inside pandas is not known. Root cause in the native library: not found; upstream report not filed.

## 2026-11-30 runtime-checks-not-assert
- Choice: every runtime check in production code that used `assert` becomes
  `if not <condition>: raise ValueError("<what failed>")`, with the same condition and message.
  Tests that expected `AssertionError` now expect `ValueError` (user-approved on 2026-11-30).
- Reason: `python -O` removes `assert` statements, so these checks would silently stop running.
  Found in the cross-repo audit of 2026-11-30 (`~/Python/AUDIT.md`).
- Scope note: the 2 asserts in `tools/download_div_universe.py:64` and
  `tools/download_ts_universe.py:30` stay. They are one-off download scripts, not production code,
  and the global rule allows `assert` in development scripts.

## 2026-12-16 results-page
- Choice: a static page, `docs/index.html`, built from committed artifacts. The user chose it over
  Streamlit: it opens at once, and a free Streamlit app sleeps after 12 hours without visits.
- `docs/research/locked-artifacts/` holds unchanged copies of the JSON files of studies 1, 4 and 6.
  They were only in `data/research/`, which is not in git. The study 7 file was lost that way.
- The momentum interval is −0.0355 to +0.0369. The power document
  (2026-09-26-harness-power-and-positive-controls) shows −0.0336 to +0.0350, because it used the
  rounded t of 0.04. The verdict does not change. That document is not edited.
- The build stops if an artifact has a verdict other than FAIL, because the page text says that none passed.
- Publishing: GitHub Pages from `main`, folder `/docs`, after the merge. No CI change.
- Review triage (independent reviewer, 13 findings). Auto-fix: page text on rule timing, other tests,
  data errors, borrow cost and single-test intervals; power for studies 1 and 4; the near-zero EAR
  bound; verdict and NaN checks; tap tooltip; slider announcement; 4 tests; README link. No-op: the
  chart rows stay keyboard stops, because the row tooltip holds values that the table does not have.
- Ask-user, resolved 2026-12-16 (the user approved the README correction): README lines 19-20 and 73 said that every study was locked in a committed spec before any
  result. Git shows this for studies 4-7 only. Studies 1-2 have the same commit time for spec and
  result, and study 3 has both in commit df58df5.

## 2026-12-16 low-volatility claim #8 (spec 2026-12-16-low-volatility-claim-design.md)
- Three gated tests (raw rank IC, beta-hedged rank IC, 10-stock portfolio), k = 3. Reason: raw return alone is not fair to low-beta stocks, and the portfolio alone gains from survivorship.
- Own panel builder in `lowvol_eval.py`, not `signal_panel.build_panel`. Reason: `forward_return` uses `DateOffset(months=1)`, so a window that starts on a short month-end stops early (2016-02-29 -> 2016-03-29). Studies 1-3 are not changed here.
- `results.evaluate_factor` gets optional `col` and `expected_sign`. The factor is not added to the `signal-eval` list, because that panel has no such column.
- Review before the run (11 findings). Auto-fix: stricter mean-spread condition for X1/X2 (1), beta-error text and spread alpha (2), runner wiring tests (3), artifact content (4), save before print (5), power and error-limit text (6, 7), extra fields (8), raw date check (9), P verdict in the no-effect test (10), locked-artifacts folder (11). Spec changes are in Amendment 1, committed before the run. The reviewer's four code mutations now fail the tests.
- Locked run: FAIL on X1, X2 and P (lowvol-eval-20261216_120249.json, committed). The JSON and the panel file are also in `data/research/` of the main checkout, so the worktree can be removed.
- Results page: study 8 added (3 rows) after PR 46 merged. The counts, axis limits and text checks in `tests/test_results_page.py` changed for the new rows; the expected values of studies 1-7 did not change.

## 2026-12-16 share-date-tolerance
- Choice: `valid_dates_mask` keeps a SEC share count if its filing is at most 31 days before its
  `period_end`. All other facts keep the rule of PR 43: no filing before `period_end`.
- Reason: in the FY cache 24 share counts match the PR 43 rule. 22 have a gap of 1 to 19 days, mostly
  a cover-page date rounded to the month end. The other two (ADBE 144 days, CL 309 days) are date
  errors. The quarterly cache has no such rows.
- It adds no look-ahead: a value is visible from its filing date, not from its `period_end`.
- Effect: none on the stored caches or the published results. It applies at the next cache build.
- Review triage (independent reviewer, 6 findings). Auto-fix: the tolerance is for `shares` only, the
  cache date in a comment, tests for both fetch paths and the prepared path. No-op: a split between
  the filing and the rounded date would be missed (no case in the cache); a mix of timezone-aware and
  naive dates raises, as before.
- Ask-user: the prompt in `.github/workflows/self-harden.yml` still calls a filing before its
  `period_end` impossible, so the weekly job can propose the strict rule again.

## 2026-12-16 forward-return-month-end (spec 2026-12-16-forward-return-month-end-design.md)
- Fix: a holding window that starts on a calendar month-end ends with `MonthEnd(n)`; other dates keep `DateOffset`. Main alternative: pass the next observation date as the end. Not chosen: it needs a new parameter and is wrong when the horizon is not the spacing.
- Study #1 was run with `--t-gate 2.0`. Reason: the gate was fixed at 2.0 in June, and the default is now 1.96 for one factor.
- "Before" is the canonical number until today (2026-09-26 errata for #2 and #3). The old code gave the published numbers again with no difference, so the baseline files are not committed.
- Not run again: the thin yfinance rows of study #1, and the isolation and power-simulation tables of the split-basis errata. They are not verdicts.
- Results page: studies 1 to 3 read the new JSON files and link to the new errata document. Momentum now has a power block (18%), so the published 20% is removed from `PUBLISHED_POWER`. Two page counts changed (7 of 14 spreads are above zero before costs, 3 after), because asset growth moved from just below zero to just above zero. The file of study 1 in `locked-artifacts/` stays as the original record.
- Test edits in `tests/test_results_page.py`: expected values of studies 1 to 3, the two counts, the 46% power limit, and the momentum power label. The task asked for this update.
- Review (independent, 10 findings, no verdict change; the reviewer repeated all six runs with no difference). Auto-fix: pass rule and links in the errata document (1), study #2 values in the study #1 note (2), HOLX and CTRA end dates (3), calendar month-end in the docstring (5), `pd.Timestamp(as_of)` and a test (6), note in the power document (7), store requirement (8), two-day windows (9), baseline commit (10). No-op: prices that stop inside a window give a shorter return with no warning (3, 4); this is old behavior and the same in the original runs.
