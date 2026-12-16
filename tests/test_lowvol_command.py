"""Low-volatility claim test: runner, gates on planted data, CLI and README command."""

import json
import subprocess
import sys
from argparse import Namespace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.research import lowvol_command as lc
import _lowvol_synth as synth

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def stores(tmp_path_factory):
    root = tmp_path_factory.mktemp("lowvol")
    synth.build(root / "planted", planted=0.0010, seed=3)
    synth.build(root / "null", planted=0.0, seed=4)
    synth.build(root / "betas", planted=0.0, seed=5, betas=(0.4, 1.8))
    return root


def _run(base, out, monkeypatch, probe=False):
    monkeypatch.setattr(lc, "N_BOOT", 200)
    return lc.run_lowvol_eval(
        Namespace(base_dir=str(base), export=str(out), probe=probe)
    )


def test_locked_settings():
    assert (lc.FIRST_ENTRY, lc.LAST_ENTRY) == ("2016-01", "2026-04")
    assert (lc.N_STOCKS, lc.COST_BPS, lc.QUANTILES, lc.MIN_NAMES) == (10, 10.0, 10, 10)
    assert (lc.N_BOOT, lc.SEED) == (10_000, 42)
    assert lc.P_GATE == pytest.approx(0.05 / 3)
    assert lc.T_GATE == pytest.approx(2.394, abs=5e-4)


def test_planted_effect_passes_and_artifact_is_complete(stores, tmp_path, monkeypatch):
    res = _run(stores / "planted", tmp_path, monkeypatch)
    d = res.data
    assert (d["X1"]["verdict"], d["X2"]["verdict"], d["P"]["verdict"]) == ("PASS",) * 3
    assert d["verdict"] == "PASS"
    assert d["n_periods"] == 124
    files = list(tmp_path.glob("lowvol-eval-*.json"))
    assert len(files) == 1
    saved = json.loads(files[0].read_text())  # strict: no bare NaN
    assert "NaN" not in files[0].read_text()
    assert len(saved["periods"]) == 124
    assert all(len(p["holdings"]) == 10 for p in saved["periods"])
    assert saved["daily"]["net"] and len(saved["daily"]["net"]) == saved["P"]["n_days"]


def test_no_effect_fails(stores, tmp_path, monkeypatch):
    d = _run(stores / "null", tmp_path, monkeypatch).data
    assert d["X1"]["verdict"] == d["X2"]["verdict"] == "FAIL"
    assert d["P"]["verdict"] == "FAIL"
    assert d["verdict"] == "FAIL"


def test_runner_wiring(stores, tmp_path, monkeypatch):
    """Each gate reads the right series. Betas 0.4..1.8 make raw and hedged returns differ."""
    d = _run(stores / "betas", tmp_path, monkeypatch).data
    assert d["X1"]["spread_spy_beta"] < -0.8
    assert (
        abs(d["X2"]["spread_spy_beta"]) < 0.6
    )  # 0.6 shrinkage leaves a part of the beta
    for x in ("X1", "X2"):
        assert d[x]["power"]["z_gate"] == lc.T_GATE
        m = d[x]["monthly"]
        net = pd.Series(m["net_spread"])
        assert len(m["date"]) == len(m["ic"]) == len(net) == 124
        gross = pd.Series(m["gross_spread"])
        assert (gross >= net).all() and (gross > net).sum() > 60
        assert d[x]["spread_t"] == pytest.approx(net.mean() / net.std() * 124**0.5)
    s = {k: pd.Series(v) for k, v in d["daily"].items()}
    assert (s["cash"].iloc[1:] > 0).all()

    def sharpe(r):
        x = r - s["cash"]
        return x.mean() / x.std() * 252**0.5

    assert d["P"]["sharpe_strat"] == pytest.approx(sharpe(s["net"]))
    assert d["P"]["sharpe_bench"] == pytest.approx(sharpe(s["spy"]))
    assert sharpe(s["gross"]) > sharpe(s["net"])
    b = d["books"]
    assert d["raw_return_diff_vs_spy"] == pytest.approx(
        b["low-vol 10, net"]["cagr"] - b["SPY"]["cagr"]
    )


