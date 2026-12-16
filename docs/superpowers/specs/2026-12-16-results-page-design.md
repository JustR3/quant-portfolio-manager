# Results page: design

Date: 2026-12-16. Size: small. Form approved by the user: a static web page on GitHub Pages.

## Intent
An interviewer opens one link and understands the seven studies in two minutes. The page shows the
published numbers. It does not compute a new result and it does not reopen the edge hunt.

## Content
1. The answer: seven studies, 18 signals and rules, none passed its gate.
2. Estimates with confidence intervals, in two panels, because the units differ: rank IC (studies 1-3)
   and alpha or gain per year (studies 4-7).
3. Return spread per year before and after costs (studies 1-3, 5, 6). A slider changes the cost per
   side. The tested cost is 10 bps. The verdicts do not change with the slider, and the page says so.
4. A table with every test, its window, its statistic, its power, and a link to the write-up.
5. Limits: low power, current index members only, errata.

## Data
`tools/build_results_page.py` reads committed JSON files and writes `docs/index.html`.
- Corrected artifacts (studies 2, 3, 5): `docs/research/errata-artifacts/`.
- Original artifacts (studies 1, 4, 6): copied without change from `data/research/` (not in git) to
  `docs/research/locked-artifacts/`.
- Study 7: its JSON is lost, so the tool reads the verdict table in the results document.
- Studies 1 and 4 have no power block. Their interval is estimate ± 1.96 × (estimate / t).
- Costs are linear in the cost per side, so spread(bps) = gross − (gross − net at 10) × bps / 10.

## Approaches
- **Static page, data embedded (picked):** opens at once, needs no server, no third-party script.
- Streamlit Cloud: shows Streamlit skills, but the app sleeps after 12 hours without visits.
- Local Streamlit: a visitor must install it.

## Non-goals
No new study, no change to a verdict, no equity curves (the artifacts do not hold daily returns), no
change to a CI workflow.

## Checks
- The committed page must equal a fresh build (`--check`).
- The embedded numbers must match the published tables.
- The page works in light mode, dark mode, at phone width, with a keyboard, and without a network.

## Files
`tools/build_results_page.py`, `tools/results_page_template.html`, `docs/index.html`,
`docs/.nojekyll`, `docs/research/locked-artifacts/*.json`, `tests/test_results_page.py`, `README.md`,
`docs/DECISIONS.md`, `docs/HANDOFF.md`.

## Publish
After the merge: GitHub Pages, source `main`, folder `/docs`. No workflow is necessary.
