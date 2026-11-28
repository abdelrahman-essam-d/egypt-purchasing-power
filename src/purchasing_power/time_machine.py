"""
Salary Time Machine: what is a salary from month X worth in month Y?

Same idea as the real wage (docs/definitions.md), for any amount:
    value in month Y = amount x CPI(Y) / CPI(X)
"""

import pandas as pd


def salary_time_machine(
    df: pd.DataFrame,
    amount: float,
    from_month,
    to_month,
) -> dict:
    """
    Move an EGP amount from `from_month` to `to_month`.

    Returns:
    - same_value_egp: EGP needed in to_month to buy what `amount` bought in from_month.
    - usd_then / usd_now: the amount in dollars at each month's official rate.
    - buying_power_lost_pct: how much a salary that did NOT change lost.
    """

    if amount <= 0:
        raise ValueError("Amount must be positive.")

    months = pd.PeriodIndex(df["month"], freq="M")
    from_month = pd.Period(from_month, freq="M")
    to_month = pd.Period(to_month, freq="M")

    if from_month not in months or to_month not in months:
        raise ValueError("Month is outside the data.")

    row_from = df[months == from_month].iloc[0]
    row_to = df[months == to_month].iloc[0]

    cpi_ratio = row_to["cpi_index"] / row_from["cpi_index"]

    return {
        "same_value_egp": amount * cpi_ratio,
        "usd_then": amount / row_from["egp_per_usd"],
        "usd_now": amount / row_to["egp_per_usd"],
        "buying_power_lost_pct": (1 - 1 / cpi_ratio) * 100,
    }
