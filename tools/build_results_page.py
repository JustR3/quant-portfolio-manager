"""Build the public results page (docs/index.html) from the committed study artifacts.

Usage:
    uv run python tools/build_results_page.py           # write docs/index.html
    uv run python tools/build_results_page.py --check   # exit 1 if the page is stale

The page shows published numbers only. It computes no new result.
Spec: docs/superpowers/specs/2026-12-16-results-page-design.md
"""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "tools/results_page_template.html"
OUT = ROOT / "docs/index.html"
LOCKED = "docs/research/locked-artifacts/"
ERRATA = "docs/research/errata-artifacts/"
BLOB = "https://github.com/JustR3/quant-portfolio-manager/blob/main/"
TRADING_DAYS = 252
MINUS = "−"

STUDIES = {
    1: ("Momentum", "docs/research/2026-06-07-signal-isolation-results.md"),
    2: ("Value and quality", "docs/research/2026-09-26-split-basis-errata.md"),
    3: ("New accounting factors", "docs/research/2026-09-26-split-basis-errata.md"),
    4: ("Market timing", "docs/research/2026-06-10-ts-timing-study-results.md"),
    5: (
        "Drift after SEC filings",
        "docs/research/2026-09-25-sec-duration-contamination-check.md",
    ),
    6: (
        "Drift after earnings releases",
        "docs/research/2026-11-08-c1-announcement-pead-results.md",
    ),
    7: (
        "Monthly purchase timing",
        "docs/research/2026-11-25-dca-rsi2-timing-results.md",
    ),
    8: ("Low volatility", "docs/research/2026-12-16-low-volatility-results.md"),
}

NAMES = {
    "momentum": "12-month momentum",
    "value": "Value",
    "quality": "Quality",
    "gross_profitability": "Gross profitability",
    "net_issuance": "Net share issuance",
    "asset_growth": "Asset growth",
    "a1_sma": "200-day average",
    "a2_combined": "200-day average + VIX",
    "a3_vix": "VIX only",
    "b1_voltarget": "Volatility target",
    "b2_volfilter": "Volatility filter",
    "sue_e": "Earnings surprise",
    "sue_r": "Revenue surprise",
    "ear": "Price reaction",
    "sue_e_a": "Earnings surprise",
    "sue_r_a": "Revenue surprise",
    "ear_a": "Price reaction",
}


# From the retrospective table in
# docs/research/2026-09-26-harness-power-and-positive-controls.md. These artifacts are
# older than the power block. The document gives no power for a2_combined and a3_vix.
PUBLISHED_POWER = {
    "momentum": 0.20,
    "a1_sma": 0.15,
    "b1_voltarget": 0.11,
    "b2_volfilter": 0.16,
}


def require_fail(record: dict) -> None:
    """The page states that no test passed. Stop if an artifact says otherwise."""
    if not {"verdict", "pass", "passed"} & record.keys():
        raise ValueError(f"{record} has no verdict")
    if record.get("verdict", "FAIL") != "FAIL" or any(
        record.get(key) for key in ("pass", "passed", "gate_met")
    ):
        raise ValueError(f"{record} passed or is inconclusive; rewrite the page text")


def _read(path: str, key: str) -> list[dict]:
    records = json.loads((ROOT / path).read_text())[key]
    for record in records:
        require_fail(record)
    return records


def _row(study: int, row_id: str, name: str, **values) -> dict:
    row = {
        "study": study,
        "id": row_id,
        "name": name,
        "ci": 95,
        "gross": None,
        "net": None,
        "power": PUBLISHED_POWER.get(row_id),
        "doc": STUDIES[study][1],
        **values,
    }
    for key in ("est", "lo", "hi", "gross", "net", "power"):
        optional = key in ("gross", "net", "power")
        if not (optional and row[key] is None) and not math.isfinite(row[key]):
            raise ValueError(f"{row_id}: {key} is not finite")
    return row


def _interval(estimate: float, t_stat: float) -> tuple[float, float]:
    if not t_stat:
        raise ValueError("t-stat is zero or missing, so the interval is undefined")
    half = 1.96 * abs(estimate / t_stat)
    return estimate - half, estimate + half


