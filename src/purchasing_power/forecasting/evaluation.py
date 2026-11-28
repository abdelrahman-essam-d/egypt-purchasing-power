"""
Rolling-origin evaluation (ADR 0006): at each month, give the model only
what was known then, forecast, and later compare with what happened.
"""

import numpy as np
import pandas as pd

from purchasing_power.config import HOLDOUT_START, INITIAL_TRAIN_SIZE
from purchasing_power.forecasting.features import get_information_set


def forecast_at_origin(df: pd.DataFrame, origin, horizon: int, model) -> float:
    """Make one forecast at the end of month `origin` with model(known, horizon)."""

    known = get_information_set(df, origin)

    return model(known, horizon)


def naive_scale(history: pd.Series) -> float:
    """
    Mean error of a one-step naive forecast on the history (used by MASE).
    Example: [1, 2, 4] -> steps 1 and 2 -> 1.5
    """

    values = history.dropna()

    if len(values) < 2:
        raise ValueError("Need at least 2 values to compute the scale.")

    scale = values.diff().abs().mean()

    if scale == 0:
        return np.nan

    return float(scale)


def rolling_origin_forecasts(
    df: pd.DataFrame,
    model,
    model_name: str,
    horizon: int,
    initial_train_size: int = INITIAL_TRAIN_SIZE,
    holdout_start: str = HOLDOUT_START,
) -> pd.DataFrame:
    """
    Forecast every possible target month, one row per forecast.
    target_month = origin + horizon - 1 (ADR 0006).
    """

    if horizon < 1:
        raise ValueError("Horizon must be at least 1.")

    data = df.copy()
    data["month"] = pd.PeriodIndex(data["month"], freq="M")
    data = data.sort_values("month").reset_index(drop=True)

    actual_by_month = dict(zip(data["month"], data["cpi_mom_pct"]))

    holdout_start = pd.Period(holdout_start, freq="M")
    last_month = data["month"].max()

    rows = []

    for origin in data["month"]:

        target_month = origin + horizon - 1

        if target_month > last_month:
            break

        known = get_information_set(data, origin)
        history = known["cpi_mom_pct"]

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
    """Flag targets in an event month or the `months_after` months after it."""

    break_months = []

    for month in event_months:
        event = pd.Period(month, freq="M")
        for step in range(months_after + 1):
            break_months.append(event + step)

    result = forecasts.copy()
    result["is_break"] = result["target_month"].isin(break_months)

    return result


def mae(abs_errors: pd.Series) -> float:
    """Mean Absolute Error."""

    if len(abs_errors) == 0:
        raise ValueError("No errors to average.")

    return float(abs_errors.mean())


def mase(abs_errors: pd.Series, scales: pd.Series) -> float:
    """Mean Absolute Scaled Error: each error divided by its own naive scale."""

    return float((abs_errors / scales).mean())


def summarize_forecasts(
    forecasts: pd.DataFrame,
    baseline: str = "naive",
) -> pd.DataFrame:
    """
    MAE, MASE and relative MAE per model, horizon and period.
    Relative MAE = model MAE / baseline MAE on the same target months.
    """

    rows = []

    groups = forecasts.groupby(["model", "horizon", "period"])

    for (model_name, horizon, period), group in groups:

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
