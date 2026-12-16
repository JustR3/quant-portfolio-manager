# Errata: forward-return windows that start on a short month-end

Date: 2026-12-16. Size: small. Protocol: errata (CLAUDE.md, "Errata protocol").

## Fault
`src/research/signal_panel.forward_return` ends the holding window at
`as_of + pd.DateOffset(months=horizon_months)`. `DateOffset` keeps the day number. When the start is
the last day of a month that is shorter than the end month, the end is before the end of that month.
Example: 2016-02-29 gives 2016-03-29, so the returns of 2016-03-30 and 2016-03-31 are lost. The next
window starts on 2016-03-31, so no window contains the lost days. The monthly starts that are affected
are the ends of February, April, June, September and November.

## Scope
- Affected: studies #1, #2 and #3 (all use `signal-eval`, monthly, horizon 1).
- Not affected: the factor values (they use data before `as_of`), studies #4 to #7, and claim #8
  (its own panel builder, PR 47). They do not call `forward_return`.
- Out of scope: study #1's thin yfinance value and quality rows. Study #2 replaced them.

## Callers and tests of `forward_return`
- Caller: `signal_panel.build_panel`. Its only caller is `research/command._build_panel_for_args`.
- Direct tests: `tests/test_signal_panel.py`, `test_forward_return_total_return_over_horizon` (start
  2020-05-20, not a month-end) and `test_forward_return_nan_when_no_future_price`. No change is necessary.
- Tests through `build_panel`: three in `tests/test_signal_panel.py`. They do not check `fwd_return`.

## Fix
If `as_of` is a calendar month-end, the end is `as_of + pd.offsets.MonthEnd(horizon_months)`.
All other dates keep `DateOffset`. The signature does not change.
Main alternative: use the next observation date as the end. It needs a new parameter, and it is
wrong when the horizon is not equal to the spacing.

## Re-run (locked commands, no change of parameter, window, universe or gate)
1. Run the three commands with the old code. The result must equal the published artifact of each study
   (#1: 2026-06-07 original; #2 and #3: 2026-09-26 corrected). A difference is reported, because it
   is not an effect of this fix.
2. Run the same commands with the fixed code.

```bash
# study #1. The original run had the fixed gate |t| >= 2.0. The default is now 1.96 for one factor,
# so --t-gate 2.0 keeps the original gate (the same reason as for study #2).
uv run ./main.py signal-eval --factors momentum --t-gate 2.0 \
  --start 2016-01-01 --end 2026-04-01 --frequency monthly --horizon 1 --quantiles 10
# study #2
uv run ./main.py signal-eval --factors value,quality --fundamentals sec --t-gate 2.0 \
  --start 2010-01-01 --end 2026-04-01 --frequency monthly --horizon 1 --quantiles 10
# study #3
uv run ./main.py signal-eval --factors gross_profitability,net_issuance,asset_growth \
  --fundamentals sec --t-gate 2.4 --start 2016-01-01 --end 2026-06-01 --frequency monthly --horizon 1
```

The verdict of the fixed run becomes canonical, for better or worse. A change to PASS is reported. It
does not reopen the project; it needs a new pre-registered out-of-sample confirmation first.

## Tasks
1. Count the affected windows and the lost trading days for each study window.
2. Failing tests, then the fix (Batch TDD).
3. Run the old code and the fixed code. Commit the JSON files to `docs/research/errata-artifacts/`.
4. Errata document with original and corrected numbers. Update README, CLAUDE.md, the notes in the
   study documents, and the results page.

## Files
`src/research/signal_panel.py`, `tests/test_signal_panel.py`,
`docs/research/2026-12-16-forward-return-month-end-errata.md`, `docs/research/errata-artifacts/`,
notes in the study documents, `README.md`, `CLAUDE.md`, `tools/build_results_page.py`,
`tools/results_page_template.html`, `docs/index.html`, `tests/test_results_page.py`,
`docs/DECISIONS.md`, `docs/HANDOFF.md`.

PR 47 changes the last eight of these. The PR that merges second must merge `main` first.
