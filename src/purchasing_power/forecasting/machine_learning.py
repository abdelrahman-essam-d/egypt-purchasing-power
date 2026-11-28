"""
Machine learning forecast: Ridge regression on lagged features (ADR 0006).

Ridge is linear regression with a penalty that keeps the weights small.
With only ~50-110 training rows, a plain regression would over-fit the
noise. The penalty strength is called alpha: bigger alpha = simpler model.

Everything below is decided BEFORE looking at the evaluation results:
- lags: CPI change of the last 4 known months (0, 1, 2, 3).
- alpha: picked from a fixed list using the training window only.
- two versions: CPI history only, and CPI + dollar + gold.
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
    """
    Train Ridge on the known data and forecast `horizon` months ahead.

    `known` comes from get_information_set(), so it ends at the origin month.
    """

    # 1) Turn the known data into rows of (features -> target).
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

    # 2) Training rows = rows whose target is already published.
    train = frame[frame["target"].notna()]

    # 3) The row to predict = the row that stands at our origin month.
    origin = known["month"].max()
    to_predict = frame[frame["origin_month"] == origin]

    if to_predict.empty:
        raise ValueError(f"No complete feature row for origin {origin}.")

    if len(train) < N_SPLITS + 1:
        raise ValueError("Not enough training rows for Ridge.")

    # 4) Scaling + Ridge in one pipeline, so the scaler is fitted
    #    on training data only (never on the month we predict).
    pipeline = Pipeline([
        ("scaler", StandardScaler()),
        ("ridge", Ridge()),
    ])

    # 5) Pick alpha with time-ordered folds INSIDE the training window:
    #    each fold trains on earlier months and tests on later months.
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
    """Ridge version 1: CPI history only."""

    return ridge_forecast(known, horizon)


def ridge_market_model(known: pd.DataFrame, horizon: int) -> float:
    """Ridge version 2: CPI history + dollar and gold of the origin month."""

    return ridge_forecast(known, horizon, market_cols=MARKET_COLUMNS)
