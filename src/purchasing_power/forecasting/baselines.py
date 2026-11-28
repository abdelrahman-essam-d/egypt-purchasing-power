"""Baseline forecasts: naive and drift. Other models must beat these."""

import pandas as pd


def _clean_history(history: pd.Series, horizon: int) -> pd.Series:
    """Check the inputs and drop empty values (first month and hidden origin CPI)."""

    if horizon < 1:
        raise ValueError("Horizon must be at least 1.")

    values = history.dropna()

    if values.empty:
        raise ValueError("History has no values.")

    return values


def naive_forecast(history: pd.Series, horizon: int) -> float:
    """Forecast = last known value. Example: [1, 2, 4] -> 4."""

    values = _clean_history(history, horizon)

    return float(values.iloc[-1])


def drift_forecast(history: pd.Series, horizon: int) -> float:
    """
    Forecast = last value + horizon * average step.
    Example: [1, 2, 4] -> step 1.5 -> horizon 1 gives 5.5
    """

    values = _clean_history(history, horizon)

    if len(values) < 2:
        raise ValueError("Drift needs at least 2 values.")

    first = values.iloc[0]
    last = values.iloc[-1]

    average_step = (last - first) / (len(values) - 1)

    return float(last + horizon * average_step)


# Wrappers with the shape model(known_data, horizon) used by evaluation.py


def naive_model(known: pd.DataFrame, horizon: int) -> float:
    return naive_forecast(known["cpi_mom_pct"], horizon)


def drift_model(known: pd.DataFrame, horizon: int) -> float:
    return drift_forecast(known["cpi_mom_pct"], horizon)
