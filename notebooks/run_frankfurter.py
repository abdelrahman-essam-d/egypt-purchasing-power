"""Fetch daily USD/EGP rates from Frankfurter and save the month-end rate of each month."""

from pathlib import Path

import pandas as pd

from purchasing_power.config import END, START
from purchasing_power.ingest.frankfurter import fetch_data, save_data_csv, to_month_end

RAW_PATH = "data/raw/frankfurter_usd_egp.csv"
MONTHLY_PATH = Path("data/processed/usd_egp_monthly.csv")


def main():
    last_day = pd.Period(END, freq="M").end_time.strftime("%Y-%m-%d")

    data = fetch_data(start_date=f"{START}-01", end_date=last_day, quote="EGP", base="USD")
    save_data_csv(data, RAW_PATH)

    monthly = to_month_end(pd.DataFrame(data), START, END)
    MONTHLY_PATH.parent.mkdir(parents=True, exist_ok=True)
    monthly.to_csv(MONTHLY_PATH, index=False)

    print(f"Saved {len(monthly)} months to {MONTHLY_PATH}")


if __name__ == "__main__":
    main()
