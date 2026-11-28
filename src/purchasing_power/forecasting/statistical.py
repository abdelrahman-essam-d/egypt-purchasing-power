"""
Statistical forecast: ETS (Exponential Smoothing).

ADR 0006 fixes the setup before any evaluation:
no trend and no seasonality. This is called Simple Exponential Smoothing.

How it works, in one line:
    level = alpha * this month + (1 - alpha) * old level

- alpha close to 1 -> trust the latest month (almost the naive model).
- alpha close to 0 -> trust the long average.
The forecast for every future month is the last level (a flat line).
"""

import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing


def ets_forecast(
    history: pd.Series,
    horizon: int,
    smoothing_level: float | None = None,
) -> float:
    """
    Forecast the CPI change `horizon` months ahead with ETS.

    smoothing_level (alpha):
    - None (default): statsmodels learns alpha from the history only.
    - A number: alpha is fixed and the start level is the first value.
      Used in the tests so the result can be checked by hand.
    """

    if horizon < 1:
        raise ValueError("Horizon must be at least 1.")

    # Same cleaning as the baselines: drop the empty first month
    # and the hidden CPI of the origin month.
    values = history.dropna().to_numpy(dtype=float)

    if len(values) < 2:
        raise ValueError("ETS needs at least 2 values.")

    if smoothing_level is None:
        model = ExponentialSmoothing(
            values,
            trend=None,
            seasonal=None,
            initialization_method="estimated",
        )
        fitted = model.fit()
    else:
        model = ExponentialSmoothing(
            values,
            trend=None,
            seasonal=None,
            initialization_method="known",
            initial_level=values[0],
        )
        fitted = model.fit(smoothing_level=smoothing_level, optimized=False)

    # forecast(horizon) gives months 1..horizon. We need the last one.
    forecasts = fitted.forecast(horizon)

    return float(np.asarray(forecasts)[-1])


def ets_model(known: pd.DataFrame, horizon: int) -> float:
    """Wrapper for the evaluation loop: model(known_data, horizon)."""

    return ets_forecast(known["cpi_mom_pct"], horizon)
