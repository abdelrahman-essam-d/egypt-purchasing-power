"""
Rolling-origin evaluation (ADR 0006).

The idea: walk through history one month at a time. At every month
(the "origin") we pretend we are standing at the end of that month,
give the model only what was known then, and save its forecast.
Later we compare every forecast with what really happened.

This is the opposite of a random train/test split, which would let the
model train on 2024 and then "predict" 2020.
"""

import numpy as np
import pandas as pd

from purchasing_power.config import HOLDOUT_START, INITIAL_TRAIN_SIZE
from purchasing_power.forecasting.features import get_information_set

# ---------------------------------------------------------------------------
# One forecast
# ---------------------------------------------------------------------------


def forecast_at_origin(df: pd.DataFrame, origin, horizon: int, model) -> float:
    """
    Make one forecast standing at the end of month `origin`.

    `model` is any function with the shape model(known_data, horizon).
    The model never receives `df` itself, only the known part of it.
    """

    known = get_information_set(df, origin)

    return model(known, horizon)


def naive_scale(history: pd.Series) -> float:
    """
    Average error of a one-step naive forecast on the training history.

    It answers: "if you always guessed last month's value, how wrong
    were you on average?" MASE divides the model error by this number.

    Example: [1, 2, 4] -> steps are 1 and 2 -> scale = 1.5
    """

    values = history.dropna()

    if len(values) < 2:
        raise ValueError("Need at least 2 values to compute the scale.")

    scale = values.diff().abs().mean()

    if scale == 0:
        return np.nan  # a flat history cannot be used to scale errors

    return float(scale)


# ---------------------------------------------------------------------------
# The rolling-origin loop
# ---------------------------------------------------------------------------


def rolling_origin_forecasts(
    df: pd.DataFrame,
    model,
    model_name: str,
    horizon: int,
    initial_train_size: int = INITIAL_TRAIN_SIZE,
    holdout_start: str = HOLDOUT_START,
) -> pd.DataFrame:
    """
    Forecast every possible target month and return one row per forecast.

    `df` must already have the column `cpi_mom_pct` (calculate_cpi_mom)
    and any market columns the model needs (add_market_changes).

    Origin and target follow ADR 0006: target_month = origin + horizon - 1.
    """

    if horizon < 1:
        raise ValueError("Horizon must be at least 1.")

    data = df.copy()
    data["month"] = pd.PeriodIndex(data["month"], freq="M")
    data = data.sort_values("month").reset_index(drop=True)

    # A quick lookup: month -> real CPI change of that month.
    actual_by_month = dict(zip(data["month"], data["cpi_mom_pct"]))

    holdout_start = pd.Period(holdout_start, freq="M")
    last_month = data["month"].max()

    rows = []

    for origin in data["month"]:

        target_month = origin + horizon - 1

        # We can only score forecasts whose target is in our data.
        if target_month > last_month:
            break

        known = get_information_set(data, origin)
        history = known["cpi_mom_pct"]

        # Wait until the model has enough months to learn from.
        if history.notna().sum() < initial_train_size:
            continue

        forecast = model(known, horizon)
        actual = actual_by_month[target_month]

        rows.append({
            "model": model_name,
            "horizon": horizon,
            "origin_month": origin,
            "target_month": target_month,
            "forecast": forecast,
            "actual": actual,
            "error": forecast - actual,
            "abs_error": abs(forecast - actual),
            "scale": naive_scale(history),
            "period": "holdout" if target_month >= holdout_start else "dev",
        })

    return pd.DataFrame(rows)


def mark_breaks(
    forecasts: pd.DataFrame,
    event_months,
    months_after: int = 2,
) -> pd.DataFrame:
    """
    Flag forecasts whose target falls in a structural break.

    A break = the event month and the `months_after` months that follow it
    (for example, a float in 2024-03 marks 2024-03, 2024-04 and 2024-05).
    """

    break_months = []

    for month in event_months:
        event = pd.Period(month, freq="M")
        for step in range(months_after + 1):
            break_months.append(event + step)

    result = forecasts.copy()
    result["is_break"] = result["target_month"].isin(break_months)

    return result


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


def mae(abs_errors: pd.Series) -> float:
    """Mean Absolute Error: on average, how far the forecast was."""

    if len(abs_errors) == 0:
        raise ValueError("No errors to average.")

    return float(abs_errors.mean())


def mase(abs_errors: pd.Series, scales: pd.Series) -> float:
    """
    Mean Absolute Scaled Error.

    Each error is divided by the naive scale of its own training window,
    then we take the average. Below 1 = better than the in-sample naive step.
    """

    return float((abs_errors / scales).mean())


def summarize_forecasts(
    forecasts: pd.DataFrame,
    baseline: str = "naive",
) -> pd.DataFrame:
    """
    One row per model, horizon and period with MAE, MASE and relative MAE.

    Relative MAE = model MAE / baseline MAE on the SAME target months
    and the SAME horizon. Below 1 = the model beats the baseline.
    This is the main metric of ADR 0006.
    """

    rows = []

    groups = forecasts.groupby(["model", "horizon", "period"])

    for (model_name, horizon, period), group in groups:

        # The baseline forecasts for exactly the same targets.
        baseline_rows = forecasts[
            (forecasts["model"] == baseline)
            & (forecasts["horizon"] == horizon)
            & (forecasts["target_month"].isin(group["target_month"]))
        ]

        model_mae = mae(group["abs_error"])

        if baseline_rows.empty:
            relative = np.nan
        else:
            relative = model_mae / mae(baseline_rows["abs_error"])

        rows.append({
            "model": model_name,
            "horizon": horizon,
            "period": period,
            "n_forecasts": len(group),
            "mae": model_mae,
            "mase": mase(group["abs_error"], group["scale"]),
            "relative_mae": relative,
        })

    return pd.DataFrame(rows)
