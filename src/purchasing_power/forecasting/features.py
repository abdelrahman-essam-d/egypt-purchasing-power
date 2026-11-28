
import numpy as np
import pandas as pd


def calculate_cpi_mom(df: pd.DataFrame) -> pd.DataFrame:
    """
    Calculate monthly CPI percentage change.
    """

    required_columns = {"month", "cpi_index"}

    missing_columns = required_columns - set(df.columns)

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {missing_columns}"
        )

    result = df.copy()

    result["month"] = pd.PeriodIndex(
        result["month"],
        freq="M",
    )

    result = result.sort_values("month").reset_index(drop=True)

    if result["month"].duplicated().any():
        raise ValueError("Duplicate months detected.")

    if result["cpi_index"].isna().any():
        raise ValueError("CPI contains missing values.")

    if (result["cpi_index"] <= 0).any():
        raise ValueError("CPI values must be positive.")

    expected_months = pd.period_range(
        start=result["month"].min(),
        end=result["month"].max(),
        freq="M",
    )

    if not result["month"].equals(
        pd.Series(expected_months, name="month")
    ):
        raise ValueError("Missing months detected.")

    result["cpi_mom_pct"] = (
        result["cpi_index"].pct_change(fill_method=None) * 100
    )

    return result


# The monthly change columns that add_market_changes() creates.
MARKET_COLUMNS = ("fx_log_change", "gold_local_pct", "gold_world_pct")


def add_market_changes(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add the monthly changes of the dollar and gold prices.

    Each change only uses this month and the month before it,
    so it never looks at the future.
    """

    required_columns = {
        "month",
        "egp_per_usd",
        "gold24_egp_per_gram",
        "gold_usd_per_oz",
    }

    missing_columns = required_columns - set(df.columns)

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {missing_columns}"
        )

    result = df.copy()

    result["month"] = pd.PeriodIndex(result["month"], freq="M")
    result = result.sort_values("month").reset_index(drop=True)

    # Log change for the dollar: log(this month / last month).
    # A log change treats a jump up and a jump down the same way,
    # which suits a currency that moves in big steps (floats).
    result["fx_log_change"] = np.log(result["egp_per_usd"]).diff()

    # Simple percentage change for gold.
    result["gold_local_pct"] = (
        result["gold24_egp_per_gram"].pct_change(fill_method=None) * 100
    )
    result["gold_world_pct"] = (
        result["gold_usd_per_oz"].pct_change(fill_method=None) * 100
    )

    return result


def get_information_set(df: pd.DataFrame, origin) -> pd.DataFrame:
    """
    Return only the data that was known at the end of month `origin`.

    Rule from ADR 0006:
    - CPI is published late, so at the end of month t we only know CPI up to t-1.
    - Dollar and gold prices are known up to month t.

    Every model must get its data from this function. This is the one
    place that stops future data from leaking into a forecast.
    """

    if "month" not in df.columns:
        raise ValueError("Missing required column: month")

    origin = pd.Period(origin, freq="M")

    result = df.copy()
    result["month"] = pd.PeriodIndex(result["month"], freq="M")

    # 1) Remove every month after the origin.
    result = result[result["month"] <= origin].copy()

    # 2) The CPI of the origin month itself is not published yet.
    for column in ["cpi_index", "cpi_mom_pct"]:
        if column in result.columns:
            result.loc[result["month"] == origin, column] = np.nan

    return result.sort_values("month").reset_index(drop=True)


def build_forecasting_frame(
    df: pd.DataFrame,
    horizon: int = 1,
    lags: tuple[int, ...] = (0, 1, 2, 3),
    market_cols: tuple[str, ...] = (),
) -> pd.DataFrame:
    """
    Build a dataset for forecasting.

    Each row is one forecast origin:
    - month: the latest month with a published CPI (t-1).
    - origin_month: the month we stand in when we forecast (t = month + 1).
    - cpi_mom_lag_k: CPI change k months before `month`.
    - market columns: dollar and gold changes of the origin month (known at t).
    - target: CPI change `horizon` months after `month` (= t + horizon - 1).

    Rows whose target is not known yet are kept with an empty target,
    so the last row can be used to make a real forecast.
    """

    if horizon < 1:
        raise ValueError("Horizon must be at least 1.")

    if not lags or any(lag < 0 for lag in lags):
        raise ValueError("Lags must be non-negative.")

    if len(set(lags)) != len(lags):
        raise ValueError("Duplicate lags detected.")

    required_columns = {"month", "cpi_mom_pct", *market_cols}

    missing_columns = required_columns - set(df.columns)

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {missing_columns}"
        )

    result = df[["month", "cpi_mom_pct", *market_cols]].copy()

    result = result.sort_values("month").reset_index(drop=True)

    if result["month"].duplicated().any():
        raise ValueError("Duplicate months detected.")

    expected_months = pd.period_range(
        start=result["month"].min(),
        end=result["month"].max(),
        freq="M",
    )

    if not result["month"].equals(
        pd.Series(expected_months, name="month")
    ):
        raise ValueError("Missing months detected.")

    feature_cols = []

    for lag in lags:
        result[f"cpi_mom_lag_{lag}"] = (
            result["cpi_mom_pct"].shift(lag)
        )
        feature_cols.append(f"cpi_mom_lag_{lag}")

    # The row's month is t-1, and the origin is the month after it (t).
    # The dollar and gold of month t are already known at the origin,
    # so we take them from the next row with shift(-1).
    for column in market_cols:
        result[f"{column}_origin"] = result[column].shift(-1)
        feature_cols.append(f"{column}_origin")

    result["origin_month"] = result["month"] + 1
    result["target_month"] = result["month"] + horizon

    result["target"] = (
        result["cpi_mom_pct"].shift(-horizon)
    )

    # Keep only rows with complete features. The target may be empty.
    result = result.dropna(subset=feature_cols)

    columns = ["month", "origin_month", "target_month", *feature_cols, "target"]

    return result[columns].reset_index(drop=True)