def _factor_rows(study: int, path: str, gate: str) -> list[dict]:
    rows = []
    for f in _read(path, "factors"):
        ic, power = f["ic"], f.get("power")
        lo, hi = power["ci95"] if power else _interval(ic["mean_ic"], ic["t_stat"])
        rows.append(
            _row(
                study,
                f["factor"],
                NAMES[f["factor"]],
                unit="ic",
                est=ic["mean_ic"],
                lo=lo,
                hi=hi,
                stat=f"t = {ic['t_stat']:.2f}",
                gate=gate,
                gross=f["gross_spread"]["ann_mean"],
                net=f["net_spread"]["ann_mean"],
                power=(
                    power["power_at_ref"] if power else PUBLISHED_POWER[f["factor"]]
                ),
                window=f"{f['date_range'][0][:4]}–{f['date_range'][1][:4]}",
                sample=f"{ic['n_periods']} months",
            )
        )
    return rows


def _timing_rows() -> list[dict]:
    rows = []
    for r in _read(LOCKED + "ts-eval-20260610_142220.json", "rules"):
        lo, hi = _interval(r["alpha"], r["nw_t"])
        rows.append(
            _row(
                4,
                r["rule"],
                NAMES[r["rule"]],
                unit="ret",
                est=r["alpha"] * TRADING_DAYS,
                lo=lo * TRADING_DAYS,
                hi=hi * TRADING_DAYS,
                stat=f"p = {r['p_boot']:.3f}",
                gate="p < 0.010",
                window=f"{r['window'][:4]}–{r['window'][12:16]}",
                sample=f"{r['n_days']:,} days",
            )
        )
    return rows


def _event_rows(study: int, path: str) -> list[dict]:
    rows = []
    for m in _read(path, "measures"):
        net = m["net_mean"] * TRADING_DAYS
        rows.append(
            _row(
                study,
                m["measure"],
                NAMES[m["measure"]],
                unit="ret",
                est=m["alpha"] * TRADING_DAYS,
                lo=m["power"]["ci95"][0],
                hi=m["power"]["ci95"][1],
                stat=f"p = {m['p_boot']:.3f}",
                gate="p < 0.017",
                gross=net + m["cost_drag"],
                net=net,
                power=m["power"]["power_at_ref"],
                window=f"{m['window'][:4]}–{m['window'][12:16]}",
                sample=f"{m['n_events']:,} events",
            )
        )
    return rows


def _dca_rows() -> list[dict]:
    """The study #7 JSON is lost, so its results document is the record."""
    text = (ROOT / STUDIES[7][1]).read_text().replace(MINUS, "-")
    if "**FAIL.**" not in text:
        raise ValueError("study 7: no FAIL verdict in the results document")
    rows = []
    for letter, row_id, name in (
        ("B", "dca_first", "RSI(2) dip against first day"),
        ("C", "dca_last", "RSI(2) dip against last day"),
    ):
        found = re.search(
            rf"^\| {letter}: [^|]+\|[^|]+\| ([+-][\d.]+) %/yr "
            r"\| ([+-][\d.]+) % \.\. ([+-][\d.]+) % \|",
            text,
            re.MULTILINE,
        )
        if not found:
            raise ValueError(f"study 7: control {letter} not found in the document")
        est, lo, hi = (float(x) / 100 for x in found.groups())
        rows.append(
            _row(
                7,
                row_id,
                name,
                unit="ret",
                est=est,
                lo=lo,
                hi=hi,
                ci=90,
                stat=f"low end {_pct(lo, 3)}",
                gate="low end > 0, both",
                window="1993–2026",
                sample="405 months",
            )
        )
    return rows


