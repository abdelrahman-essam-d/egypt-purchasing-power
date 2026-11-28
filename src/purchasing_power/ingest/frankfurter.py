from pathlib import Path

import pandas as pd
import requests


def fetch_data(
    start_date="2000-01-01",
    end_date="2026-03-31",
    quote="EGP",
    base="USD",
):

    url = "https://api.frankfurter.dev/v2/rates"

    params = {
        "from": start_date,
        "to": end_date,
        "base": base,
        "quotes": quote,
    }

    response = requests.get(url, params=params, timeout=30)
    response.raise_for_status()

    return response.json()


def save_data_csv(data, file_path):

    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    df = pd.DataFrame(data)
    df.to_csv(path, index=False, encoding="utf-8-sig")

    print(f"Saved successfully in {path}")

    return path


def to_month_end(daily: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    """Keep the last available day of each month between start and end."""

    if daily.empty:
        raise ValueError("No daily rates.")

    df = daily.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date")
    df["month"] = df["date"].dt.to_period("M")

    start = pd.Period(start, freq="M")
    end = pd.Period(end, freq="M")
    df = df[(df["month"] >= start) & (df["month"] <= end)]

    monthly = df.groupby("month").tail(1).copy()

    expected = pd.period_range(start, end, freq="M")
    missing = expected.difference(pd.PeriodIndex(monthly["month"]))
    if len(missing) > 0:
        raise ValueError(f"No rate for months: {list(missing.astype(str))}")

    monthly["date"] = monthly["date"].dt.strftime("%Y-%m-%d")
    monthly["month"] = monthly["month"].astype(str)

    return monthly[["date", "base", "quote", "rate", "month"]].reset_index(drop=True)
