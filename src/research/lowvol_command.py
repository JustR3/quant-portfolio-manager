"""Runner for claim test #8, the low-volatility anomaly: load -> contracts -> X1, X2, P -> report.

Every constant below comes from the locked spec. Do not change any of them.
Spec: docs/superpowers/specs/2026-12-16-low-volatility-claim-design.md.
"""

from __future__ import annotations

import hashlib
import json
import math
import platform
import subprocess
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from src.pipeline import historical_store as hstore
from src.research import lowvol_eval as lv
from src.research import power as pw
from src.research import results as R
from src.research import signal_eval as se
from src.research import ts_command as tc
from src.research import ts_eval as te
from src.research import verdict as V
from src.research.exit2b_rates import daily_rf, load_tbill

SPEC = "docs/superpowers/specs/2026-12-16-low-volatility-claim-design.md"
BASE = Path("data/historical")
PRICE_START = "2015-01-02"
FIRST_ENTRY, LAST_ENTRY, LAST_EXIT = "2016-01", "2026-04", "2026-05"
N_STOCKS = 10
COST_BPS = 10.0
QUANTILES, MIN_NAMES = 10, 10
MIN_ELIGIBLE = 100  # data contract: names per entry day
K_TESTS = 3
T_GATE = R.bonferroni_t_gate(K_TESTS)
P_GATE = 0.05 / K_TESTS
N_BOOT, SEED = 10_000, 42
TESTS = ("X1", "X2", "P")


@dataclass
class Inputs:
    px: pd.DataFrame
    spy: pd.Series
    cash: pd.Series
    hashes: dict[str, str]  # per input file
    ends_early: dict[str, str]


def _load(base: Path, name: str) -> pd.Series:
    # load_prices sorts the dates, so the order is checked on the raw index.
    raw = pd.read_parquet(base / "prices" / f"{name}.parquet").index
    if not (raw.is_unique and raw.is_monotonic_increasing):
        raise ValueError(f"{name}: dates must be ascending and unique")
    s = hstore.load_prices(name, "Adj Close", base)
    if s is None or s.empty:
        raise ValueError(f"{name}: no usable Adj Close data")
    if not (np.isfinite(s.to_numpy(float)).all() and (s > 0).all()):
        raise ValueError(f"{name}: prices must be finite and > 0")
    return s


def load_inputs(base: Path) -> Inputs:
    """Read-only load of stocks, SPY and cash on the SPY calendar, with the spec §2 contracts."""
    files = sorted((base / "prices").glob("*.parquet"))
    if not files:
        raise ValueError(f"no price files in {base / 'prices'} (use --base-dir)")
    spy_path = base / "ts" / "prices" / "SPY.parquet"
    bill_path = base / "exit" / "rates" / "DTB3.parquet"
    for p in (spy_path, bill_path):
        if not p.exists():
            raise ValueError(f"missing {p}")

    spy = _load(base / "ts", "SPY")
    exit_day = lv.entry_days(spy.index, LAST_EXIT, LAST_EXIT)[0]
    spy = spy[(spy.index >= PRICE_START) & (spy.index <= exit_day)]
    cal = spy.index

    cols, ends_early = {}, {}
    for f in files:
        s = _load(base, f.stem)
        s = s[(s.index >= cal[0]) & (s.index <= cal[-1])]
        extra = s.index.difference(cal)
        if len(extra):
            raise ValueError(f"{f.stem}: {len(extra)} bars are not SPY trading days")
        if len(s) and s.index[-1] < cal[-1]:
            ends_early[f.stem] = str(s.index[-1].date())
        cols[f.stem] = s
    px = pd.DataFrame(cols).reindex(cal)

    hashes = {
        str(f.relative_to(base)): hashlib.sha256(f.read_bytes()).hexdigest()
        for f in [*files, spy_path, bill_path]
    }
    cash = daily_rf(load_tbill(bill_path, str(cal[-1].date())), cal)
    return Inputs(px, spy, cash, hashes, ends_early)


def _ols_beta(y: pd.Series, x: pd.Series) -> float:
    return float(np.cov(y, x, ddof=1)[0, 1] / np.var(x, ddof=1))


def cross_section_verdict(gate: str, spread_t: float) -> str:
    """Spec Amendment 1: a signal-eval PASS also needs the t of the mean net spread >= T_GATE."""
    return V.FAIL if gate == V.PASS and not (spread_t >= T_GATE) else gate