def test_panel_file_and_run_record(stores, tmp_path, monkeypatch):
    import hashlib

    d = _run(stores / "null", tmp_path, monkeypatch).data
    panel = next(tmp_path.glob("lowvol-panel-*.parquet"))
    assert hashlib.sha256(panel.read_bytes()).hexdigest() == d["panel"]["sha256"]
    df = pd.read_parquet(panel)
    assert df["date"].nunique() == 124
    assert {"beta", "fwd_return", "hedged_return", "ticker"} <= set(df.columns)
    assert len(d["data"]["files"]) == 112  # 110 stocks, SPY, DTB3
    assert d["run"]["git_commit"] and d["run"]["versions"]["pandas"]


def test_artifact_is_saved_before_the_result_is_printed(stores, tmp_path, monkeypatch):
    def boom(self):
        raise RuntimeError("render")

    monkeypatch.setattr(lc.LowVolResult, "render", boom)
    with pytest.raises(RuntimeError):
        _run(stores / "null", tmp_path, monkeypatch)
    assert list(tmp_path.glob("lowvol-eval-*.json"))


@pytest.mark.parametrize(
    "gate,t,want",
    [
        ("PASS", 2.5, "PASS"),
        ("PASS", 2.3, "FAIL"),
        ("PASS", float("nan"), "FAIL"),
        ("FAIL", 9.0, "FAIL"),
        ("INCONCLUSIVE", 9.0, "INCONCLUSIVE"),
    ],
)
def test_mean_spread_condition(gate, t, want):
    assert lc.cross_section_verdict(gate, t) == want


def test_future_prices_do_not_change_earlier_holdings(stores):
    inp = lc.load_inputs(stores / "null")
    days = lc.lv.entry_days(inp.px.index, lc.FIRST_ENTRY, lc.LAST_EXIT)
    base = lc.lv.holdings(inp.px, inp.spy, days, lc.N_STOCKS)
    cut = days[60]
    px = inp.px.copy()
    rng = np.random.default_rng(0)
    px.loc[px.index >= cut] *= rng.uniform(0.2, 5, px.loc[px.index >= cut].shape)
    after = lc.lv.holdings(px, inp.spy, days, lc.N_STOCKS)
    early = [d for d in days[:-1] if d <= cut]
    assert all(base[d] == after[d] for d in early)
    assert any(base[d] != after[d] for d in days[:-1] if d > cut)


def test_probe_prints_counts_only(stores, tmp_path, monkeypatch, capsys):
    assert _run(stores / "null", tmp_path, monkeypatch, probe=True) is None
    out = capsys.readouterr().out
    assert "eligible" in out and "124" in out
    for word in ("Sharpe", "alpha", "IC", "VERDICT"):
        assert word not in out
    assert not list(tmp_path.glob("*.json"))


def test_bad_price_stops_the_run(tmp_path, stores):
    import shutil

    base = tmp_path / "bad"
    shutil.copytree(stores / "null", base)
    p = base / "prices" / "S005.parquet"
    df = pd.read_parquet(p)
    df.iloc[500, 0] = -1.0
    df.to_parquet(p)
    with pytest.raises(ValueError, match="S005"):
        lc.load_inputs(base)


def test_unsorted_raw_dates_stop_the_run(tmp_path, stores):
    import shutil

    base = tmp_path / "unsorted"
    shutil.copytree(stores / "null", base)
    p = base / "prices" / "S005.parquet"
    df = pd.read_parquet(p)
    df.iloc[::-1].to_parquet(p)
    with pytest.raises(ValueError, match="S005.*ascending"):
        lc.load_inputs(base)


def test_too_few_names_stops_the_run(tmp_path, monkeypatch):
    synth.build(tmp_path / "s", n=20)
    with pytest.raises(ValueError, match="eligible"):
        _run(tmp_path / "s", tmp_path, monkeypatch)


def test_missing_store_is_a_clear_error(tmp_path):
    with pytest.raises(ValueError, match="no price files"):
        lc.load_inputs(tmp_path)


def test_cli_help_and_readme_command():
    out = subprocess.run(
        [sys.executable, "main.py", "lowvol-eval", "--help"],
        cwd=REPO,
        capture_output=True,
        text=True,
    )
    assert out.returncode == 0
    assert "2026-12-16-low-volatility-claim-design.md" in out.stdout
    readme = (REPO / "README.md").read_text()
    assert "uv run ./main.py lowvol-eval" in readme


def test_cli_probe_runs(stores):
    out = subprocess.run(
        [
            sys.executable,
            "main.py",
            "lowvol-eval",
            "--probe",
            "--base-dir",
            str(stores / "null"),
        ],
        cwd=REPO,
        capture_output=True,
        text=True,
    )
    assert out.returncode == 0, out.stderr
    assert "eligible" in out.stdout
