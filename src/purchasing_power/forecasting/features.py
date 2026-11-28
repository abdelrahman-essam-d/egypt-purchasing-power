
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


def build_forecasting_frame(
    df: pd.DataFrame,
    horizon: int = 1,
    lags: tuple[int, ...] = (0, 1, 2, 3),
) -> pd.DataFrame:
    """
    Build a dataset for forecasting.

    Features use current and previous CPI changes.
    Target represents a future CPI change.
    """

    if horizon < 1:
        raise ValueError("Horizon must be at least 1.")

    if not lags or any(lag < 0 for lag in lags):
        raise ValueError("Lags must be non-negative.")

    if len(set(lags)) != len(lags):
        raise ValueError("Duplicate lags detected.")

    required_columns = {"month", "cpi_mom_pct"}

    missing_columns = required_columns - set(df.columns)

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {missing_columns}"
        )

    result = df[["month", "cpi_mom_pct"]].copy()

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

    for lag in lags:
        result[f"cpi_mom_lag_{lag}"] = (
            result["cpi_mom_pct"].shift(lag)
        )

    result["target"] = (
        result["cpi_mom_pct"].shift(-horizon)
    )

    result["target_month"] = (
        result["month"].shift(-horizon)
    )

    return result.dropna().reset_index(drop=True)
