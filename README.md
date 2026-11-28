# Egypt Purchasing Power Tracker

How much is an Egyptian minimum wage really worth, after inflation and after every currency float? This project answers that with 120 months of data (Oct 2016 – Sep 2026), then tests whether forecasting and anomaly-detection models add anything beyond simple baselines.

![CI](https://github.com/abdelrahman-essam-d/egypt-purchasing-power/actions/workflows/ci.yml/badge.svg)

**Live app:** https://egypt-purchasing-power.streamlit.app

## Key findings

![Government minimum wage: nominal, real and in dollars](reports/figures/headline.png)

- **The government minimum wage rose 6.7× in pounds, but only 1.5× after inflation and 1.14× in dollars** (Oct 2016 → Sep 2026). Every currency event pushed the real wage down; the longest recovery was 33 months, after the 2016 float.
- **The dollar implied by gold warned before the floats:** it was 116% above the official rate in Jan 2024 and closed to 3% right after the March 2024 float.
- **Models help only a little:** Ridge forecasts monthly inflation about 13% better than "same as last month", but the typical error is still 0.7 points, and with only 120 months the results are descriptive, not proof.

**Stack:** Python, pandas, DuckDB/SQL, statsmodels, scikit-learn, Streamlit, pytest, GitHub Actions.

## Quick start

```bash
pip install -e .
streamlit run app/streamlit_app.py
```

The app has seven tabs: Salary Time Machine (with a cash vs dollars vs gold savings comparison), real wages, recovery, FX gap, stress test, forecasts and anomalies.

For the exact package versions used in development (Python 3.14), which also installs the project:

```bash
pip install -r requirements.txt
```

Run the checks:

```bash
ruff check .
python notebooks/run_validate.py
pytest -q
```

## Questions and answers

"Real" means adjusted for inflation with urban CPI, in October 2016 prices. All definitions are in [docs/definitions.md](docs/definitions.md).

### Q1. Did the minimum wage gain or lose purchasing power?

| | Private sector (Jan 2022 → Sep 2026) | Government (Oct 2016 → Sep 2026) |
|---|---|---|
| Nominal | 2,400 → 7,000 EGP (+191.7%) | 1,200 → 8,000 EGP (+566.7%) |
| Real (Oct 2016 prices) | 1,348 → 1,578 EGP (**+17.1%**) | 1,200 → 1,804 EGP (**+50.3%**) |
| In US dollars (official rate) | $152.6 → $134.5 (**−11.9%**) | $135.4 → $153.7 (+13.6%) |

**Answer:** in Egyptian pounds, both minimum wages ended above where they started after inflation. In dollars, the private-sector minimum lost about 12% since January 2022, because the pound fell from 15.7 to 52.0 per dollar.

![Government wage, nominal vs real](reports/figures/government_nominal_vs_real.png)

### Q2. After each currency event, how many months did the real wage need to recover?

Recovery = the first month, from the event on, where the real wage is back at its level in the month before the event.

| Event | Month | Government | Private |
|---|---|---|---|
| E1 float | 2016-11 | 33 months (Jul 2019) | no private minimum yet |
| E2 devaluation | 2022-03 | 5 months | 27 months |
| E3 devaluation | 2022-10 | 2 months | 4 months |
| E4 depreciation | 2023-01 | 9 months | 1 month |
| E5 float | 2024-03 | 1 month | 3 months |
| E6 market move | 2026-03 | 5 months | **not recovered** by Sep 2026 |

- The 2016 float took the longest: almost three years.
- **Sensitivity:** the disputed raise to 1,400 EGP in July 2017 (one low-confidence source) does not change the E1 result. Both versions give 33 months.
- Recovery is a timing measure. It does not prove that the event caused the fall or that the raise caused the recovery.

### Q3. How far was the official dollar from the dollar implied by gold?

`implied rate = local 24k gold (EGP/gram) ÷ world gold (USD/gram)`. The gap is the distance from the official rate.

| Month | Official | Gold-implied | Gap |
|---|---|---|---|
| Oct 2016 (before float) | 8.86 | 17.27 | +94.9% |
| Jan 2024 (peak) | 30.91 | 66.67 | **+115.7%** |
| Mar 2024 (after float) | 47.36 | 48.58 | +2.6% |
| Sep 2026 | 52.04 | 52.33 | +0.6% |

**Answer:** the gap opened wide before the 2016 and 2024 floats and closed right after them. Since 2025 it has stayed between −3% and +5%.

> The gap is a **pressure indicator, not the parallel-market rate.** It also includes the local gold premium (margins, import costs, demand for gold as savings).

![Official vs implied FX](reports/figures/official_vs_implied_fx.png)

### Q4. Can any model forecast monthly inflation better than "same as last month"?

Target: monthly CPI change. Horizons: 1 and 3 months. Expanding-window rolling-origin evaluation, 48 months of initial training. Models were chosen on the development period (targets up to Feb 2026), then scored once on a 7-month holdout (Mar–Sep 2026). The full protocol was committed before any model ran: [ADR 0006](docs/adr/0006-forecasting-protocol.md).

Relative MAE = model error ÷ naive error on the same months (below 1 = better than naive):

| Model | h=1 dev | h=1 holdout | h=3 dev | h=3 holdout |
|---|---|---|---|---|
| Naive (last value) | 1.000 | 1.000 | 1.000 | 1.000 |
| Drift | 1.010 | 1.020 | 1.023 | 0.994 |
| ETS (simple exponential smoothing) | 0.893 | 1.043 | 0.781 | 0.651 |
| **Ridge on CPI lags (selected)** | **0.874** | **0.949** | **0.666** | **0.562** |
| Ridge + dollar and gold | 0.885 | 0.940 | 0.681 | 0.511 |

**Answer:** yes, modestly. Ridge on the last four CPI changes cut the error by about 13% at 1 month and 33% at 3 months on the development period, and kept its lead on the holdout. Adding the current month's dollar and gold changes did **not** help consistently. With 7 holdout months, this is a description, not proof.

**How accurate is that in absolute terms?** Not very. For Ridge at 1 month, the typical (median) error is 0.7 percentage points, while typical monthly inflation is 1.2%. Only 72% of forecasts are within 1 point of the actual value, and the big jumps after a float (up to 11.4% in one month) are missed. The model is better than the simplest guess, but it is not precise enough to plan with.

### Q5. Do anomaly detectors find the currency events without being told?

Six events were written down and committed before any model ran ([ADR 0005](docs/adr/0005-pre-registered-events.md)), and so were all settings ([ADR 0007](docs/adr/0007-anomaly-protocol.md)). An event counts as found if a month within ±1 is flagged.

| Method | Found | Missed | Not scorable | False alarms |
|---|---|---|---|---|
| Rolling robust z-score (baseline) | 5 of 5 | 0 | 1 (E1, warm-up) | 17 |
| Isolation Forest, retrospective (sees all data) | 3 of 6 | 3 | 0 | 2 |
| Isolation Forest, expanding (past only) | 4 of 5 | 1 (E6) | 1 (E1, warm-up) | 2 |

**Answer:** the simple z-score finds everything but raises many false alarms (8 of the 17 in 2018–2019, when small moves after a very stable period looked extreme). The expanding forest is the best balance. A known limit was found and tested: Isolation Forest cannot tell *how far* a value is beyond its training range (5 and 1,000 get the same score).

### Q6. Savings kept as cash, dollars or gold: what are they worth now?

10,000 EGP saved at the start of a period, valued in Sep 2026 (`savings_comparison` in `time_machine.py`):

| Saved in | Cash | Dollars (official rate) | Gold (24k) | Needed to keep buying power |
|---|---|---|---|---|
| Oct 2016 | 10,000 | 58,710 | 98,731 | 44,352 |
| Jan 2022 | 10,000 | 33,095 | 77,864 | 24,915 |

**Answer:** in both periods gold kept its buying power best, dollars also beat inflation, and cash lost most of its value. This is a simple comparison: cash earns no bank interest, gold has no workmanship fees or buy/sell spread, and the official dollar was hard to buy in some years. It describes this period and is not investment advice.

## How the results are protected

- **No future data:** one function (`get_information_set`) gives every model only what was known at the forecast origin. CPI for month *t* is treated as unknown until month *t+1*.
- **Leakage tests:** each model is re-run after the future is replaced with `999`. The forecast must not change.
- **Pre-registration:** the forecast protocol, event list and anomaly settings were committed before the first run.
- **No random splits:** every evaluation moves forward in time.
- **Not tied to 120 months:** a test runs the full pipeline on 240 synthetic months.
- **122 tests**, many with hand-calculated numbers. CI runs lint, data validation and tests on every push.

## Limitations

- **Only 120 months of data.** This is the main limit of the project, and it can push the results in a bad direction:
  - The first forecast models train on 48 months and the last on about 110, which is very little for any model. That is why only simple models (Ridge, ETS) were used.
  - The holdout has only 7 months, so one unusual month can change its score a lot.
  - There are only six currency events, so each one has a big effect on the averages, and the anomaly detectors have very few real examples.
  - With more years of data, the numbers in this README could change. They describe this period, not a general rule.
- **Minimum wages come from press articles**, not official decrees. Seven rows have `confidence = low`: government 1,400 (Jul 2017) and 2,400 (Jul 2021), and private 2,700, 3,000, 3,500, 6,000 and 7,000 (2023–2025).
- **Conflicting sources:** 1,200 vs 1,400 for the government minimum in 2017–2019 (tested, no effect on Q2), and April vs July 2022 for 2,700 (July used). See [ADR 0004](docs/adr/0004-min-wage-series.md).
- **The gold gap includes the local gold premium**, so it is not a parallel-market rate.
- **Six events only.** Other stress months (for example the June 2018 fuel price rise) are not in the list and count as false alarms.
- **Timing:** CPI is a monthly index, while the dollar and gold are month-end prices.
- **The private-sector minimum starts in January 2022**, so it has no result for E1.

## Data sources

| Series | Source | Notes |
|---|---|---|
| Urban CPI (monthly) | Trading Economics | Index; urban series chosen in [docs/cpi_decision.md](docs/cpi_decision.md) |
| USD/EGP (month end) | [Frankfurter API](https://frankfurter.dev) | Fetched by `notebooks/run_frankfurter.py` |
| Local gold 24k, EGP/gram | ayarak.com | Last available day of each month, collected by hand |
| World gold, USD/ounce | TradingView `TVC:GOLD` | Month close, collected by hand |
| Minimum wages | News articles | Two sources and a confidence level per row: `data/reference/min_wage.csv` |
| Events E1–E6 | News articles and IMF | Two sources per event: `data/reference/events.csv` |

The data belongs to the original sources. The repository contains one merged monthly file (`data/processed/economic_indicators_monthly.csv`, 120 rows) so the app and CI can run from a clean clone ([ADR 0008](docs/adr/0008-commit-merged-dataset.md)). The four source files are not in git.

## Rebuilding the data

1. Put the hand-collected files in `data/processed/` (`cpi_egypt_monthly.csv`, `gold_egypt_egp_monthly.csv`, `gold_world_usd_monthly.csv`) with the columns described in the ADRs.
2. Fetch the dollar: `python notebooks/run_frankfurter.py` (daily rates from the API, last available day of each month). Frankfurter sometimes revises old rates, so a new fetch can differ slightly from the committed file (in Nov 2026 the largest change was 0.45%, Oct 2022).
3. Merge and validate: `python -m purchasing_power.merge_datasets` then `python notebooks/run_validate.py`
4. Analysis: `run_min_wage.py`, `run_real_wage.py`, `run_recovery.py`, `run_sensitivity.py`, `run_implied_fx.py`, `run_duckdb.py`, `run_stress_testing.py`, `plot_headline.py`
5. Models: `python notebooks/run_forecasting.py` and `python notebooks/run_anomaly.py` (results go to `reports/results/`)

The window comes from `src/purchasing_power/config.py` (`START`, `END`). Extending it is a configuration change plus new data, not a rewrite.

## Project structure

```
app/                     Streamlit app
data/reference/          min_wage.csv, events.csv (with sources)
data/processed/          merged monthly dataset
docs/                    definitions and decision records (docs/adr/)
notebooks/               run_*.py scripts, one per step
reports/figures/         charts
reports/results/         forecast and anomaly results
src/purchasing_power/
    config.py            START, END, forecast settings
    validate.py          data checks
    transform.py         monthly wage series, real wages
    analysis.py          recovery, implied FX, sensitivity
    analytics/           DuckDB SQL layer, stress tests
    forecasting/         features, baselines, ETS, Ridge, evaluation
    anomaly.py           robust z-score, Isolation Forest, scoring
    time_machine.py      salary from month X in month Y
tests/                   pytest suite (122 tests)
```

## Decisions

| ADR | Decision |
|---|---|
| [CPI](docs/cpi_decision.md) | Urban CPI as the main series |
| [0002](docs/adr/0002-add-gold.md) | Add local and world gold |
| [0003](docs/adr/0003-window-120-months.md) | 120-month window from `config.py` |
| [0004](docs/adr/0004-min-wage-series.md) | Two wage series with confidence levels |
| [0005](docs/adr/0005-pre-registered-events.md) | Event list committed before anomaly models |
| [0006](docs/adr/0006-forecasting-protocol.md) | Forecast protocol and leakage controls |
| [0007](docs/adr/0007-anomaly-protocol.md) | Anomaly features, settings and scoring |
| [0008](docs/adr/0008-commit-merged-dataset.md) | Commit the merged monthly file, keep source files out |