def _cross_section(panel: pd.DataFrame, name: str, ret_col: str) -> dict:
    """One signal-eval gate on `ret_col`, plus the realised SPY beta of its long-short spread."""
    col = "low_volatility_raw"
    p = panel.assign(fwd_return=panel[ret_col])
    out = asdict(
        R.evaluate_factor(
            p,
            name,
            q=QUANTILES,
            min_names=MIN_NAMES,
            frequency="monthly",
            horizon_months=1,
            cost_bps=COST_BPS,
            t_gate=T_GATE,
            col=col,
            expected_sign=1,
        )
    )
    spread = se.long_short_gross(p, col, QUANTILES, MIN_NAMES)
    mkt = panel.groupby("date")["spy_excess"].first().reindex(spread.index)
    out["spread_spy_beta"] = _ols_beta(spread, mkt)
    net = se.long_short_net(p, col, QUANTILES, MIN_NAMES, COST_BPS)
    a, s = te.newey_west_alpha_se(net, mkt, lags=3)
    out["spread_alpha_vs_spy"] = {
        "alpha_ann": a * 12,
        "nw_t": a / s if s > 0 else float("nan"),
    }
    out["spread_t"] = float(net.mean() / net.std(ddof=1) * np.sqrt(len(net)))
    out["signal_eval_verdict"] = out["verdict"]
    out["verdict"] = cross_section_verdict(out["verdict"], out["spread_t"])
    out["passed"] = out["verdict"] == V.PASS
    out["monthly"] = {
        "date": [str(d.date()) for d in spread.index],
        "ic": se.rank_ic(p, col).reindex(spread.index).tolist(),
        "gross_spread": spread.tolist(),
        "net_spread": net.tolist(),
        "spy_excess": mkt.tolist(),
    }
    return out


def _alpha(x: pd.Series, b: pd.Series, cash: pd.Series, z_gate: float) -> dict:
    """Annualised CAPM-style alpha of x on b with a Newey-West SE (report-only)."""
    a, s = te.newey_west_alpha_se(x - cash, b - cash)
    block = pw.power_block(a, s, z_gate, pw.REF_TS_ALPHA_ANN, scale=pw.TRADING_DAYS)
    return {
        "alpha_ann": a * pw.TRADING_DAYS,
        "nw_t": a / s if s > 0 else float("nan"),
        "beta": _ols_beta(x - cash, b - cash),
        **block,
    }


