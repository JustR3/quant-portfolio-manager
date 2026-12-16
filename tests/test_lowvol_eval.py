"""Low-volatility claim test: pure functions. Spec: docs/superpowers/specs/2026-12-16-*.md."""

import numpy as np
import pandas as pd
import pytest

from src.research import lowvol_eval as lv

CAL = pd.bdate_range("2015-01-02", "2016-12-30")


def _prices(n=14, seed=1, cal=CAL):
    rng = np.random.default_rng(seed)
    mkt = rng.normal(0.0004, 0.01, len(cal))
    spy = pd.Series(100 * np.cumprod(1 + mkt), index=cal)
    px = pd.DataFrame(
        {
            f"T{i:02d}": 20
            * np.cumprod(
                1 + (0.4 + 0.1 * i) * mkt + rng.normal(0, 0.002 + 0.001 * i, len(cal))
            )
            for i in range(n)
        },
        index=cal,
    )
    return px, spy


# --- clock ---------------------------------------------------------------------------------


def test_entry_days_are_last_trading_day_of_each_month():
    cal = pd.DatetimeIndex(
        [
            "2016-01-28",
            "2016-01-29",
            "2016-02-01",
            "2016-02-26",
            "2016-03-31",
            "2016-04-01",
        ]
    )
    got = lv.entry_days(cal, "2016-01", "2016-03")
    assert list(got) == list(pd.to_datetime(["2016-01-29", "2016-02-26", "2016-03-31"]))


def test_entry_days_fails_on_a_missing_month():
    with pytest.raises(ValueError, match="2016-02"):
        lv.entry_days(
            pd.DatetimeIndex(["2016-01-29", "2016-03-31"]), "2016-01", "2016-03"
        )


# --- signal --------------------------------------------------------------------------------


def test_signal_matches_hand_computation():
    px, spy = _prices()
    e = CAL[300]
    sig = lv.signal_at(px, spy, e)
    r = px["T03"].iloc[47:300].pct_change().iloc[1:]  # 253 closes, the last one at t-1
    m = spy.iloc[47:300].pct_change().iloc[1:]
    assert len(r) == 252
    assert sig.loc["T03", "vol"] == pytest.approx(r.std(ddof=1), rel=1e-12)
    ols = np.cov(r, m, ddof=1)[0, 1] / m.var(ddof=1)
    assert sig.loc["T03", "beta"] == pytest.approx(0.6 * ols + 0.4, rel=1e-10)


@pytest.mark.parametrize("seed", range(10))
def test_signal_ignores_everything_from_the_entry_day_on(seed):
    """Truncation test: new prices from the entry day on do not change the signal."""
    px, spy = _prices(seed=seed)
    rng = np.random.default_rng(seed)
    k = int(rng.integers(260, len(CAL) - 1))
    base = lv.signal_at(px, spy, CAL[k])

    cut = lv.signal_at(px.iloc[: k + 1], spy.iloc[: k + 1], CAL[k])
    pd.testing.assert_frame_equal(base, cut)

    px2, spy2 = px.copy(), spy.copy()
    px2.iloc[k:] *= rng.uniform(0.2, 5.0, px2.iloc[k:].shape)
    spy2.iloc[k:] *= rng.uniform(0.2, 5.0, len(spy2) - k)
    changed = lv.signal_at(px2, spy2, CAL[k])
    pd.testing.assert_frame_equal(base, changed)
    assert lv.select_lowest(base, 10) == lv.select_lowest(changed, 10)


def test_the_last_close_before_entry_does_change_the_signal():
    """The truncation test has teeth: the bar at t-1 is inside the window."""
    px, spy = _prices()
    px2 = px.copy()
    px2.iloc[299, 3] *= 1.5
    a, b = lv.signal_at(px, spy, CAL[300]), lv.signal_at(px2, spy, CAL[300])
    assert a.loc["T03", "vol"] != b.loc["T03", "vol"]


def test_eligibility_rules():
    px, spy = _prices()
    px = px.copy()
    px.iloc[300, 0] = np.nan  # T00: no bar on the entry day
    px.iloc[100, 1] = np.nan  # T01: 1 missing bar = 2 missing returns -> 250, eligible
    px.iloc[[100, 150], 2] = np.nan  # T02: 248 returns -> not eligible
    px["T03"] = 10.0  # zero volatility
    sig = lv.signal_at(px, spy, CAL[300])
    assert "T01" in sig.index
    assert not {"T00", "T02", "T03"} & set(sig.index)


def test_signal_needs_a_full_window():
    px, spy = _prices()
    with pytest.raises(ValueError, match="253"):
        lv.signal_at(px, spy, CAL[252])
    lv.signal_at(px, spy, CAL[253])


def test_select_lowest_breaks_ties_by_ticker():
    sig = pd.DataFrame({"vol": [0.2, 0.1, 0.1, 0.3]}, index=["A", "C", "B", "D"])
    assert lv.select_lowest(sig, 3) == ["B", "C", "A"]
    with pytest.raises(ValueError, match="eligible"):
        lv.select_lowest(sig, 5)


# --- panel ---------------------------------------------------------------------------------


