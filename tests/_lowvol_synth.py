"""Synthetic price store for the low-volatility claim test (same layout and schema as the real one)."""

from pathlib import Path

import numpy as np
import pandas as pd


def write(base: Path, sub: str, t: str, s: pd.Series) -> None:
    cols = pd.MultiIndex.from_tuples([("Adj Close", t), ("Close", t)])
    df = pd.DataFrame(
        np.column_stack([s.values, s.values]), index=s.index, columns=cols
    )
    df.index.name = "Date"
    path = base / sub / "prices" if sub else base / "prices"
    path.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path / f"{t}.parquet")


def build(
    base: Path,
    planted: float = 0.0,
    n: int = 110,
    seed: int = 0,
    betas: tuple[float, float] = (1.0, 1.0),
) -> None:
    """n stocks with beta from `betas` (straight line, least to most volatile) and own volatility 0.2 %..3 % a day. `planted` = extra daily return of
    the least volatile stock; it falls in a straight line to -planted for the most volatile one."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2015-01-02", "2026-06-05")
    mkt = rng.normal(0.0004, 0.01, len(days))
    write(base, "ts", "SPY", pd.Series(100 * np.cumprod(1 + mkt), index=days))
    for i, sig in enumerate(np.linspace(0.002, 0.03, n)):
        extra = planted * (1 - 2 * i / (n - 1))
        beta = betas[0] + (betas[1] - betas[0]) * i / (n - 1)
        r = beta * mkt + extra + rng.normal(0, sig, len(days))
        write(base, "", f"S{i:03d}", pd.Series(50 * np.cumprod(1 + r), index=days))
    rates = base / "exit" / "rates"
    rates.mkdir(parents=True, exist_ok=True)
    d = pd.bdate_range("2014-01-02", "2026-06-30")
    pd.DataFrame({"DTB3": np.full(len(d), 2.0)}, index=d).to_parquet(
        rates / "DTB3.parquet"
    )
