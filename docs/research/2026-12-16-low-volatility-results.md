# Claim test #8: the low-volatility anomaly — results (FAIL)

Date: 2026-12-16. Spec: `docs/superpowers/specs/2026-12-16-low-volatility-claim-design.md`.

| Step | Commit | Time |
|---|---|---|
| Spec, pushed | `54a7f6f` | 11:40 |
| Amendment 1 (stricter X1/X2, text corrections), pushed | `8859a56` | 11:57 |
| Final code, pushed | `cb667b7` | 12:02 |
| Locked run, one time | on `cb667b7`, no local changes | 12:02 |

Command: `uv run ./main.py lowvol-eval --base-dir ~/Python/quant-portfolio-manager/data/historical`.
Artifact, unchanged: [lowvol-eval-20261216_120249.json](locked-artifacts/lowvol-eval-20261216_120249.json).
It holds the holdings of each month, the daily returns, and a hash of each input file.

## Verdict

**FAIL.** All three tests fail. The claim is not shown with this data. This is not proof that the
anomaly does not exist: the power was low (see below).

| Test | Estimate | 95 % CI | Result | Needed | Verdict |
|---|---|---|---|---|---|
| X1: rank IC, raw return | −0.043 | −0.085 to −0.002 | t = −2.03 | t ≥ 2.39 | FAIL |
| X2: rank IC, beta-hedged return | −0.021 | −0.057 to +0.015 | t = −1.14 | t ≥ 2.39 | FAIL |
| P: alpha of the 10-stock portfolio against SPY, net | +0.39 %/yr | −7.0 % to +7.8 % | p = 0.413 | p < 0.0167 | FAIL |

P also fails the Sharpe condition: it is above SPY in 1 of 3 sub-windows and below SPY in the full window.
X1 and X2 fail every condition of the gate, with or without Amendment 1.

## The portfolio against the S&P 500 (2016-02-01 to 2026-05-29)

| Book | Return per year | Volatility | Excess Sharpe | Maximum drawdown |
|---|---|---|---|---|
| 10 least volatile stocks, net | 9.29 % | 15.46 % | 0.50 | −33.7 % |
| 10 least volatile stocks, before costs | 9.74 % | 15.46 % | 0.53 | −33.6 % |
| SPY (total return) | 16.01 % | 17.80 % | 0.80 | −33.7 % |
| All eligible stocks, equal weight, net | 17.38 % | 18.17 % | 0.85 | −38.1 % |

- **Raw return:** the portfolio earned 6.72 percentage points per year less than SPY.
- **Risk:** its beta was 0.52, so a lower return is expected. After that correction the difference is
  about zero: alpha +0.39 % per year (Newey-West t 0.10).
- **Less protection than the name says:** volatility was only 2.3 points below SPY, and the maximum
  drawdown was the same. Ten stocks keep much risk of their own.
- **Against the equal-weight book**, which has the same survivorship bias: alpha −0.39 % per year
  (95 % CI −7.3 % to +6.5 %, t −0.11).
- **Costs:** two-sided turnover 4.16 times per year, cost 0.42 % per year. Costs do not explain the result.
- **Names:** 91 different stocks. Most months: KO 88, PEP 69, JNJ 66, RSG 61, PG 60, DUK 48 (of 124). The
  most frequent names are consumer staples, utilities, waste services and health care.

## The cross-section

Average monthly return per decile, from the most volatile (1) to the least volatile (10):

| Decile | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| Raw (%) | 3.14 | 1.81 | 1.70 | 1.39 | 1.51 | 1.09 | 1.07 | 0.96 | 0.94 | 0.94 |
| Beta-hedged (%) | 1.42 | 0.27 | 0.23 | −0.01 | 0.16 | −0.21 | −0.18 | −0.24 | −0.20 | −0.10 |

| Net long-short spread (low minus high volatility) | X1 raw | X2 hedged |
|---|---|---|
| Mean per year | −26.8 % | −18.7 % |
| t of the monthly mean | −3.28 | −2.78 |
| Realised SPY beta | −1.07 | −0.44 |
| Alpha against SPY per year (Newey-West t) | −12.0 % (−2.17) | −12.5 % (−2.28) |

**Do not read this as "volatile stocks are better".** The most volatile decile earned 3.14 % per month.
The universe is the list of stocks that are in the S&P 500 today. A volatile stock of 2016 is in that list
only if it survived, and many joined the index because their price rose. The spec declared this bias
against X1 and X2 before the run. Its size is not measured here, because this repo has no price data for
removed stocks.

The hedge in X2 was not complete: the spread kept a beta of −0.44. The last row of the table uses the
realised beta instead, and the sign is the same.

## Power and what the intervals exclude

| Test | SE | Smallest effect with 80 % power | Power at the reference effect | Spec estimate |
|---|---|---|---|---|
| X1 | 0.021 | IC 0.069 | 7 % at IC 0.02 | 10 % |
| X2 | 0.018 | IC 0.059 | 10 % at IC 0.02 | 18 % |
| P | 3.8 %/yr | 11.2 %/yr | 3 % at 1 %/yr | 4 % |

The noise was larger than the spec assumed, so the power was lower. These values are upper limits
(Amendment 1).

- **P excludes almost nothing.** A true alpha from −7 % to +8 % per year is consistent with the data. Ten
  years are too short to judge a 10-stock portfolio.
- **X1 and X2 exclude the reference IC of +0.02**, but only for this universe with its bias. So they do not
  exclude the anomaly for a complete universe.

## Limits

All limits in spec §8 apply: current index members only, about 10 years of mostly rising prices, beta as
the only risk factor, no borrow cost and no hedge cost. Also:
- P gains from survivorship against SPY, and it still fails.
- HOLX and CTRA, whose data ends early, were never in the portfolio.
- The ticker-level panel (Parquet, 2.4 MB) is not in git. Its hash is in the artifact, and the command
  makes it again from the same inputs.

## What follows

Nothing. The claim is closed under the repo rules. Another lookback, portfolio size, weight scheme or
period would be a search for a good result, not a test. A fair test of the anomaly needs prices of removed
stocks and a longer window, which is the paid data tier in the reopening criteria in `CLAUDE.md`.
