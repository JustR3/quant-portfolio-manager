"""The public results page must show the published numbers and must not go stale."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tools import build_results_page as page

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def rows():
    return {r["id"]: r for r in page.load_rows()}


def test_committed_page_is_a_fresh_build():
    done = subprocess.run(
        [sys.executable, "tools/build_results_page.py", "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr


def test_check_fails_when_the_page_is_stale(tmp_path, capsys):
    stale = tmp_path / "index.html"
    stale.write_text("old")
    assert page.main(["--check", "--out", str(stale)]) == 1
    assert "stale" in capsys.readouterr().err


def test_every_study_is_present(rows):
    assert {r["study"] for r in rows.values()} == set(range(1, 9))
    assert len(rows) == 22  # 21 signals and rules; the DCA rule has two controls


# Expected values are typed from the published documents, not from the JSON files.
@pytest.mark.parametrize(
    ("row_id", "estimate", "low", "high", "digits"),
    [
        ("momentum", 0.0010, -0.035, 0.037, 3),
        ("value", -0.0165, -0.046, 0.013, 3),
        ("quality", 0.0004, -0.020, 0.021, 3),
        ("gross_profitability", 0.0029, -0.017, 0.022, 3),
        ("net_issuance", -0.0050, -0.026, 0.016, 3),
        ("asset_growth", -0.0017, -0.025, 0.022, 3),
        ("a1_sma", 0.0121, -0.0032, 0.0274, 3),
        ("b2_volfilter", 0.0113, -0.0033, 0.0260, 3),
        ("sue_e_a", 0.0090, -0.0366, 0.0546, 4),
        ("ear_a", -0.0027, -0.0349, 0.0294, 4),
        ("dca_first", 0.00003, -0.00012, 0.00011, 5),
        ("dca_last", 0.00030, 0.00013, 0.00040, 5),
        ("lowvol_x1", -0.043, -0.085, -0.002, 3),
        ("lowvol_x2", -0.021, -0.057, 0.015, 3),
        ("lowvol_p", 0.0039, -0.070, 0.078, 3),
    ],
)
def test_estimates_match_the_published_tables(
    rows, row_id, estimate, low, high, digits
):
    tol = 0.6 * 10**-digits
    r = rows[row_id]
    assert (r["est"], r["lo"], r["hi"]) == pytest.approx((estimate, low, high), abs=tol)


@pytest.mark.parametrize(
    ("row_id", "net"),
    [
        ("momentum", 0.0164),
        ("value", -0.1169),
        ("quality", -0.1023),
        ("gross_profitability", -0.0178),
        ("net_issuance", -0.0869),
        ("asset_growth", 0.00004),
        ("sue_e", -0.0116),
        ("sue_r", -0.0236),
        ("ear", -0.0433),
        ("sue_e_a", 0.0047),
        ("sue_r_a", -0.0184),
        ("ear_a", -0.0071),
        ("lowvol_x1", -0.2681),
        ("lowvol_x2", -0.1868),
    ],
)
def test_net_spreads_match_the_published_tables(rows, row_id, net):
    assert rows[row_id]["net"] == pytest.approx(net, abs=6e-5)


def test_rows_are_valid(rows):
    for r in rows.values():
        assert r["lo"] <= r["est"] <= r["hi"], r["id"]
        assert (ROOT / r["doc"]).is_file(), r["doc"]
        if r["gross"] is not None:
            assert r["gross"] > r["net"], r["id"]


def test_a_passing_verdict_stops_the_build():
    """The page says that nothing passed, so a PASS must never be shown silently."""
    with pytest.raises(ValueError, match="passed"):
        page.require_fail({"id": "x", "verdict": "PASS"})
    with pytest.raises(ValueError, match="passed"):
        page.require_fail({"id": "x", "pass": True})


def test_missing_verdict_or_number_stops_the_build():
    with pytest.raises(ValueError, match="no verdict"):
        page.require_fail({"id": "x"})
    with pytest.raises(ValueError, match="net is not finite"):
        page._row(1, "x", "x", est=0.0, lo=0.0, hi=0.0, net=float("nan"))


def test_published_power_matches_the_power_document():
    text = (
        ROOT / "docs/research/2026-09-26-harness-power-and-positive-controls.md"
    ).read_text()
    labels = {
        "a1_sma": "#4 A1 SMA",
        "b1_voltarget": "#4 B1 vol-target",
        "b2_volfilter": "#4 B2 vol-filter",
    }
    assert labels.keys() == page.PUBLISHED_POWER.keys()
    for row_id, label in labels.items():
        line = next(x for x in text.splitlines() if x.startswith(f"| {label}"))
        assert f"**{page.PUBLISHED_POWER[row_id]:.0%}**" in line


def test_page_text_about_costs_power_and_zero_is_true(rows):
    spreads = [r for r in rows.values() if r["gross"] is not None]
    assert len(spreads) == 14
    assert sum(r["gross"] > 0 for r in spreads) == 7
    assert sum(r["net"] > 0 for r in spreads) == 3
    powers = [r["power"] for r in rows.values() if r["power"] is not None]
    assert (f"{min(powers):.0%}", f"{max(powers):.0%}") == ("3%", "46%")
    excludes_zero = {r["id"] for r in rows.values() if r["lo"] > 0 or r["hi"] < 0}
    assert excludes_zero == {"ear", "dca_last", "lowvol_x1"}
    assert page._pct(rows["ear"]["hi"]) == "−0.003%"


def test_marks_fit_the_chart_axes(rows):
    """The limits are the ones in tools/results_page_template.html."""
    for r in rows.values():
        low, high = (-0.09, 0.05) if r["unit"] == "ic" else (-0.10, 0.09)
        assert low <= r["lo"] and r["hi"] <= high, r["id"]
        if r["gross"] is not None:
            at_30_bps = r["gross"] - 3 * (r["gross"] - r["net"])
            assert -0.30 <= at_30_bps and r["gross"] <= 0.06, r["id"]


def test_page_needs_no_network_and_has_a_table():
    html = (ROOT / "docs/index.html").read_text()
    assert not re.findall(r'(?:src=|<link[^>]+href=|url\(|@import)\s*["\']?http', html)
    assert html.count("<tr data-row") == 22
    payload = re.search(
        r'<script type="application/json" id="data">(.*?)</script>', html
    )
    assert len(json.loads(payload.group(1))) == 22
