"""
ETS forecast: simple exponential smoothing, no trend or seasonality (ADR 0006).
level = alpha * this month + (1 - alpha) * old level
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
    Forecast the CPI change `horizon` months ahead.
    If smoothing_level is None, alpha is learned; otherwise it is fixed (for tests).
    """

    if horizon < 1:
        raise ValueError("Horizon must be at least 1.")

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

    # forecast(horizon) returns months 1..horizon; keep the last one
    forecasts = fitted.forecast(horizon)

    return float(np.asarray(forecasts)[-1])


def ets_model(known: pd.DataFrame, horizon: int) -> float:
    return ets_forecast(known["cpi_mom_pct"], horizon)
