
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


MARKET_COLUMNS = ("fx_log_change", "gold_local_pct", "gold_world_pct")


def add_market_changes(df: pd.DataFrame) -> pd.DataFrame:
    """Add the monthly changes of the dollar and gold (month t vs t-1)."""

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

    # Log change suits a currency that moves in big steps (floats)
    result["fx_log_change"] = np.log(result["egp_per_usd"]).diff()

    result["gold_local_pct"] = (
        result["gold24_egp_per_gram"].pct_change(fill_method=None) * 100
    )
    result["gold_world_pct"] = (
        result["gold_usd_per_oz"].pct_change(fill_method=None) * 100
    )

    return result


def get_information_set(df: pd.DataFrame, origin) -> pd.DataFrame:
    """
    Return only the data known at the end of month `origin` (ADR 0006):
    CPI up to origin-1, dollar and gold up to origin.

    Every model gets its data from here, so this is the leakage guard.
    """

    if "month" not in df.columns:
        raise ValueError("Missing required column: month")

    origin = pd.Period(origin, freq="M")

    result = df.copy()
    result["month"] = pd.PeriodIndex(result["month"], freq="M")

    result = result[result["month"] <= origin].copy()

    # CPI of the origin month is not published yet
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
    One row per forecast origin. `month` is the last month with published
    CPI (t-1), the origin is t, and the target is CPI change at t + horizon - 1.

    The last rows keep an empty target so they can be used for a real forecast.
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

    # Dollar and gold of the origin month (t) are already known, so take them from the next row
    for column in market_cols:
        result[f"{column}_origin"] = result[column].shift(-1)
        feature_cols.append(f"{column}_origin")

    result["origin_month"] = result["month"] + 1
    result["target_month"] = result["month"] + horizon

    result["target"] = (
        result["cpi_mom_pct"].shift(-horizon)
    )

    result = result.dropna(subset=feature_cols)

    columns = ["month", "origin_month", "target_month", *feature_cols, "target"]

    return result[columns].reset_index(drop=True)