def _clean(x):
    """JSON-safe copy: NaN/inf -> None, numpy scalars -> Python, dates -> ISO text."""
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if isinstance(x, (int, np.integer)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return float(x) if math.isfinite(x) else None
    if isinstance(x, pd.Timestamp):
        return str(x.date())
    return x


@dataclass
class LowVolResult:
    data: dict
    rules: list = field(default_factory=list)  # read by main._exit_if_inconclusive
    panel: pd.DataFrame | None = None

    def render(self) -> str:
        d = self.data
        L = [
            f"LOW-VOLATILITY CLAIM TEST — {d['n_periods']} months, entries {d['first_entry'].date()}"
            f"..{d['last_entry'].date()}, eligible names {d['eligible'][0]}..{d['eligible'][1]}",
            f"bars: X1/X2 |t| >= {T_GATE:.3f}; P p < {P_GATE:.4f} (k={K_TESTS})",
            "",
        ]
        for name, label in (("X1", "raw return"), ("X2", "beta-hedged return")):
            x = d[name]
            L += [
                f"{name} {label}: {x['verdict']}",
                f"  rank IC {x['ic']['mean_ic']:+.4f}  t {x['ic']['t_stat']:+.2f}  "
                f"monotone {x['monotonic']}  net L-S {x['net_spread']['ann_mean']:+.2%}/yr "
                f"(Sharpe {x['net_spread']['sharpe']:+.2f}, gross "
                f"{x['gross_spread']['ann_mean']:+.2%}/yr)  SPY beta {x['spread_spy_beta']:+.2f}",
                f"  t of the mean net spread {x['spread_t']:+.2f}; spread alpha vs SPY "
                f"{x['spread_alpha_vs_spy']['alpha_ann']:+.2%}/yr "
                f"(NW-t {x['spread_alpha_vs_spy']['nw_t']:+.2f}); "
                f"signal-eval gate alone: {x['signal_eval_verdict']}",
                f"  {pw.render_power(x['power'])}",
            ]
        p = d["P"]
        L += [
            f"P {N_STOCKS}-stock portfolio: {p['verdict']}",
            f"  net Sharpe {p['sharpe_strat']:+.2f} vs SPY {p['sharpe_bench']:+.2f}  sub-windows "
            f"{sum(p['sub_dominance'])}/3  alpha {d['alpha_vs_spy']['alpha_ann']:+.2%}/yr  "
            f"beta {p['beta']:.2f}  p_boot {p['p_boot']:.4f}  NW-t {p['nw_t']:+.2f}",
            f"  {pw.render_power(p['power'])}  (alpha per year)",
            f"  alpha vs the equal-weight book {d['alpha_vs_ew']['alpha_ann']:+.2%}/yr "
            f"(NW-t {d['alpha_vs_ew']['nw_t']:+.2f})",
            "",
            f"{'book':22}{'return/yr':>10}{'vol':>8}{'Sharpe':>8}{'max DD':>9}",
        ]
        for k, s in d["books"].items():
            L.append(
                f"{k:22}{s['cagr']:>10.2%}{s['ann_vol']:>8.2%}{s['sharpe']:>8.2f}"
                f"{s['max_drawdown']:>9.2%}"
            )
        L += [
            f"raw return, portfolio minus SPY: {d['raw_return_diff_vs_spy']:+.2%}/yr",
            f"turnover {d['turnover_per_year']:.2f}x/yr (two-sided), cost "
            f"{d['cost_per_year']:.2%}/yr",
            f"held most often: {d['most_held']}",
            "",
            f"STUDY VERDICT: {d['verdict']}",
        ]
        return "\n".join(L)


def evaluate(inp: Inputs) -> LowVolResult:
    days = lv.entry_days(inp.px.index, FIRST_ENTRY, LAST_EXIT)
    panel = lv.build_panel(inp.px, inp.spy, inp.cash, days)
    x1 = _cross_section(panel, "X1", "fwd_return")
    x2 = _cross_section(panel, "X2", "hedged_return")

    low = lv.holdings(inp.px, inp.spy, days, N_STOCKS)
    everyone = lv.holdings(inp.px, inp.spy, days, None)
    sim = lv.simulate(inp.px, days, low, COST_BPS)
    ew = lv.simulate(inp.px, days, everyone, COST_BPS)
    idx = sim.daily.index
    bench = inp.spy.pct_change(fill_method=None).reindex(idx)
    cash = inp.cash.reindex(idx)
    if bench.isna().any() or cash.isna().any():
        raise ValueError("SPY or cash does not cover the portfolio window")
    years = len(idx) / 252
    net = sim.daily["net"]
    p = tc._metrics(
        "low_vol_10",
        net,
        bench,
        cash,
        idx,
        sim.turnover.sum(),
        sim.daily["cost"].sum(),
        N_BOOT,
        SEED,
        P_GATE,
    )
    z_p = pw.z_for_one_sided_p(P_GATE)
    counts = panel.groupby("date").size()
    vol = panel.set_index(["date", "ticker"])["low_volatility_raw"]
    books = {
        "low-vol 10, net": lv.return_stats(net, cash),
        "low-vol 10, gross": lv.return_stats(sim.daily["gross"], cash),
        "SPY": lv.return_stats(bench, cash),
        "equal weight, net": lv.return_stats(ew.daily["net"], cash),
        "equal weight, gross": lv.return_stats(ew.daily["gross"], cash),
    }
    data = {
        "spec": SPEC,
        "verdict": lv.study_verdict(p["verdict"], x1["verdict"], x2["verdict"]),
        "n_periods": len(days) - 1,
        "first_entry": days[0],
        "last_entry": days[-2],
        "last_exit": days[-1],
        "eligible": [int(counts.min()), int(counts.max())],
        "params": {
            "lookback": lv.LOOKBACK,
            "min_returns": lv.MIN_RETURNS,
            "beta_shrink": lv.BETA_SHRINK,
            "n_stocks": N_STOCKS,
            "cost_bps": COST_BPS,
            "quantiles": QUANTILES,
            "min_names": MIN_NAMES,
            "k_tests": K_TESTS,
            "t_gate": T_GATE,
            "p_gate": P_GATE,
            "n_boot": N_BOOT,
            "seed": SEED,
        },
        "data": {
            "files": inp.hashes,
            "n_stocks": inp.px.shape[1],
            "ends_early": inp.ends_early,
        },
        "X1": x1,
        "X2": x2,
        "P": p,
        "alpha_vs_spy": _alpha(net, bench, cash, z_p),
        "alpha_vs_ew": _alpha(net, ew.daily["net"], cash, z_p),
        "ew_alpha_vs_spy": _alpha(ew.daily["net"], bench, cash, z_p),
        "books": books,
        "raw_return_diff_vs_spy": books["low-vol 10, net"]["cagr"]
        - books["SPY"]["cagr"],
        "turnover_per_year": sim.turnover.sum() / years,
        "cost_per_year": sim.daily["cost"].sum() / years,
        "ew_turnover_per_year": ew.turnover.sum() / years,
        "ew_cost_per_year": ew.daily["cost"].sum() / years,
        "most_held": Counter(t for v in low.values() for t in v).most_common(15),
        "periods": [
            {
                "entry": d,
                "holdings": low[d],
                "ann_vol": [-vol[(d, t)] * np.sqrt(252) for t in low[d]],
                "turnover": sim.turnover[d],
                "eligible": int(counts[d]),
            }
            for d in days[:-1]
        ],
        "daily": {
            "date": [str(d.date()) for d in idx],
            "net": net.tolist(),
            "gross": sim.daily["gross"].tolist(),
            "spy": bench.tolist(),
            "equal_weight_gross": ew.daily["gross"].tolist(),
            "equal_weight_net": ew.daily["net"].tolist(),
            "cash": cash.tolist(),
        },
    }
    rules = [{"rule": k, "verdict": data[k]["verdict"]} for k in TESTS]
    rules.append({"rule": "study", "verdict": data["verdict"]})
    return LowVolResult(data, rules, panel)


def _run_record() -> dict:
    """Commit, uncommitted tracked changes and versions, so the run can be repeated."""
    root = Path(__file__).resolve().parents[2]

    def git(*a) -> str:
        r = subprocess.run(["git", *a], cwd=root, capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else "unknown"

    return {
        "time": datetime.now().astimezone().isoformat(timespec="seconds"),
        "git_commit": git("rev-parse", "HEAD"),
        "git_changes": git("status", "--porcelain", "--untracked-files=no"),
        "versions": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
        },
    }


def eligible_counts(inp: Inputs) -> pd.Series:
    """Names per entry day; raises if a day is below the spec §2 contract."""
    days = lv.entry_days(inp.px.index, FIRST_ENTRY, LAST_ENTRY)
    n = pd.Series({d: len(lv.signal_at(inp.px, inp.spy, d)) for d in days})
    low = n[n < MIN_ELIGIBLE]
    if len(low):
        raise ValueError(
            f"{low.index[0].date()}: only {low.iloc[0]} eligible names (< {MIN_ELIGIBLE})"
        )
    return n


def run_lowvol_eval(args) -> LowVolResult | None:
    base = Path(getattr(args, "base_dir", None) or BASE).expanduser()
    inp = load_inputs(base)
    n = eligible_counts(inp)
    if getattr(args, "probe", False):
        print(
            f"Data checks passed. {inp.px.shape[1]} files, calendar {inp.px.index[0].date()}.."
            f"{inp.px.index[-1].date()}, {len(n)} entry days, eligible names min {n.min()}, "
            f"max {n.max()}. Data that ends early: {inp.ends_early or 'none'}."
        )
        return None
    export = Path(getattr(args, "export", None) or "data/research")
    export.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    result = evaluate(inp)
    panel_path = export / f"lowvol-panel-{stamp}.parquet"
    result.panel.to_parquet(panel_path, index=False)
    result.data["run"] = _run_record()
    result.data["panel"] = {
        "file": panel_path.name,
        "sha256": hashlib.sha256(panel_path.read_bytes()).hexdigest(),
    }
    out = export / f"lowvol-eval-{stamp}.json"
    out.write_text(json.dumps(_clean(result.data), allow_nan=False, indent=1) + "\n")
    print(result.render())
    print(f"\nSaved JSON artifact to {out}")
    return result
