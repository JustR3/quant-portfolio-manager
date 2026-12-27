# Handoff log

One line per checkpoint. Newest at the bottom.

- task 1: fixed two silent-corruption gaps in `src/pipeline/sec_fundamentals.py` /
  `sec_quarterly.py` found while designing the self-harden CI job — NaN/inf `shares` slipped past
  `compute_pit_factors`'s `market_cap <= 0` guard (both the pandas and numpy-fast-path
  `pit_factors_from_facts`/`pit_factors_from_prepared`), and `fetch_facts`/
  `fetch_facts_quarterly` cached non-finite fact values (`.notna()` doesn't catch inf). Added
  regression tests for all four shares cases (nan/inf/zero/negative) on both code paths and for
  the non-finite-value filter on both fetch functions. 240/240 tests pass, ruff clean.
- task 2: added `tests/fixtures/synthetic_store.py` — a deterministic, offline, schema-correct
  fake `data/historical/` tree (6 cross-sectional tickers' prices + SEC FY/quarterly
  fundamentals, 10-ETF + VIX-family/^IRX TS store) for CI dry-runs, since the real one is
  entirely gitignored. Verified manually (not just unit-tested) that `signal-eval`, `ts-eval`,
  `pead-eval`, and `tools/verify_price_store.py --spot 0` all run for real against it with exit
  0 and a non-degenerate JSON/table (exact flags recorded in the self-harden workflow, task 4).
  245/245 tests pass, ruff clean.
- task 3: added `src/pipeline/external/freshness.py` (`stale_data_warning`, frozen-date tested)
  since no live feed (Shiller CAPE, FRED, French, Damodaran) had a staleness check anywhere,
  despite the global CLAUDE.md "Data Freshness" rule. Wired into `shiller.get_shiller_data` as a
  warning only (CAPE already has `FALLBACK_CAPE`) on both the cache-hit and fresh-fetch paths.
  253/253 tests pass, ruff clean.
- task 4: added `.github/workflows/self-harden.yml` — monthly adversarial-QA CI job (1st,
  05:00 UTC; no other scheduled workflow in this repo to avoid colliding with, and the repo is
  PARKED). Fuzzes the two SEC-facts invariants from tasks 1/3, dry-runs
  signal-eval/ts-eval/pead-eval/verify_price_store.py against the synthetic fixture with the
  exact flags validated manually, checks FRED/French/Damodaran for a staleness gap, independent
  pytest+ruff gate before PR, `id-token: write`. YAML parses clean. **Found mid-task: `.gitignore`
  had a blanket `/.github` rule (Jan 2026, commit 61ed774) that silently blocked the whole
  `.github/` directory from ever being tracked — the workflow file would never have actually
  reached GitHub. Asked the user; narrowed the rule to just `/.github/copilot-instructions.md`
  (the one file it was actually meant to keep local), preserving that original intent while
  letting the workflow be tracked.** **Cannot run for real yet — `CLAUDE_CODE_OAUTH_TOKEN` is not
  set as a repo secret** (confirmed via `gh secret list`); the user needs to run `claude
  setup-token` + `gh secret set` themselves. 253/253 tests pass, ruff clean.
- task 5: adversarial-review subagent (spec + diff only, fresh worktree, no implementation
  memory) found 5 real issues, all fixed: (1) `stale_data_warning` crashed (`TypeError`) on a
  tz-aware vs tz-naive timestamp mismatch — normalized both to naive UTC before comparing; (2)
  it also crashed (`DateParseError`) on an unparseable date despite its own "never raises"
  docstring — now caught and reported as a warning; (3) `shiller.py`'s live-download path for
  `_warn_if_stale` had zero test coverage (only the cache-hit branch was tested) — added a test
  that actually exercises it; (4) `np.isfinite` on a mixed-dtype (non-numeric) `numeric_value`
  column crashed instead of dropping the bad row in both `fetch_facts` and
  `fetch_facts_quarterly` — fixed with `pd.to_numeric(..., errors="coerce")` before the
  finiteness check; (5) the self-harden.yml prompt's directory-setup wording for the CLI dry-run
  was ambiguous, and the wrong-but-plausible reading silently produces a clean exit code with an
  empty/degenerate JSON — rewrote it as an exact, copy-pasteable script and added an explicit
  "open the JSON and check N obs/events > 0" bar so a wrong-directory run can't pass as a
  legitimate small-universe result. 259/259 tests pass, ruff clean.
- fix (branch `fix-cli-prog-name`, off `main`): `main.py`'s `--help` output and its runtime hints
  (no-args screen, `portfolio list`'s "Create one with"/"Validate with" lines) all told users to
  run `qpm ...`, but nothing in this repo's setup installs a `qpm` binary — the only command that
  runs here is `uv run ./main.py ...` (what README.md already documents everywhere else). Root
  cause: argparse's `prog="qpm"` plus 8 hardcoded `"qpm ..."` literals. Fixed by introducing one
  `PROG = "uv run ./main.py"` constant and using it everywhere the CLI prints its own invocation.
  Added `tests/test_cli_help.py` (13 tests): runs the real CLI as a subprocess and asserts no
  `--help` screen (all 7 subcommands + top-level) or runtime hint contains `qpm`, and that every
  example line in the epilog is runnable. A fresh adversarial-review subagent (spec + diff only)
  found the first version of that test file only checked 3 of 7 subcommands' `--help` and never
  exercised the two `portfolio list` runtime hints — both fixed by parametrizing over every
  subcommand and adding two isolated-`tmp_path` tests for the no-snapshots/has-snapshots hint
  paths. 285/285 tests pass, ruff clean.
- docs: same `qpm`-doesn't-exist bug also lived in 5 doc files' actionable "run this" instructions
  — `docs/MINIMUM_SHARPE_CONSTRAINT.md`'s troubleshooting step 2, and the `**Run:**`/`Run` lines in
  `docs/research/2026-06-10-{pead-event-drift,ts-timing-study}-results.md` and
  `docs/superpowers/specs/2026-06-10-{pead-event-drift,ts-timing-study}-design.md`. Fixed all five
  to `uv run ./main.py ...`. Deliberately left untouched: plain narrative mentions of `qpm` in
  CLAUDE.md / other research write-ups (describe past events, not instructions to run), and two
  literal git commit-message quotes in `docs/superpowers/plans/2026-06-10-*.md` (verified against
  `git log`: commits `17bc9b0`, `c62c251` really were titled that) — rewriting either would
  misrepresent the historical record rather than fix a bug. 285/285 tests pass, ruff clean
  (note: the F401 in `tools/build_sec_q_cache.py` flagged here was fixed separately on `main` via
  PR #5 before this branch merged forward).
- task 1: added a short "Process rules" section to the top of `CLAUDE.md` stating this repo
  follows the global `~/.claude/CLAUDE.md` rules as-is with no overrides (unlike some sibling
  repos), and naming the two newest global rules most relevant to this repo's own recent work —
  confirm GitHub token write-scope before any push, and update docs + add a regression test in
  the same PR as the code change (`tests/test_cli_help.py` cited as the existing example). No
  other section touched. 285/285 tests pass, ruff clean.
- task 2: added `.github/workflows/doc-drift.yml` — monthly doc/example-drift check, modeled on
  the "Dynamic DCA" repo's already-fixed reference file. `schedule` + `workflow_dispatch` only,
  deliberately no `pull_request` trigger (same GitHub bot-PR `action_required` bug that file's
  own comments document). Cron `0 6 1 * *` — same cadence family as this repo's `self-harden.yml`
  (1st of month), offset one hour so the two scheduled jobs don't start at the same minute.
  `permissions:` block copied verbatim from the already-approved `self-harden.yml` baseline
  (`contents: write`, `pull-requests: write`, `issues: read`, `id-token: write`) — nothing
  broader requested. Markdown/doc hygiene only: does not run backtests, optimization, or any
  live/refresh cycle, and never touches `data/historical/`, `data/research/`, or
  `data/backtests/`, honoring the repo's PARKED/deferred-automation decision. 285/285 tests
  pass, ruff clean, YAML parses.
- task 0 (diag-1): added `tools/download_div_universe.py` (11 yfinance tickers + 2 FRED rate series into gitignored `data/historical/div/`, fail-fast on missing FRED_API_KEY, availability probe). Ran it for real: all first dates match the spec probe, RYMFX 2017-04-21 bad print round-trips through the identity guard. 285/285 tests pass, ruff clean.
- task 1 (diag-1): added `src/research/div_data.py` (spike detector + pre-registered adjudication list, freshness/coverage asserts, one-month-lagged risk-free, CHF conversion, weekly resample, loaders) with 22 adversarial tests. Real-data spike scan flagged only RYMFX 2017-04-21, as pre-registered. 307/307 tests pass, ruff clean.
- task 2 (diag-1): added `src/research/div_eval.py` (correlation-eigenvalue N_eff + null benchmark, static-weight-only simulator with build/rebalance costs, Sharpe, paired stationary bootstrap, drawdown, yearly turnover) with 27 adversarial tests. Full-size bootstrap (10k x 964) runs in 0.3 s, ~580 MB peak. 334/334 tests pass, ruff clean.
- task 3 (diag-1): added `src/research/div_results.py` (locked G1/G2/G3 gate with FAIL (degenerate) and UN-GATED DIAGNOSTIC verdicts, `DivEvalResult` render + strict-JSON artifact) with 14 tests. 348/348 tests pass, ruff clean.
- task 4 (diag-1): added `src/research/div_command.py` (pinned window/weights/stress windows, gated-vs-ungated stamping, freshness/coverage/spike halts, diagnostics each guarded), `main.py div-eval` subcommand (exit 2 on FAIL (degenerate), artifact written for every outcome), `tests/_div_synth.py`, 7 pipeline tests, and `div-eval` in the CLI-help regression list. Verified on a synthetic store only: strict JSON, no diagnostic errors. div-eval was NOT run on real data. 356/356 tests pass, ruff clean.
- task 1 (branch `claude/hygiene-format-offline-tests`): one-shot `ruff format` of the whole repo
  (98 files, formatting only) in its own commit, plus `ruff format --check .` added to
  `.github/workflows/test.yml`. pytest before/after format identical: 347 passed, 4 skipped,
  7 deselected.
- task 2: offline guard in `tests/conftest.py` (autouse; blocks AF_INET/AF_INET6 `connect`/
  `connect_ex` and `curl_cffi.Curl.perform`, and fails the test at teardown if the attempt was
  swallowed by an `except`) + `tests/test_offline_guard.py`. Found 25 unmarked tests that reached
  the network (masked locally by a warm `data/cache`, visible only with a cold cache): rewrote the
  regime tests on synthetic data and marked the live Damodaran/FRED tests `integration`.
  359 passed, 14 deselected, ruff clean.
- task 3: `CLAUDE.md` still said `qpm ts-eval` / `qpm pead-eval` (no such binary; the entry point is
  `uv run ./main.py <cmd>`); changed to `main.py ts-eval` / `main.py pead-eval`. README.md had no
  `qpm` mentions. Left as-is: `CLAUDE.md` line 13 and the earlier entries in this file, which name
  the `qpm` bug itself as history, and everything dated under `docs/research/`,
  `docs/superpowers/specs/` and `docs/superpowers/plans/`. `tests/test_cli_help.py` passes (13).
- task 4: README row #1 and `CLAUDE.md` "#1 Momentum" claimed 12-1/6-1/sector-neutral variants "all
  fail", but `main` only implements 12-0 (`src/research/signal_panel.py::momentum_asof`) and the
  branch with the variants is gone. Both now say 12-0 is reproducible via `signal-eval` and the
  variants are not reproducible from `main`. No momentum re-implemented or re-run; the dated
  research write-up is untouched.
- task 1 (Q4 concept): `concept` stored per row in the quarterly SEC cache; `pead_events.quarterly_series` imputes Q4 only when FY and Q1-Q3 share a concept and counts skips in `diagnostics`; caches without `concept` raise `LegacyCacheError` in `pead-eval` unless `--allow-legacy-cache`; the duration check separates `q4_negative` from `q4_concept_mismatch`. Code and tests only; cache rebuild and study #5 re-run are the next tasks.
- task 2 (Q4 concept): STOP. Cache rebuilt with `--refresh` (498/498, 0 failed; pre-rebuild copy kept at `data/historical/fundamentals_sec_q.bak-2026-09-26`). Duration check: `q4_negative` 52 -> 25, above the brief's 10 limit: 460 of 6,679 FY years mix concepts and 27 of the 52 negatives were among them, but 25 negatives remain within one concept. Study #5 was NOT re-run and README/CLAUDE.md were NOT edited. Evidence: `docs/research/errata-artifacts/duration_check_v3.json`.
- task 1: `evaluate_factor`/`simulate_power` now take a required `horizon_months` and annualize spreads by `12 / horizon_months` (was observation spacing, overstating `ann_mean`/`ann_vol` by horizon/spacing when they differ). Artifact `*_spread.periods_per_year` records the scale; OVERLAP caveat extended. No published number changes (all studies used horizon == spacing); no study re-run.
- task 1 (branch `claude/backtest-day-drop`): legacy backtest engine dropped one trading day per
  rebalance — the period window ended before `next_rebalance` and the next one started at the
  rebalance-day close, so the previous-close → rebalance-day-close return was applied to neither
  holding (SPY kept it). Windows now end AT the next rebalance-day close, so every day is applied
  once (old weights through that close, new weights after costs from the next day). Also: fixed
  `opt_result` NameError in the verbose equal-weight fallback (it was swallowed and counted as a
  skipped rebalance), `logging.disable` now restored via `try/finally`, and target weight with no
  price data (still 0% cash) is counted in `data_caveats`. New offline
  `tests/test_backtest_continuity.py` (all 6 fail on `main`). Documented command re-run:
  realized CAGR quarterly 17.91→18.57%, monthly 18.66→18.02% (inside the ±5%/yr stop rule). Not
  fixed, noticed: net `total_return` excludes the first deployment cost; SPY benchmark loses one
  return day (`iloc[0]` overwrite); trade stats still stop the day before each rebalance date.
- task 3 (Q4 negative revenue): replaced the concept rule with a validity rule. `pead_events.quarterly_series` skips an imputed Q4 **revenue** < 0 (net_income untouched) and counts it as `q4_negative_revenue_skipped` (artifact diagnostic `sue_r_q4_negative_revenue_skipped`). `concept` is still stored and reported (`q4_concept_mismatch`, INFO) but no longer gates anything or marks a cache legacy; `q4_negative` in the duration check is back to the original every-3-sibling-year definition.
- task 5 (docs): added the "Errata addendum: impossible imputed Q4 revenue (2026-09-27)" section to `docs/research/2026-09-25-sec-duration-contamination-check.md` (cause, rejected concept rule, adopted rule, 51-event skip count, side-by-side numbers, 25 same-concept-negative cases with divestiture/spin-off pattern-matches, residual risk). Updated README.md row #5 and CLAUDE.md's #5 corrected-numbers line (sue_r −2.49%→−2.36%/yr; sue_e/ear unchanged; still all FAIL).
- FY-scope-outlier count (read-only, `tools/check_fy_scope_outliers.py`): counted out-of-scope FY-cache values (AMT FY2018 revenue pattern, PR #14) across all 498 tickers and both signal-eval #2/#3 study windows, reusing the unchanged production PIT-selection code (no prices/market caps/factor values computed). Positive control (AMT FY2018 revenue, too_small/superseded) PASSES. 613 flagged rows total (35 too_small/superseded, 410 too_small/persistent, 31 too_large/superseded, 137 too_large/persistent) across revenue/gross_profit/total_assets/current_liabilities/capex. Study impact: any-flag cells 2.647% (#2) / 3.570% (#3); `superseded` cells 0.356% / 0.345%, below the pre-registered 0.5% gate (the first write-up compared the gate against the any-flag %; corrected 2026-09-30). Also found and documented (not fixed): a second, chronic pattern distinct from AMT's one-off — several apartment REITs (AVB, ESS, CPT, UDR) have `RevenueFromContractWithCustomerExcludingAssessedTax` scoped to a small ancillary line for most of their post-2018 history, inverting the AMT shape (early filing correct, later filings chronically wrong); and AMT's own flagged row never actually reaches either study's selected cells because AMT has zero `gross_profit` rows (a separate, unrelated data gap), verified directly via `selected_rows_for_cell`. See `docs/research/2026-09-27-fy-scope-outlier-check.md` and `docs/research/errata-artifacts/fy_scope_outliers.json`. 10 new tests (`tests/test_fy_scope_outliers.py`), full suite green, ruff clean.
- 2026-09-27 ci: self-harden + doc-drift now merge their own PR after an in-job path guard (discards out-of-scope changes) + pytest + ruff pass, and open an issue on failure (issues: read -> write); create-pull-request v7 -> v8; doc-drift timeout 15 -> 30 min. User decision 2026-09-27: bot PR checks are held for approval since GitHub's 2026-06-11 change.
- FY-scope decision (lead engineer, 2026-09-30): superseded 0.356% / 0.345% < 0.5%, so documented and closed, no errata. The chronic concept mis-scope (REIT revenue excluding lease income; plateaus the local test can't see) is recorded as a known, unmeasured limitation in `docs/research/2026-09-27-fy-scope-outlier-check.md`.
- 2026-10-01 fix/sec-fetch-errors task 1: `sec_fundamentals.fetch_facts` and `sec_quarterly.fetch_facts_quarterly` no longer swallow concept-query exceptions (edgartools returns an empty frame for an absent concept, so any exception is a real fault). The error now reaches the cache builders, which report the ticker as failed and skip the write. Scope note (review): the query runs in memory; network/SEC faults happen in `Company(ticker).facts`, which was never inside the try, so the old except could only hide in-memory bugs.
- 2026-10-01 fix/sec-fetch-errors task 2 (adversarial review fixes): `Company(ticker).facts is None` (no XBRL facts) now raises `ValueError('<ticker>: no SEC company facts')` instead of an opaque AttributeError; offline contract test pins edgartools' empty-frame behaviour with real `EntityFacts`; builder `_one()` failure-path test; self-harden prompt states query errors must propagate. Open (ask-user): probe fetch errors count toward the >30% STOP-fork share in `tools/build_sec_q_cache.py`.
- self-harden auto-merge gated (2026-10-01): the job now merges its own PR only for pure test additions (every path under tests/, no line deleted from a tracked file). Changes to src/, or edits/removals of existing test lines, stay open with an @owner review comment. Reason: src/ holds the research code behind the published verdicts, and an unattended change there shouldn't reach main on green tests alone. Note: on an auto-merged bot PR, the PR's own `test` run shows as failed with zero jobs. The job merges and deletes the branch within a second, before that run can start; the in-job pytest/ruff step is the real gate (seen on #19 and #21 on 2026-10-01, both green in-job).
- 2026-10-01 fix/universe-urlopen-timeout task 1: `universe.get_sp500_current` passes `timeout=API_TIMEOUT_SECONDS` to the Wikipedia `urlopen` (had none; a stalled connection could hang a run). A timeout falls back to the static list like any other fetch error. 1 offline test (`tests/test_universe_timeout.py`), 411 passed.
- 2026-10-01 fix/universe-urlopen-timeout task 2 (adversarial review fixes): the timeout test binds arguments to the real `urlopen` signature (a positional `urlopen(req, 30)` is POST data and now fails the test; mutation-checked), plus a body-read timeout case. 412 passed.
- doc-drift auto-merge gated (2026-10-01): the job now merges its own PR only when no changed file is a protected record (README.md, CLAUDE.md, docs/HANDOFF.md, docs/research/, docs/superpowers/). Edits to the how-to guides under docs/ still auto-merge; anything touching a protected path stays open with an @owner review comment. Reason: README/CLAUDE hold the five-negatives table and edge status, docs/research/ the published results, docs/superpowers/ the pre-registered specs. Same pattern as the self-harden gate.
- 2026-10-24: task 1 — no-args hint points to the dcf-valuation repo instead of the removed dcf_cli.py; regression test added.
- 2026-10-24: task 2 — ruff format on the new DCF hint line (CI Check formatting failed on PR #24).
- 2026-10-24 diag-1 task 5 (adversarial review): Auto-fixed #1 sleeve_stats window vs FX start, #2 gap >7 days in gated/FX series -> FAIL (degenerate), #3 gated stamp only for default no-arg CLI run (force_ungated), #4 SHA-256 of each parquet in params, #6 missing parquet -> DataError, #7 diagnostics catch Exception, #8 non-zero exit on non-finite un-gated metrics, #10/#11 boundary and constant-pin tests, #14 tz-naive assert, #15 partial spike log. No gate constant or ADJUDICATIONS changed. Ask-user (deferred): #4 dated download snapshots; #5 limit spike halts after the window end (needs a dated spec amendment); #9 auto_adjust=False + Adj Close vs spec auto_adjust=True; #12 BTC k=6 / gold+BTC view. No-op: #13 Good Friday FX timing. 504 passed, ruff check and format clean.
- 2026-10-24 diag-1 task 6: data refreshed, no-argument `div-eval` run once. Verdict NO-GO (G1 2.81 pass, G2 2.45 pass, G3 -0.013 fail vs +0.10). Results doc docs/research/2026-10-24-effective-bets-diagnostic-results.md; README research log has one line. Hedged-proxy diagnostic failed on a FRED gap (2020-05), reported, not worked around. Consequence per spec §11: direction closed; branch deleted after merge.
- RESUME HERE (paused 2026-10-24): diag-1 tasks 0-6 are done and committed locally except the task 6 docs (this commit). Remaining: (1) run the full suite, `ruff check .` and `ruff format --check .` once (last green run was 504 passed, before the docs only changes); (2) confirm `gh` token write scope; (3) `git push` the branch and open a DRAFT PR (body: verdict NO-GO, link to the results doc, Ask-user list #4 #5 #9 #12 from the task 5 line above); (4) the user merges, then delete the branch (spec §11). Do NOT run `div-eval` again: the gated run is done once, artifact data/research/div-eval-20261024_151719.json.
- 2026-10-24 diag-1 open items closed (user decisions): #4 hashes only, #5 keep literal spike rule + download-then-run runbook, #9 Adj Close noted, #12 no k=6 view. Recorded in spec Amendment 2 and the results doc. Doc-only change; no code touched.
- 2026-11-05 exit-rule tasks 1-3: sector ETF tool (11 ETFs to 2026-06-05), residual model, event stats, A-D simulator; 25 new tests; suite 529 passed
- 2026-11-05 exit-rule tasks 4-5: 8-K Item 2.02 cache (491 tickers, implementer), exit-eval runner + CLI, daily cost/turnover in simulator
- 2026-11-05 exit-rule task 6: reviewer fixes (D joint funding, signal day, OOS overlap, size window), README + CLI test
- 2026-11-05 exit-rule task 7: study re-run after review (exit-eval-20261105_230520.json), results docs/research/exit-rule-test.md; verdicts B/C/D all DOES NOT IMPROVE (biased toward holding)
- 2026-11-05 audit phase 1: docs/audit/qpm-audit.md (read-only audit; tests 504 passed; baseline backtest 2023-07→2025-06 net CAGR 21.1%, Sharpe 0.94; no stop rules exist)
- 2026-11-05 exit-2b tasks 1-3: DTB3 tool+loader (2014-01-02→2026-11-04), 2b simulator (P1/P2/P3, entry/blocks), decomposition (5 parts, identity test), stats; equals Phase 2 sim for P3 rf=0; suite 574 passed
- 2026-11-05 exit-2b task 4: runner + CLI exit-eval-2b, README, runner tests; rebalance-day bug fixed
- 2026-11-05 exit-2b tasks 5-6: run (exit-eval-2b-20261105_234157.json), review fixes (verdict wording, notes), report docs/research/exit-rule-test-2b.md with survivorship survey; all 2b verdicts DOES NOT IMPROVE; suite 576 passed
- 2026-11-05 exit-2b report revision: vs-book mean/median by period, B by variant + B|P1 concentration (tools/exit2b_concentration.py), B|P3 Sharpe by period, 6-timing A vs B|P3 table, P2 cap-weight note, C selection by period, t(G-1) used for conclusions; no locked result or spec changed
- 2026-11-06 docs errata sync: dated errata notes (canonical post-errata numbers, momentum power wording) added to signal-isolation, deep-fundamentals, new-factor-inputs, pead-event-drift; candidate-claims status; fy-scope header date. Doc-only.
- 2026-11-08 C1 spec drafted and reviewed (11 findings applied); awaiting user approval before implementation.
- 2026-11-08 C1 task 1: src/research/c1_events.py (8-K matcher, SUE at announcement, EAR-a, entries) + 27 tests; Batch TDD
- 2026-11-08 C1 task 2: c1_command.py runner, main.py c1-eval (--probe), README, control/lag/smoke tests; task-1 review fixes (stats once per ticker, pre-calendar 8-K filter, Q4/reaction-day tests)
- 2026-11-08 C1 tasks 3-4: probe (97.0% match, fork PASS); locked run c1-eval-20261108_123431.json — all FAIL (best p 0.34); results doc, README/CLAUDE edge tables (six negatives), candidate-claims C1 CLOSED
- 2026-11-08 C1 final review: 10 findings triaged (doc fixes, NO-GO stop guard, 3 new tests); FAIL verdict unchanged
- 2026-11-25 DCA RSI(2) task 1: src/research/dca_eval.py (rsi, study_months, month_buys, buy_ledger, metrics with G identity, block bootstrap, gate) + 42 tests; Batch TDD; suite 664 passed
- 2026-11-25 DCA RSI(2) task 2: tools/download_dca_spy.py (separate store + fetch time), src/research/dca_command.py, main.py dca-eval, README section, tests/test_dca_command.py (session cut, age check, offline smoke, CLI + README command)
- 2026-11-25 DCA task 3: locked run FAIL (A vs B CI includes 0); results docs/research/2026-11-25-dca-rsi2-timing-results.md
- 2026-11-25 DCA task 4: review triage (download guard, INCONCLUSIVE path, 4 tests, results doc notes, data incident note); Ask-user: edge tables
- 2026-11-25 DCA follow-up: README and CLAUDE.md edge tables list the DCA FAIL as study #7 (seven negatives); user approved review finding 10
- 2026-11-25 DCA follow-up: the old "five negatives" counts in the README intro and CLAUDE.md now say "seven" (user approved)
- 2026-11-25 DCA follow-up: results doc records that the locked artifact and the dca store were deleted by the worktree cleanup after the PR 36 merge; no new run
- 2026-11-26 cli-exit-abort: main.py ends through src/cli_exit.run_and_exit (atexit handlers, flush, os._exit), so a native abort at teardown on Linux no longer replaces the exit code; tests/test_cli_exit_status.py; CI probe evidence in DECISIONS
- 2026-11-30 task 1 (fix/runtime-checks-not-assert): 1 runtime assert → ValueError in src/research/div_data.py (tz-naive index); 1 approved test edit; suite 684 passed, 14 deselected; tools/download_*.py asserts kept (dev scripts).
- 2026-12-02 fix/self-harden-format: self-harden.yml runs `ruff format src/ tests/` before the verify step, and the prompt asks for it. Run 46959017686 failed only on `ruff format --check` for the agent's unformatted edit to tests/test_sec_durations.py (696 tests passed). The earlier failures (2026-12-01, 2026-12-02 doc-drift) were an invalid CLAUDE_CODE_OAUTH_TOKEN, replaced 2026-12-02.
- 2026-12-16 results page: tools/build_results_page.py + template, docs/index.html, docs/research/locked-artifacts/, tests/test_results_page.py (25 tests); checked in light, dark and phone width. Open: turn on GitHub Pages after the merge.
- 2026-12-16 claim #8 tasks 1-2: spec pushed first (54a7f6f), then src/research/lowvol_eval.py, lowvol_command.py, main.py lowvol-eval (--probe), two optional arguments in results.evaluate_factor, README section, tests (truncation, hand-computed cost and beta, planted effect passes, no effect fails)
- 2026-12-16 claim #8 task 3: independent review (11 findings, all fixed), spec Amendment 1 before the run (8859a56); suite 737 passed
- 2026-12-16 claim #8 task 4: locked run one time, FAIL; results docs/research/2026-12-16-low-volatility-results.md, JSON in locked-artifacts, README/CLAUDE tables and results page updated (eight negatives)
- 2026-12-16 share-date tolerance: valid_dates_mask keeps share counts filed up to 31 days before period_end (22 valid rows); 5 tests; no cache rebuild
- 2026-12-16 month-end errata tasks 1-3: `forward_return` ends a month-end window on the month-end; 15 new test cases; old code reproduced the published numbers of studies 1-3 exactly, then the fixed runs (3 JSON files in errata-artifacts)
- 2026-12-16 month-end errata task 4: docs/research/2026-12-16-forward-return-month-end-errata.md (all six factors still FAIL), README, CLAUDE.md, notes in four research documents, results page
