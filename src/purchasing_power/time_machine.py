"""
Salary Time Machine: what is a salary from month X worth in month Y?

Same idea as the real wage (docs/definitions.md), for any amount:
    value in month Y = amount x CPI(Y) / CPI(X)
"""

import pandas as pd


def _get_rows(df: pd.DataFrame, amount: float, from_month, to_month):
    """Check the inputs and return the data rows of the two months."""

    if amount <= 0:
        raise ValueError("Amount must be positive.")

    months = pd.PeriodIndex(df["month"], freq="M")
    from_month = pd.Period(from_month, freq="M")
    to_month = pd.Period(to_month, freq="M")

    if from_month not in months or to_month not in months:
        raise ValueError("Month is outside the data.")

    row_from = df[months == from_month].iloc[0]
    row_to = df[months == to_month].iloc[0]

    return row_from, row_to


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

    row_from, row_to = _get_rows(df, amount, from_month, to_month)

    cpi_ratio = row_to["cpi_index"] / row_from["cpi_index"]

    return {
        "same_value_egp": amount * cpi_ratio,
        "usd_then": amount / row_from["egp_per_usd"],
        "usd_now": amount / row_to["egp_per_usd"],
        "buying_power_lost_pct": (1 - 1 / cpi_ratio) * 100,
    }


def savings_comparison(
    df: pd.DataFrame,
    amount: float,
    from_month,
    to_month,
) -> dict:
    """
    Value in to_month of `amount` EGP saved in from_month as cash, dollars or gold.
    No bank interest, gold fees or buy/sell spread; dollars at the official rate.
    """

    row_from, row_to = _get_rows(df, amount, from_month, to_month)

    dollars = amount / row_from["egp_per_usd"]
    grams = amount / row_from["gold24_egp_per_gram"]

    return {
        "cash_egp": float(amount),
        "usd_egp": float(dollars * row_to["egp_per_usd"]),
        "gold_egp": float(grams * row_to["gold24_egp_per_gram"]),
        # What the amount must grow to just to keep its buying power
        "needed_egp": float(amount * row_to["cpi_index"] / row_from["cpi_index"]),
        "dollars": float(dollars),
        "gold_grams": float(grams),
    }
