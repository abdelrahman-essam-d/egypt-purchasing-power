"""Headline chart for the README: the government minimum wage indexed to the first month = 100."""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from purchasing_power.config import START
from purchasing_power.transform import (
    build_monthly_min_wage,
    calculate_real_wage,
    standardize_month_col,
)

OUTPUT = Path("reports/figures/headline.png")

# Same colors as the app (checked for colour blindness)
LINES = [
    ("Nominal (EGP)", "#3987e5"),
    ("Real (after inflation)", "#199e70"),
    ("In US dollars", "#d95926"),
]


def main():
    economic = standardize_month_col(pd.read_csv("data/processed/economic_indicators_monthly.csv"))
    wages = build_monthly_min_wage()
    df = pd.merge(wages, economic, on="month", how="inner")
    df = calculate_real_wage(df, wage_col="government")

    first = df.iloc[0]
    usd = df["government"] / df["egp_per_usd"]
    first_usd = first["government"] / first["egp_per_usd"]

    # Index every line to 100 in the first month, so all share one axis
    index = pd.DataFrame({
        "Nominal (EGP)": df["government"] / first["government"] * 100,
        "In US dollars": usd / first_usd * 100,
        "Real (after inflation)": df["government_real"] / first["government_real"] * 100,
    })
    dates = df["month"].dt.to_timestamp()

    events = pd.read_csv("data/reference/events.csv")

    fig, ax = plt.subplots(figsize=(10, 5.2))

    for month in events["month"]:
        ax.axvline(pd.Period(month, freq="M").to_timestamp(), color="#b0b0b0", linewidth=1, linestyle="--", zorder=1)

    ax.axhline(100, color="#808080", linewidth=1, zorder=1)

    for name, color in LINES:
        ax.plot(dates, index[name], color=color, linewidth=2, label=name, zorder=2)
        ax.annotate(
            f"{index[name].iloc[-1]:.0f}",
            (dates.iloc[-1], index[name].iloc[-1]),
            xytext=(6, 0),
            textcoords="offset points",
            va="center",
            fontsize=10,
            color="#333333",
        )

    ax.set_title(
        f"Government minimum wage, {START} = 100 (dashed lines = currency events)",
        loc="left",
        fontsize=12,
    )
    ax.set_ylabel("Index")
    ax.legend(loc="upper left", frameon=False)
    ax.grid(axis="y", alpha=0.3)
    for side in ["top", "right"]:
        ax.spines[side].set_visible(False)

    fig.tight_layout()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT, dpi=150, facecolor="white")
    plt.close(fig)

    print(f"Saved {OUTPUT}")


if __name__ == "__main__":
    main()
