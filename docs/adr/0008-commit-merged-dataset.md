# 0008 - Commit the merged monthly dataset

- **Status:** Accepted
- **Date:** 2026-11-28
- **Changes:** ADR 0002 (the part that says no data CSVs are committed)

## Context

ADR 0002 kept all data CSVs out of git, because the sources (Trading Economics, ayarak.com, TradingView) keep their rights. Since then the project gained a Streamlit app and a CI pipeline. Both need the monthly data to run. Without any data in the repository, a clean clone cannot open the app, and CI cannot run `run_validate.py` on real data.

## Decision

- Commit **one** file: `data/processed/economic_indicators_monthly.csv`.
  - 120 rows (one per month), 5 columns: `month`, `cpi_index`, `egp_per_usd`, `gold24_egp_per_gram`, `gold_usd_per_oz`.
  - It holds only the month-end values used in the analysis. No daily series, no scraped pages.
- The four source files (`cpi_egypt_monthly.csv`, `usd_egp_monthly.csv`, `gold_egypt_egp_monthly.csv`, `gold_world_usd_monthly.csv`) and `data/raw/` **stay out of git**, as in ADR 0002.
- The README names the source of every column and says the data belongs to those sources.
- If a source asks for its data to be removed, the column is removed from the file and the README explains how to rebuild it locally.

## Alternatives considered

- **No data in git (ADR 0002 as written).** Rejected: the app and CI would not run from a clean clone, and the project could not be checked by someone reading it.
- **Commit all processed files.** Rejected: more data than the app needs, from the same sources.
- **A synthetic sample for the app and CI.** Rejected for now: the app would show made-up numbers, which is misleading for a project about real purchasing power.

## Consequences

- `pip install -e .` then `streamlit run app/streamlit_app.py` works from a clean clone.
- CI validates the real merged file on every push.
- Risk: the sources' terms may not allow redistribution, even of 120 monthly values. The file is small, attributed, and easy to remove if needed.
