# Claim test #8: the low-volatility anomaly (design, pre-registered)

Date: 2026-12-16. Role: claim-tester. One locked run. The verdict is published whatever it is.
This file is committed and pushed before any volatility, beta or return is computed. Before this
commit, only the date range, the row counts and the missing bars of the price files were read.

## 1. Claim

Source: a LinkedIn list of beginner quant projects. "Rebalance monthly into the 10 stocks with the
lowest volatility and compare with the S&P 500." The wider claim behind it is the low-volatility
anomaly: low-volatility stocks earn more than their risk explains.

The post gives no lookback, no cost and no risk adjustment. This spec locks them.

**What was known before the test.** The author knows from general reading that low-volatility index
funds had a lower raw return than the S&P 500 in most of 2016-2026. No parameter was chosen for that
reason, and the raw result is expected to be weak. This repo has no earlier test that sorts stocks by
volatility. Study #4 used volatility to time one index, which is a different question.

## 2. Data (local, offline, read-only)

| Item | Store | Field |
|---|---|---|
| Stocks | `data/historical/prices/` (501 files, current S&P 500 names) | `Adj Close` |
| Benchmark | `data/historical/ts/prices/SPY.parquet` | `Adj Close` (total return: dividends reinvested, fund fee included) |
| Cash | `data/historical/exit/rates/DTB3.parquet` | 3-month T-bill, `exit2b_rates.daily_rf` |

- Calendar: the SPY trading days. Prices start on 2015-01-02 and end on 2026-06-05.
- CTRA ends on 2026-05-07 and HOLX on 2026-04-07. They stay in the study until their last bar.
- Contracts (the run stops if one fails): dates ascending and unique; prices finite and > 0; ticker
  identity; SPY and cash cover the whole window; at least 100 eligible names on each entry day;
  weights sum to 1; no NaN in a daily portfolio return.
- The artifact stores a SHA-256 of the input files.

## 3. Clock

- Entry day `E_m`: the last trading day of calendar month `m`.
- Signal window: the 252 daily returns that end at the close of the trading day **before** `E_m`.
- Trade: at the close of `E_m`. The position is held to the close of `E_{m+1}`.
- First entry: 2016-01 (the first month with 252 returns). Last entry: 2026-04. Last exit: the last
  trading day of 2026-05. This gives 124 monthly periods. June 2026 is not complete, so it is not used.

## 4. Signal

- `vol` = standard deviation (ddof = 1) of the simple daily total returns in the signal window.
- Lookback = 252 trading days. Reason: it is the common one-year window, the S&P 500 Low Volatility
  Index uses it, and it is the lookback that this repo uses for momentum.
- Eligible on `E_m`: a price bar on `E_m`, at least 250 of 252 returns in the window, and `vol` > 0.
  A missing bar is not filled for the signal.
- Factor for the cross-sectional tests = `-vol`. Decile 10 has the lowest volatility.
- `beta` = `0.6 * OLS beta + 0.4`. The OLS beta uses the same 252 days against SPY returns. The
  shrinkage is the Frazzini-Pedersen (2014) value. It is necessary because measured betas move back
  toward 1; without it, the hedge has an error that favours the claim.

## 5. The three tests

| Test | Question | Return | Gate (existing code, not changed) |
|---|---|---|---|
| **X1** | Do low-volatility stocks earn more, raw? | `r_i` over the holding month | `signal-eval` gate |
| **X2** | Do they earn more than their beta explains? | `(r_i - rf) - beta_i * (r_SPY - rf)` | `signal-eval` gate |
| **P** | Does the 10-stock portfolio beat the S&P 500 for its risk? | daily net return | `ts-eval` gate |

X1 alone is not a fair test. The long-short spread has a large negative beta, and the market rose in
this window. X2 removes that effect. Both are gated and both are published.

