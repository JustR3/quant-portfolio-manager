# Errata: holding windows that started on a short month-end stopped early

- **Date:** 2026-12-16
- **Status:** fixed, and studies #1, #2 and #3 were run again. **All six factors still FAIL.** The
  corrected numbers below are canonical.
- **Original studies:** [#1](2026-06-07-signal-isolation-results.md),
  [#2](2026-06-08-deep-fundamentals-results.md), [#3](2026-06-09-new-factor-inputs-results.md).
  Earlier errata for #2 and #3: [split basis](2026-09-26-split-basis-errata.md).
- **Pass rule:** a factor passes only if the mean IC is positive, |t| is at or above the gate, the
  deciles are broadly monotone, and the net long-short Sharpe is above 0.
- **Spec:** `docs/superpowers/specs/2026-12-16-forward-return-month-end-design.md`
- **Protocol:** errata (CLAUDE.md). No parameter, window, universe or gate changed.

## Fault

`signal_panel.forward_return` ended a window at `as_of + pd.DateOffset(months=1)`, which keeps the day
number. A window from 2016-02-29 ended on 2016-03-29. The next window started on 2016-03-31, so no
window contained the returns of 2016-03-30 and 2016-03-31. The affected starts are the ends of
February, April, June, September and November.

| Study window | Windows | Start on a short month-end | Lose 1 or more trading days | Trading days lost |
|---|---|---|---|---|
| #1: 2016-01 to 2026-03 | 123 | 51 | 38 | 49 of 2,577 (1.9%) |
| #2: 2015-01 to 2026-03 | 135 | 56 | 41 | 53 of 2,828 (1.9%) |
| #3: 2016-01 to 2026-05 | 125 | 52 | 38 | 49 of 2,602 (1.9%) |

Most affected windows (31, 33 and 31) lose one day. Some starts at the end of February lose two days
(3, 4 and 3 windows) or three days (4 in each study). The other short month-ends lose only weekend days or holidays.
"Windows" counts the monthly cross-sections. The counts use the trading days of AAPL in the price store.

## Fix

A month-end start now ends on a month-end (`pd.offsets.MonthEnd`). Other start dates keep the old rule.
The tests in `tests/test_signal_panel.py` check the end dates, and they check that consecutive windows
compound to the return of the full period.

## Method

1. The old code was run again on the stored data. It gave every published IC, decile, spread and count
   exactly (largest difference 0.0). The old code is commit `e5b897c`, so a reader with the price and SEC
   stores can repeat this check. Thus the differences below come only from this fix.
2. The same commands were run with the fixed code. Factor values and observation counts did not change.
3. On the window of study #3, the stock returns changed for 38 month-ends only, all of them in the five
   months above. The median change of an affected stock return was 0.94 percentage points.

"Before" is the canonical result until today: the June 2026 run for study #1, and the split-basis and
duration errata run of 2026-09-26 for studies #2 and #3.

## Results

| Study | Factor | IC before | IC corrected | t before | t corrected | Gate | Verdict |
|---|---|---|---|---|---|---|---|
| #1 | Momentum | +0.0007 | **+0.0010** | +0.04 | **+0.06** | 2.0 | FAIL → FAIL |
| #2 | Value | −0.0134 | **−0.0165** | −0.88 | **−1.09** | 2.0 | FAIL → FAIL |
| #2 | Quality | +0.0002 | **+0.0004** | +0.02 | **+0.04** | 2.0 | FAIL → FAIL |
| #3 | Gross profitability | +0.0044 | **+0.0029** | +0.44 | **+0.29** | 2.4 | FAIL → FAIL |
| #3 | Net issuance | −0.0028 | **−0.0050** | −0.26 | **−0.46** | 2.4 | FAIL → FAIL |
| #3 | Asset growth | −0.0021 | **−0.0017** | −0.17 | **−0.15** | 2.4 | FAIL → FAIL |

| Factor | Net L-S Sharpe before → corrected | Net spread per year before → corrected | 95% CI of the IC (corrected) | MDE80 | Power at IC 0.02 | N obs / periods |
|---|---|---|---|---|---|---|
| Momentum | +0.07 → +0.08 | +1.47% → +1.64% | −0.035 to +0.037 | 0.052 | 18% | 59,142 / 123 |
| Value | −0.59 → −0.63 | −11.02% → −11.69% | −0.046 to +0.013 | 0.043 | 25% | 20,978 / 135 |
| Quality | −0.80 → −0.78 | −10.33% → −10.23% | −0.020 to +0.021 | 0.030 | 46% | 20,978 / 135 |
| Gross profitability | −0.13 → −0.15 | −1.61% → −1.78% | −0.017 to +0.022 | 0.032 | 35% | 19,833 / 125 |
| Net issuance | −0.54 → −0.59 | −7.99% → −8.69% | −0.026 to +0.016 | 0.035 | 29% | 19,731 / 125 |
| Asset growth | −0.03 → +0.00 | −0.47% → +0.004% | −0.025 to +0.022 | 0.039 | 23% | 19,833 / 125 |

No factor has monotone deciles, before or after. The largest IC change is 0.003 (value), which is about
0.2 standard errors. The fault made no result look better or worse in a consistent direction.

## Artifacts and commands

Corrected JSON files, in `docs/research/errata-artifacts/`:
`monthend-signal-eval-20261216_130424.json` (#1), `monthend-signal-eval-20261216_130442.json` (#2),
`monthend-signal-eval-20261216_130426.json` (#3). "Before" files:
`docs/research/locked-artifacts/signal-eval-20260607_221448.json` (#1),
`post-signal-eval-20260926_131831.json` (#2) and `post-signal-eval-20260926_131946.json` (#3).

```bash
uv run ./main.py signal-eval --factors momentum --t-gate 2.0 \
  --start 2016-01-01 --end 2026-04-01 --frequency monthly --horizon 1 --quantiles 10
uv run ./main.py signal-eval --factors value,quality --fundamentals sec --t-gate 2.0 \
  --start 2010-01-01 --end 2026-04-01 --frequency monthly --horizon 1 --quantiles 10
uv run ./main.py signal-eval --factors gross_profitability,net_issuance,asset_growth \
  --fundamentals sec --t-gate 2.4 --start 2016-01-01 --end 2026-06-01 --frequency monthly --horizon 1
```

The original command of study #1 had no `--t-gate`, because the gate was then fixed at 2.0. The default
is now 1.96 for one factor, so `--t-gate 2.0` keeps the original gate.

The commands need the local price, split and SEC stores, which are not in git. They write
`data/research/signal-eval-<time>.json`; the committed copies have the prefix `monthend-`.

## Not run again

- Study #1's thin yfinance value and quality rows (2022 to 2026). Study #2 replaced them.
- The window-matched isolation and the injected-signal pass rates in
  `2026-09-26-split-basis-errata.md`. They used the old window ends. They explain the split-basis fix and
  the power of the gate, and they are not verdicts.
- The last window of study #3 starts on 2026-05-31, but the price store ends on 2026-06-05, so that
  window has five trading days. Two names end earlier: HOLX on 2026-04-07 and CTRA on 2026-05-07, so
  one window of each stops early. This is the same as in the original runs. The errata protocol does
  not allow a window or universe change.