def _lowvol_rows() -> list[dict]:
    """Study 8: two ranking tests and one portfolio test in one artifact."""
    path = ROOT / LOCKED / "lowvol-eval-20261216_120249.json"
    data = json.loads(path.read_text())
    for record in (data, data["X1"], data["X2"], data["P"]):
        require_fail(record)
    rows = []
    for key, name in (
        ("X1", "Low volatility, raw return"),
        ("X2", "Low volatility, market removed"),
    ):
        f = data[key]
        rows.append(
            _row(
                8,
                f"lowvol_{key.lower()}",
                name,
                unit="ic",
                est=f["ic"]["mean_ic"],
                lo=f["power"]["ci95"][0],
                hi=f["power"]["ci95"][1],
                stat=f"t = {f['ic']['t_stat']:.2f}",
                gate="t ≥ 2.4",
                gross=f["gross_spread"]["ann_mean"],
                net=f["net_spread"]["ann_mean"],
                power=f["power"]["power_at_ref"],
                window="2016–2026",
                sample=f"{f['ic']['n_periods']} months",
            )
        )
    p = data["P"]
    rows.append(
        _row(
            8,
            "lowvol_p",
            "10 least volatile stocks",
            unit="ret",
            est=p["alpha"] * TRADING_DAYS,
            lo=p["power"]["ci95"][0],
            hi=p["power"]["ci95"][1],
            stat=f"p = {p['p_boot']:.3f}",
            gate="p < 0.017",
            power=p["power"]["power_at_ref"],
            window="2016–2026",
            sample=f"{p['n_days']:,} days",
        )
    )
    return rows


def load_rows() -> list[dict]:
    return [
        *_factor_rows(1, LOCKED + "signal-eval-20260607_221448.json", "t ≥ 2.0"),
        *_factor_rows(2, ERRATA + "post-signal-eval-20260926_131831.json", "t ≥ 2.0"),
        *_factor_rows(3, ERRATA + "post-signal-eval-20260926_131946.json", "t ≥ 2.4"),
        *_timing_rows(),
        *_event_rows(5, ERRATA + "pead-eval-20260927_012711-q4neg.json"),
        *_event_rows(6, LOCKED + "c1-eval-20261108_123431.json"),
        *_dca_rows(),
        *_lowvol_rows(),
    ]


def _signed(value: float, digits: int) -> str:
    text = f"{abs(value):.{digits}f}"
    if float(text) == 0:
        return text
    return ("+" if value > 0 else MINUS) + text


def _pct(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "–"
    # A small value that is not zero must not show as zero.
    if value and abs(value * 100) < 0.5 * 10**-digits:
        digits = 3
    return _signed(value * 100, digits) + "%"


def _table_row(row: dict) -> str:
    digits = 3 if row["study"] == 7 else 1

    def show(value: float) -> str:
        return _signed(value, 3) if row["unit"] == "ic" else _pct(value, digits)

    cells = [
        (f"{row['window']}, {row['sample']}", ""),
        (show(row["est"]), "num"),
        (f"{show(row['lo'])} to {show(row['hi'])}", "num"),
        (row["stat"].replace("-", MINUS), "num"),
        (row["gate"], "num"),
        (_pct(row["net"]), "num"),
        ("–" if row["power"] is None else f"{row['power']:.0%}", "num"),
    ]
    body = "".join(f'<td class="{c}">{html.escape(t)}</td>' for t, c in cells)
    return f'<tr data-row><th scope="row">{html.escape(row["name"])}</th>{body}</tr>'


def _table(rows: list[dict]) -> str:
    parts = []
    for number, (title, doc) in STUDIES.items():
        parts.append(
            f'<tbody><tr class="group"><th colspan="8" scope="rowgroup">{number}. '
            f'{html.escape(title)} <a href="{BLOB}{doc}">Read the write-up</a></th></tr>'
        )
        parts.extend(_table_row(r) for r in rows if r["study"] == number)
        parts.append("</tbody>")
    return "\n".join(parts)


def build() -> str:
    rows = load_rows()
    for row in rows:
        row["title"] = STUDIES[row["study"]][0]
        for key in ("est", "lo", "hi", "gross", "net"):
            if row[key] is not None:
                row[key] = round(row[key], 8)
    data = json.dumps(rows, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    page = TEMPLATE.read_text()
    for marker, value in (("__TABLE__", _table(rows)), ("__DATA__", data)):
        if page.count(marker) != 1:
            raise ValueError(f"the template must contain {marker} one time")
        page = page.replace(marker, value)
    return page


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 if stale")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    page = build()
    if args.check:
        if not args.out.is_file() or args.out.read_text() != page:
            print(f"{args.out} is stale; run the tool without --check", file=sys.stderr)
            return 1
        print(f"{args.out} is up to date")
        return 0
    args.out.write_text(page)
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