def test_panel_returns_and_hedge():
    px, spy = _prices()
    days = lv.entry_days(CAL, "2016-01", "2016-04")
    rf = pd.Series(0.0001, index=CAL)
    panel = lv.build_panel(px, spy, rf, days)
    assert sorted(panel["date"].unique()) == list(
        days[:-1]
    )  # the last day is only an exit
    row = panel[(panel["date"] == days[1]) & (panel["ticker"] == "T05")].iloc[0]
    r = px["T05"][days[2]] / px["T05"][days[1]] - 1
    m = spy[days[2]] / spy[days[1]] - 1
    held = ((CAL > days[1]) & (CAL <= days[2])).sum()
    c = 1.0001**held - 1
    sig = lv.signal_at(px, spy, days[1]).loc["T05"]
    assert row["fwd_return"] == pytest.approx(r)
    assert row["hedged_return"] == pytest.approx((r - c) - sig["beta"] * (m - c))
    assert row["low_volatility_raw"] == pytest.approx(-sig["vol"])


def test_panel_keeps_last_price_when_data_ends_in_the_month():
    px, spy = _prices()
    days = lv.entry_days(CAL, "2016-01", "2016-03")
    px = px.copy()
    stop = CAL[CAL.get_loc(days[0]) + 5]
    px.loc[px.index > stop, "T05"] = np.nan
    panel = lv.build_panel(px, spy, pd.Series(0.0, index=CAL), days)
    t05 = panel[panel["ticker"] == "T05"]
    assert list(t05["date"]) == [days[0]]  # not eligible at the next entry
    assert t05["fwd_return"].iloc[0] == pytest.approx(
        px["T05"][stop] / px["T05"][days[0]] - 1
    )


# --- portfolio -----------------------------------------------------------------------------


def test_simulate_by_hand():
    cal = pd.bdate_range("2016-01-28", periods=6)
    px = pd.DataFrame(
        {
            "A": [1.0, 1.0, 1.2, 1.2, 1.2, 1.32],
            "B": [1.0, 1.0, 1.0, 1.0, 1.0, 1.0],
            "C": [1.0, 2.0, 2.0, 2.0, 2.0, 1.0],
        },
        index=cal,
    )
    days = pd.DatetimeIndex([cal[1], cal[3], cal[5]])
    out = lv.simulate(px, days, {cal[1]: ["A", "B"], cal[3]: ["B", "C"]}, cost_bps=10)
    d = out.daily
    assert list(d.index) == list(cal[2:])
    # first purchase: turnover 1 -> cost 0.001 on the first return after the entry
    assert d["gross"].iloc[0] == pytest.approx(0.10)
    assert d["net"].iloc[0] == pytest.approx(1.10 * 0.999 - 1)
    assert d["net"].iloc[1] == pytest.approx(0.0)
    # drifted weights A 0.6/1.1, B 0.5/1.1 -> B 0.5, C 0.5
    turn = 0.6 / 1.1 + abs(0.5 - 0.5 / 1.1) + 0.5
    assert out.turnover.tolist() == pytest.approx([1.0, turn])
    assert d["net"].iloc[2] == pytest.approx(-turn * 0.001)
    # last day: C halves -> -25 %; the final sale is free
    assert d["gross"].iloc[3] == pytest.approx(-0.25)
    assert d["net"].iloc[3] == pytest.approx(-0.25)


def test_weights_drift_inside_a_month():
    cal = pd.bdate_range("2016-01-28", periods=3)
    px = pd.DataFrame({"A": [1.0, 2.0, 4.0], "B": [1.0, 1.0, 1.0]}, index=cal)
    out = lv.simulate(px, pd.DatetimeIndex([cal[0], cal[2]]), {cal[0]: ["A", "B"]}, 0)
    assert out.daily["gross"].tolist() == pytest.approx([0.5, 5 / 3 - 1])
    assert (1 + out.daily["gross"]).prod() == pytest.approx(2.5)


def test_simulate_rejects_a_stock_without_an_entry_price():
    cal = pd.bdate_range("2016-01-28", periods=3)
    px = pd.DataFrame({"A": [np.nan, 2.0, 4.0]}, index=cal)
    with pytest.raises(ValueError, match="entry price"):
        lv.simulate(px, pd.DatetimeIndex([cal[0], cal[2]]), {cal[0]: ["A"]}, 0)


def test_return_stats():
    idx = pd.bdate_range("2016-01-01", periods=252)
    r = pd.Series(0.0, index=idx)
    r.iloc[0], r.iloc[1] = 0.10, -0.20
    s = lv.return_stats(r, pd.Series(0.0, index=idx))
    assert s["cagr"] == pytest.approx(1.1 * 0.8 - 1)
    assert s["max_drawdown"] == pytest.approx(-0.20)


# --- verdict -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "p,x1,x2,want",
    [
        ("PASS", "PASS", "FAIL", "PASS"),
        ("PASS", "FAIL", "PASS", "PASS"),
        ("PASS", "PASS", "PASS", "PASS"),
        ("PASS", "FAIL", "FAIL", "FAIL"),
        ("FAIL", "PASS", "PASS", "FAIL"),
        ("PASS", "INCONCLUSIVE", "FAIL", "FAIL"),
        ("PASS", "INCONCLUSIVE", "PASS", "PASS"),
        ("PASS", "INCONCLUSIVE", "INCONCLUSIVE", "INCONCLUSIVE"),
        ("FAIL", "INCONCLUSIVE", "INCONCLUSIVE", "INCONCLUSIVE"),
        ("INCONCLUSIVE", "PASS", "PASS", "INCONCLUSIVE"),
    ],
)
def test_study_verdict(p, x1, x2, want):
    assert lv.study_verdict(p, x1, x2) == want
