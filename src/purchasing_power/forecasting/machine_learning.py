"""
Ridge regression on lagged CPI changes, with or without dollar and gold (ADR 0006).
Ridge keeps the weights small, which helps with only 50-110 training rows.
"""

import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.model_selection import GridSearchCV, TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from purchasing_power.forecasting.features import MARKET_COLUMNS, build_forecasting_frame

LAGS = (0, 1, 2, 3)
ALPHAS = [0.1, 1.0, 10.0, 100.0]
N_SPLITS = 5


def ridge_forecast(
    known: pd.DataFrame,
    horizon: int,
    lags: tuple[int, ...] = LAGS,
    market_cols: tuple[str, ...] = (),
) -> float:
    """Train Ridge on the known data and forecast `horizon` months ahead."""

    frame = build_forecasting_frame(
        known,
        horizon=horizon,
        lags=lags,
        market_cols=market_cols,
    )

    feature_cols = [
        column
        for column in frame.columns
        if column.startswith("cpi_mom_lag_") or column.endswith("_origin")
    ]

    train = frame[frame["target"].notna()]

    origin = known["month"].max()
    to_predict = frame[frame["origin_month"] == origin]

    if to_predict.empty:
        raise ValueError(f"No complete feature row for origin {origin}.")

    if len(train) < N_SPLITS + 1:
        raise ValueError("Not enough training rows for Ridge.")

    # Scaler inside the pipeline, so it is fitted on training rows only
    pipeline = Pipeline([
        ("scaler", StandardScaler()),
        ("ridge", Ridge()),
    ])

    # Pick alpha with time-ordered folds inside the training window
    search = GridSearchCV(
        pipeline,
        param_grid={"ridge__alpha": ALPHAS},
        cv=TimeSeriesSplit(n_splits=N_SPLITS),
        scoring="neg_mean_absolute_error",
    )

    search.fit(train[feature_cols], train["target"])

    prediction = search.predict(to_predict[feature_cols])

    return float(prediction[0])


def ridge_cpi_model(known: pd.DataFrame, horizon: int) -> float:
    return ridge_forecast(known, horizon)


def ridge_market_model(known: pd.DataFrame, horizon: int) -> float:
    return ridge_forecast(known, horizon, market_cols=MARKET_COLUMNS)
