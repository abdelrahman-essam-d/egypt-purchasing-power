"""
Run the full forecasting experiment from ADR 0006.

5 models x 2 horizons, rolling-origin, then save:
- reports/results/forecasts.csv        one row per forecast
- reports/results/forecast_metrics.csv MAE, MASE and relative MAE tables

Run from the project root:
    python notebooks/run_forecasting.py
"""

from pathlib import Path

import pandas as pd

from purchasing_power.forecasting.baselines import drift_model, naive_model
from purchasing_power.forecasting.evaluation import (
    mark_breaks,
    rolling_origin_forecasts,
    summarize_forecasts,
)
from purchasing_power.forecasting.features import add_market_changes, calculate_cpi_mom
from purchasing_power.forecasting.machine_learning import ridge_cpi_model, ridge_market_model
from purchasing_power.forecasting.statistical import ets_model

DATA_PATH = Path("data/processed/economic_indicators_monthly.csv")
EVENTS_PATH = Path("data/reference/events.csv")
FORECASTS_PATH = Path("reports/results/forecasts.csv")
METRICS_PATH = Path("reports/results/forecast_metrics.csv")

# All models are fixed here, before the run (ADR 0006).
MODELS = {
    "naive": naive_model,
    "drift": drift_model,
    "ets": ets_model,
    "ridge_cpi": ridge_cpi_model,
    "ridge_market": ridge_market_model,
}

HORIZONS = (1, 3)


def load_data() -> pd.DataFrame:
    """Read the merged monthly file and add CPI and market changes."""

    df = pd.read_csv(DATA_PATH)
    df = calculate_cpi_mom(df)
    df = add_market_changes(df)

    return df


def run_all_models(df: pd.DataFrame) -> pd.DataFrame:
    """Run every model for every horizon and stack the results."""

    all_forecasts = []

    for horizon in HORIZONS:
        for model_name, model in MODELS.items():
            print(f"  running {model_name:<13} horizon={horizon} ...")

            forecasts = rolling_origin_forecasts(df, model, model_name, horizon)
            all_forecasts.append(forecasts)

    return pd.concat(all_forecasts, ignore_index=True)


def build_metrics(forecasts: pd.DataFrame) -> pd.DataFrame:
    """
    The same summary three times: all targets, normal months, break months.
    Breaks are kept apart because one float can hide everything else.
    """

    samples = {
        "all": forecasts,
        "without_breaks": forecasts[~forecasts["is_break"]],
        "only_breaks": forecasts[forecasts["is_break"]],
    }

    tables = []

    for sample_name, sample in samples.items():
        table = summarize_forecasts(sample)
        table.insert(0, "sample", sample_name)
        tables.append(table)

    return pd.concat(tables, ignore_index=True)


def print_results(metrics: pd.DataFrame) -> None:
    """Print one small table per horizon and say who won."""

    main = metrics[metrics["sample"] == "all"]

    for horizon in HORIZONS:
        for period in ["dev", "holdout"]:

            table = main[
                (main["horizon"] == horizon) & (main["period"] == period)
            ].sort_values("relative_mae")

            print(f"\nHorizon {horizon} | {period} | {table['n_forecasts'].iloc[0]} targets")
            print(
                table[["model", "mae", "mase", "relative_mae"]]
                .round(3)
                .to_string(index=False)
            )

            best = table.iloc[0]
            if best["model"] == "naive":
                print("  -> No model beat the naive baseline.")
            else:
                print(f"  -> Best: {best['model']} (relative MAE {best['relative_mae']:.3f})")


if __name__ == "__main__":

    print("Starting forecasting experiment (ADR 0006)...")

    # 1. Load data
    df = load_data()

    # 2. Run all models
    forecasts = run_all_models(df)

    # 3. Flag forecasts that target an event month or the 2 months after it
    events = pd.read_csv(EVENTS_PATH)
    forecasts = mark_breaks(forecasts, events["month"])

    # 4. Metrics
    metrics = build_metrics(forecasts)

    # 5. Save
    FORECASTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    forecasts.to_csv(FORECASTS_PATH, index=False)
    metrics.to_csv(METRICS_PATH, index=False)

    print_results(metrics)

    print(f"\nSaved {len(forecasts)} forecasts to: {FORECASTS_PATH}")
    print(f"Saved metrics to: {METRICS_PATH}")
    print("\nForecasting experiment completed!")
