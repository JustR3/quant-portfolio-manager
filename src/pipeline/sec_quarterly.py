"""Quarterly point-in-time fundamentals from SEC companyfacts for the iter-6 PEAD study.

Separate, additive sibling of sec_fundamentals: keeps Q1/Q2/Q3/FY rows (with fiscal_period) for a
minimal field set, cached per ticker under data/historical/fundamentals_sec_q/ — the phase #2/#3
FY-only cache is untouched and stays reproducible.

Schema: (field, period_end, period_start, fiscal_period, filed, value, concept). `concept` is the
XBRL concept each row came from: the walk below can source a ticker's FY row from one concept and
its Q1-Q3 rows from another. INFORMATION only: the duration-check tool reports mismatches and
nothing else reads it. The harness consumes FIRST-filed values only (as-first-reported; see
pead_events.first_filed).

Spec: docs/superpowers/specs/2026-06-10-pead-event-drift-design.md §2.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from src.pipeline.sec_fundamentals import (
    CONCEPT_MAP,
    start_or_nat,
    duration_mask,
    valid_dates_mask,
)

QUARTERLY_CONCEPT_MAP = {
    # ProfitLoss fallback: some filers (e.g. CMI, IRM) switched tags ~2011; probe-driven,
    # availability-only addition (no returns seen) — standard NCI-inclusive proxy.
    "net_income": ["us-gaap:NetIncomeLoss", "us-gaap:ProfitLoss"],
    "revenue": CONCEPT_MAP["revenue"],
}
KEEP_PERIODS = {"Q1", "Q2", "Q3", "FY"}
SEC_FUND_Q_DIR = Path("data/historical/fundamentals_sec_q")
COLUMNS = [
    "field",
    "period_end",
    "period_start",
    "fiscal_period",
    "filed",
    "value",
    "concept",
]


def cache_path(ticker: str, base_dir: Path = SEC_FUND_Q_DIR) -> Path:
    return Path(base_dir) / f"{ticker}.parquet"


def load_facts_q(
    ticker: str, base_dir: Path = SEC_FUND_Q_DIR
) -> Optional[pd.DataFrame]:
    p = cache_path(ticker, base_dir)
    return pd.read_parquet(p) if p.exists() else None


def fetch_facts_quarterly(ticker: str) -> pd.DataFrame:
    """Fetch filed-stamped quarterly+FY facts for QUARTERLY_CONCEPT_MAP via edgartools.

    Same concept-priority walk as sec_fundamentals.fetch_facts, but KEEPS fiscal_period in
    {Q1, Q2, Q3, FY} and stores it (Q4 is imputed downstream from FY minus siblings).
    Q1-Q3 facts must span ~3 months and FY ~12 months (sec_fundamentals.duration_mask): the
    6-/9-month YTD values a 10-Q also reports under the same key are dropped, never kept by
    row order.
    """
    from edgar import Company  # local import: heavy dep, keeps module import light

    facts_obj = Company(ticker).facts
    if facts_obj is None:  # filer has no XBRL company facts (e.g. a fund)
        raise ValueError(f"{ticker}: no SEC company facts")
    rows = []
    for field, concepts in QUARTERLY_CONCEPT_MAP.items():
        seen = (
            set()
        )  # (period_end, fiscal_period, filed) taken by a higher-priority concept
        for concept in concepts:
            # The query runs in memory; an absent concept gives an EMPTY frame (edgartools
            # never raises for that). Any exception here is a bug: let it reach the cache
            # builder, which reports the ticker as failed and skips the write.
            df = facts_obj.query().by_concept(concept, exact=True).to_dataframe()
            if df is None or len(df) == 0 or "fiscal_period" not in df.columns:
                continue
            numeric = pd.to_numeric(df["numeric_value"], errors="coerce")
            sub = df[np.isfinite(numeric)]
            sub = sub[sub["fiscal_period"].isin(KEEP_PERIODS)]
            sub = sub[duration_mask(sub, field)]
            sub = sub[valid_dates_mask(sub, field)]
            for _, r in sub.iterrows():
                pe = pd.Timestamp(r["period_end"])
                fd = pd.Timestamp(r["filing_date"])
                fp = str(r["fiscal_period"])
                key = (pe, fp, fd)
                if key in seen:
                    continue
                seen.add(key)
                rows.append(
                    {
                        "field": field,
                        "period_end": pe,
                        "period_start": start_or_nat(r.get("period_start")),
                        "fiscal_period": fp,
                        "filed": fd,
                        "value": float(r["numeric_value"]),
                        "concept": concept,
                    }
                )
    return pd.DataFrame(rows, columns=COLUMNS).astype(
        {
            "period_end": "datetime64[ns]",
            "period_start": "datetime64[ns]",
            "filed": "datetime64[ns]",
            "value": "float",
        }
    )