**`signal-eval` gate** (`results.evaluate_factor`): 10 quantiles, minimum 10 names, horizon 1 month,
10 bps per side on leg turnover. PASS needs all four: mean rank IC > 0; |t| >= the bar; deciles
broadly monotone; net long-short Sharpe > 0. INCONCLUSIVE below 24 periods.

**`ts-eval` gate** (`ts_command._metrics`, `ts_results.gate_pass`): PASS needs both: (1) the net
excess Sharpe is above the SPY excess Sharpe in the full window and in at least 2 of 3 equal
sub-windows; (2) the stationary-bootstrap one-sided p of the net CAPM alpha against SPY is below the
bar (10,000 resamples, mean block 21 days, seed 42). INCONCLUSIVE below 252 days.

**Portfolio P.** At each `E_m`, buy the 10 eligible stocks with the lowest `vol` at equal weight (a
tie goes to the first ticker in alphabetical order). Two share classes of one company count as two
stocks. Weights drift between rebalances. Cost = 10 bps per side on the traded notional,
`sum |target weight - drifted weight|`, taken at the close of `E_m`. The first purchase is charged.
The cost at `E_m` reduces the first return after `E_m`. The final sale is not charged. A stock whose
data ends in a holding month keeps its last price until the next rebalance. SPY has no trading cost,
which is slightly against the claim.

**Multiple tests.** k = 3. X1 and X2: |t| >= 2.394 (`bonferroni_t_gate(3)`). P: p < 0.05 / 3 =
0.016667. These are the existing rules of the two harnesses. The total one-sided error is at most
3.3 %.

**Study verdict** (one row in the study table):
- PASS: P is PASS **and** at least one of X1 and X2 is PASS.
- INCONCLUSIVE: P is INCONCLUSIVE, or both X1 and X2 are INCONCLUSIVE.
- Else FAIL.

Reason for the second condition: P compares stocks that survived to 2026 with the real index. X1 and
X2 compare stocks inside one universe, so a general survivor gain cannot make them pass.

A PASS does not reopen the project and starts no live use. It needs a new pre-registered
out-of-sample test first.

## 6. Reported, not gated

- P, SPY, and the equal-weight book of all eligible stocks (same clock and cost): annual return (gross
  and net), volatility, excess Sharpe, maximum drawdown, beta and alpha against SPY.
- Alpha of P against the equal-weight book. Both have the same survivorship bias, so this is the fairer
  comparison.
- P against SPY: annual raw return difference, because the post asks for that comparison.
- Turnover and cost per year; the names that P holds most often; the Newey-West t.
- The realised SPY beta of the X1 and X2 long-short spreads. It shows if the hedge worked.
- For each test: SE, 95 % CI, the smallest effect found with 80 % power, and the power block.

No other lookback, portfolio size, weight scheme or sub-period is run. After the run, a change of a
parameter needs a new pre-registration.

## 7. Power statement (before the run)

These values use assumed noise, not data from this study.

| Test | Assumed noise | SE | Smallest effect with 80 % power | Power at a realistic effect |
|---|---|---|---|---|
| X1 | monthly IC std 0.20 | 0.018 | IC 0.058 | 10 % at IC 0.02 |
| X2 | monthly IC std 0.15 | 0.013 | IC 0.044 | 18 % at IC 0.02 |
| P | residual volatility 9 %/yr, 10.3 years | 2.8 %/yr | alpha 8.3 %/yr | 4 % at 1 %/yr; 14 % at 3 %/yr |

So the power is low. A FAIL means "not shown with this data". It does not mean "no anomaly exists".
The results document must use that wording and must show which effects the 95 % CI excludes.

## 8. Known limits (declared now)

- **Survivorship.** The universe is the current S&P 500 for all dates. Stocks that left the index are
  missing. P against SPY is biased in favour of the claim. X1 and X2 are probably biased against it,
  because the missing stocks include many volatile stocks that failed.
