"""Pure functions for claim test #8, the low-volatility anomaly. No I/O.

Clock: the signal uses closes strictly BEFORE the entry day; the trade is at the close of the entry
day (the last trading day of the month); the position is held to the next entry day.
`signal_at` is the only place that reads the past, so the look-ahead rule lives there.

Spec: docs/superpowers/specs/2026-12-16-low-volatility-claim-design.md §3-§5.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.backtesting.costs import compute_turnover, cost_fraction
from src.research import ts_eval as te
from src.research import verdict as V

LOOKBACK = 252  # daily returns in the signal window
MIN_RETURNS = 250
BETA_SHRINK = 0.6  # Frazzini-Pedersen (2014): beta = 0.6 * OLS + 0.4 * 1


def entry_days(calendar: pd.DatetimeIndex, first: str, last: str) -> pd.DatetimeIndex:
    """Last trading day of each calendar month from `first` to `last` ("YYYY-MM", inclusive)."""
    s = pd.Series(calendar, index=calendar.to_period("M"))
    days = s.groupby(level=0).max()
    months = pd.period_range(first, last, freq="M")
    missing = [str(m) for m in months if m not in days.index]
    if missing:
        raise ValueError(f"no trading day in month(s) {missing}")
    return pd.DatetimeIndex(days.loc[months].to_numpy())


def signal_at(px: pd.DataFrame, spy: pd.Series, entry: pd.Timestamp) -> pd.DataFrame:
    """Volatility and shrunk beta per eligible ticker, from the 252 returns that end before `entry`.

    The entry-day row is used only to check that a price bar exists (the stock can be traded)."""
    past = px[px.index < entry].tail(LOOKBACK + 1)
    if len(past) < LOOKBACK + 1:
        raise ValueError(f"{entry.date()}: need {LOOKBACK + 1} closes before the entry")
    r = past.pct_change(fill_method=None).iloc[1:]
    m = spy.reindex(past.index).pct_change(fill_method=None).iloc[1:]
    if m.isna().any():
        raise ValueError(f"{entry.date()}: the benchmark has a gap in the window")

    n = r.notna().sum()
    vol = r.std(ddof=1)
    # OLS beta on each stock's own measured days
    m_wide = r.notna().mul(m, axis=0).where(r.notna())
    dm = m_wide - m_wide.mean()
    ols = (dm * (r - r.mean())).sum() / (dm**2).sum()
    out = pd.DataFrame(
        {"vol": vol, "beta": BETA_SHRINK * ols + (1 - BETA_SHRINK), "n_returns": n}
    )
    tradable = px.loc[entry].notna()
    # > 1e-12, not > 0: a constant price can give rounding noise
    ok = tradable & (n >= MIN_RETURNS) & (vol > 1e-12)
    return out[ok].sort_index()


def select_lowest(signal: pd.DataFrame, n: int) -> list[str]:
    """The n tickers with the lowest volatility; a tie goes to the first ticker alphabetically."""
    if len(signal) < n:
        raise ValueError(f"only {len(signal)} eligible names, need {n}")
    return list(signal.sort_index().sort_values("vol", kind="stable").index[:n])


def holdings(
    px: pd.DataFrame, spy: pd.Series, days: pd.DatetimeIndex, n: int | None
) -> dict[pd.Timestamp, list[str]]:
    """Target names per entry day (the last day is only an exit). n=None -> all eligible names."""
    out = {}
    for d in days[:-1]:
        sig = signal_at(px, spy, d)
        out[d] = list(sig.index) if n is None else select_lowest(sig, n)
    return out


def build_panel(
    px: pd.DataFrame, spy: pd.Series, rf: pd.Series, days: pd.DatetimeIndex
) -> pd.DataFrame:
    """(date, ticker, low_volatility_raw, beta, fwd_return, hedged_return) per holding month.

    fwd_return = total return from entry to the next entry day (last price if the data ends).
    hedged_return = (r - cash) - beta * (SPY - cash), with the beta known before the entry."""
    marks = px.ffill()
    frames = []
    for d0, d1 in zip(days[:-1], days[1:]):
        sig = signal_at(px, spy, d0)
        r = marks.loc[d1, sig.index] / marks.loc[d0, sig.index] - 1
        cash = float((1 + rf[(rf.index > d0) & (rf.index <= d1)]).prod() - 1)
        m = float(spy[d1] / spy[d0] - 1)
        frames.append(
            pd.DataFrame(
                {
                    "date": d0,
                    "ticker": sig.index,
                    "low_volatility_raw": -sig["vol"].to_numpy(),
                    "beta": sig["beta"].to_numpy(),
                    "fwd_return": r.to_numpy(),
                    "hedged_return": ((r - cash) - sig["beta"] * (m - cash)).to_numpy(),
                    "spy_excess": m - cash,
                }
            )
        )
    panel = pd.concat(frames, ignore_index=True)
    if panel[["fwd_return", "hedged_return"]].isna().any().any():
        raise ValueError("NaN in the forward returns")
    return panel


@dataclass
class SimResult:
    daily: pd.DataFrame  # gross, net, cost; from the day after the first entry
    turnover: pd.Series  # two-sided traded notional / value, per entry day


def simulate(
    px: pd.DataFrame,
    days: pd.DatetimeIndex,
    targets: dict[pd.Timestamp, list[str]],
    cost_bps: float,
) -> SimResult:
    """Equal-weight book bought at the close of each entry day; weights drift inside the month.

    The cost at an entry reduces the first return after it. The final sale is not charged."""
    marks = px.ffill()
    gross_parts, cost, turnover = [], {}, {}
    held: dict[str, float] = {}
    for d0, d1 in zip(days[:-1], days[1:]):
        names = targets[d0]
        if px.loc[d0, names].isna().any():
            raise ValueError(f"{d0.date()}: a target has no entry price")
        new = {t: 1.0 / len(names) for t in names}
        if not np.isclose(sum(new.values()), 1.0):
            raise ValueError(f"{d0.date()}: weights do not sum to 1")
        turnover[d0] = compute_turnover(held, new)
        window = marks.loc[(marks.index >= d0) & (marks.index <= d1), names]
        rel = window / window.iloc[0]
        value = rel.mean(axis=1)  # equal weight at the entry, then drift
        gross_parts.append(value.pct_change(fill_method=None).iloc[1:])
        cost[window.index[1]] = cost_fraction(turnover[d0], cost_bps)
        end = rel.iloc[-1] / len(names) / value.iloc[-1]
        held = end.to_dict()
    gross = pd.concat(gross_parts)
    c = pd.Series(cost).reindex(gross.index).fillna(0.0)
    daily = pd.DataFrame({"gross": gross, "net": (1 + gross) * (1 - c) - 1, "cost": c})
    if daily.isna().any().any() or daily.index.has_duplicates:
        raise ValueError("NaN or duplicate day in the portfolio return")
    return SimResult(daily, pd.Series(turnover))


def return_stats(r: pd.Series, cash: pd.Series) -> dict:
    """Annual return, volatility, excess Sharpe and maximum drawdown of a daily return series."""
    wealth = (1 + r).cumprod()
    peak = np.maximum(wealth.cummax(), 1.0)
    return {
        "cagr": float(wealth.iloc[-1] ** (252 / len(r)) - 1),
        "ann_vol": float(r.std(ddof=1) * np.sqrt(252)),
        "sharpe": te.excess_sharpe(r, cash),
        "max_drawdown": float((wealth / peak - 1).min()),
    }


def study_verdict(p: str, x1: str, x2: str) -> str:
    """Spec §5: PASS needs the portfolio test AND at least one cross-sectional test."""
    if p == V.INCONCLUSIVE or (x1 == V.INCONCLUSIVE and x2 == V.INCONCLUSIVE):
        return V.INCONCLUSIVE
    return V.PASS if p == V.PASS and V.PASS in (x1, x2) else V.FAIL
