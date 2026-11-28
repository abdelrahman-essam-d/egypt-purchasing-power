"""
Baseline forecasts: the simplest possible models.

Any complex model (ETS, Ridge) must beat these to be worth using.
Both functions take the CPI history known at the forecast origin
(from get_information_set) and return one number.
"""

import pandas as pd


def _clean_history(history: pd.Series, horizon: int) -> pd.Series:
    """
    Check the inputs and drop empty values.

    The history has empty values at the start (the first month has no
    month before it) and at the end (CPI of the origin month is unknown).
    """

    if horizon < 1:
        raise ValueError("Horizon must be at least 1.")

    values = history.dropna()

    if values.empty:
        raise ValueError("History has no values.")

    return values


def naive_forecast(history: pd.Series, horizon: int) -> float:
    """
    Naive forecast: next months will look like the last known month.

    Example: history = [1, 2, 4] -> forecast = 4 for any horizon.
    """

    values = _clean_history(history, horizon)

    return float(values.iloc[-1])


def drift_forecast(history: pd.Series, horizon: int) -> float:
    """
    Drift forecast: continue the average step of the whole history.

    average step = (last value - first value) / (number of values - 1)
    forecast     = last value + horizon * average step

    Example: history = [1, 2, 4]
        average step = (4 - 1) / 2 = 1.5
        horizon 1 -> 4 + 1 * 1.5 = 5.5
        horizon 3 -> 4 + 3 * 1.5 = 8.5
    """

    values = _clean_history(history, horizon)

    if len(values) < 2:
        raise ValueError("Drift needs at least 2 values.")

    first = values.iloc[0]
    last = values.iloc[-1]

    average_step = (last - first) / (len(values) - 1)

    return float(last + horizon * average_step)


# ---------------------------------------------------------------------------
# Model wrappers for the evaluation loop
#
# Every model in evaluation.py is called the same way:
#     model(known_data, horizon) -> forecast
# where known_data comes from get_information_set().
# These two wrappers just pick the CPI change column for the baselines.
# ---------------------------------------------------------------------------


def naive_model(known: pd.DataFrame, horizon: int) -> float:
    return naive_forecast(known["cpi_mom_pct"], horizon)


def drift_model(known: pd.DataFrame, horizon: int) -> float:
    return drift_forecast(known["cpi_mom_pct"], horizon)