- **Short window.** 2016-02 to 2026-05 is about 10 years with mostly rising prices and one fast crash.
- **Index entry.** Some names joined the S&P 500 after they rose. This mostly helps volatile stocks.
- **Takeover targets.** A stock with an agreed cash price has a very low volatility. It can enter P. The
  claim has no rule against it, so no filter is used.
- **Concentration.** 10 stocks can be in one or two sectors. The repo has no point-in-time sector labels,
  so this is described by name only.
- **Costs.** 10 bps per side has no market impact, no borrow cost for the short leg, and no cost for the
  SPY hedge in X2.
- **Beta.** Beta is the only risk factor. A pass on alpha can still be another known factor (for example
  quality or low investment).
- **Data.** Yahoo `Adj Close` can be wrong around spin-offs.

## 9. Implementation

- `src/research/lowvol_eval.py` (pure): entry days, signal panel, portfolio simulator.
- `src/research/lowvol_command.py`: loading, contracts, the three gates, study verdict, JSON, text.
- `src/research/results.py`: `evaluate_factor` gets two optional arguments (`col`, `expected_sign`).
  Existing calls give the same result.
- `main.py lowvol-eval`, with `--base-dir` (the store), `--export`, and `--probe` (data checks and
  eligible counts only; no volatility, beta or return is printed).
- Batch TDD: hand-computed vol, beta and cost; a truncation test (a change or a cut of all prices from
  the entry day on does not change the signal or the selection); a planted effect that passes and a
  no-effect case that fails; every study-verdict combination; CLI and README command tests.

**Locked command** (run once, after the tests and an independent review):

```bash
uv run ./main.py lowvol-eval --base-dir ~/Python/quant-portfolio-manager/data/historical
```

Before the run, an error in this spec can be corrected only with a dated amendment below, in its own
commit. After the run, the errata protocol in `CLAUDE.md` applies.

Outputs: `docs/research/2026-12-16-low-volatility-results.md` and the unchanged JSON in
`docs/research/locked-artifacts/`.

## 10. Tasks

1. Pure functions with tests.
2. Command, CLI, README section, tests, `--probe`.
3. Independent review of the spec and the code; fixes.
4. Locked run, results document, artifact, study tables, DECISIONS and HANDOFF.

## Amendment 1 (2026-12-16, before the run; no volatility, beta or return of real data was computed)

Source: an independent review that used synthetic data only. The signal, the portfolio, the window, the
costs and the bars do not change.

1. **Extra condition for X1 and X2 (stricter).** Volatile stocks have right-skewed monthly returns, so
   their median is below their mean. A rank IC then favours the claim even when all expected returns are
   equal. On synthetic data without an effect the mean IC was about +0.017, and X2 passed the gate in
   2.5-10 % of the runs (nominal 0.8 %). So PASS for X1 and X2 also needs the t of the **mean** monthly
   net long-short spread (mean / std * sqrt(n)) to be at least 2.394. The artifact keeps the verdict of
   the unchanged `signal-eval` gate as `signal_eval_verdict`. The condition can only change PASS to FAIL.
2. **Direction of the beta error (corrects §4).** The direction is not known. If betas are stable, the
   0.6 shrinkage hedges low-beta stocks too much and volatile stocks too little; in a rising market that
   is against the claim. If betas move back toward 1 quickly, an unshrunk beta favours the claim. The 0.6
   value stays. The run also reports the alpha and t of both net spreads against SPY (Newey-West, 3
   monthly lags), which use the realised beta. Report-only.
3. **Power (corrects §7).** The values are upper limits. They ignore the other gate conditions, the new
   condition and the joint study rule.
4. **Error limits (corrects §5).** 3.3 % is the nominal limit for at least one false PASS in the three
   tests. A study PASS also needs P, so its nominal limit is 1.67 %. Survivorship bias is outside both.
5. **Artifact.** It also stores the dated monthly IC and spreads, a hash per input file, the git commit,
   the package versions, the run time, and the hash of a ticker-level panel file (Parquet, kept in
   `data/research/`, not in git). The JSON is saved before the result is printed.
