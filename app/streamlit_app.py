"""Egypt Purchasing Power Tracker app. Run: streamlit run app/streamlit_app.py"""

from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from purchasing_power.analysis import (
    calculate_implied_fx,
    calculate_recovery,
    summarize_real_wages,
)
from purchasing_power.analytics.stress_testing import run_stress_scenario
from purchasing_power.config import END, START
from purchasing_power.time_machine import salary_time_machine, savings_comparison
from purchasing_power.transform import (
    build_monthly_min_wage,
    calculate_real_wage,
    calculate_real_wage_usd,
    standardize_month_col,
)

# Project folder, so the app works from any working directory
ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "data" / "processed" / "economic_indicators_monthly.csv"
MIN_WAGE_PATH = ROOT / "data" / "reference" / "min_wage.csv"
EVENTS_PATH = ROOT / "data" / "reference" / "events.csv"
RESULTS_DIR = ROOT / "reports" / "results"

SECTORS = ["government", "private"]

# Colour-blind safe colors, in a fixed order
COLORS = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#0ca30c"]


def line_chart(data, y_title: str, all_series: list[str] | None = None) -> None:
    """
    Line chart with years on the x-axis. `all_series` lists every line that
    can appear, so each line keeps its color when others are hidden.
    """

    if isinstance(data, pd.Series):
        data = data.to_frame()

    series = all_series or list(data.columns)

    # Altair needs one row per (date, line, value)
    long = data.reset_index(names="date").melt(
        "date", var_name="series", value_name="value"
    ).dropna()

    color = alt.Color(
        "series:N",
        title=None,
        scale=alt.Scale(domain=series, range=COLORS[:len(series)]),
        legend=alt.Legend(orient="top", values=list(data.columns)) if len(data.columns) > 1 else None,
    )

    chart = alt.Chart(long).mark_line(strokeWidth=2).encode(
        x=alt.X("date:T", title=None, axis=alt.Axis(format="%Y", tickCount="year")),
        y=alt.Y("value:Q", title=y_title),
        color=color,
        tooltip=[
            alt.Tooltip("date:T", title="month", format="%Y-%m"),
            alt.Tooltip("series:N", title="line"),
            alt.Tooltip("value:Q", format=",.2f"),
        ],
    )

    st.altair_chart(chart, width="stretch")


@st.cache_data
def load_data() -> pd.DataFrame:
    """Merge wages with CPI/dollar/gold and add real wages and implied FX."""

    economic = standardize_month_col(pd.read_csv(DATA_PATH))
    wages = build_monthly_min_wage(file_path=MIN_WAGE_PATH)

    df = pd.merge(wages, economic, on="month", how="inner")

    for sector in SECTORS:
        df = calculate_real_wage(df, wage_col=sector)
        df = calculate_real_wage_usd(df, real_wage_col=f"{sector}_real")

    df = calculate_implied_fx(df)

    df["date"] = df["month"].dt.to_timestamp()

    return df


def load_result(file_name: str) -> pd.DataFrame | None:
    """Read a result file, or None if missing. Not cached, so a missing file is not remembered."""

    path = RESULTS_DIR / file_name

    if not path.exists():
        return None

    return pd.read_csv(path)


def show_missing(script: str) -> None:
    st.info(f"Results not found. Run `python notebooks/{script}` first.")


def show_time_machine(df: pd.DataFrame) -> None:
    st.subheader("Salary Time Machine")
    st.write("Pick a salary and a month. See what it is worth in the latest month.")

    months = df["month"].astype(str).tolist()

    col1, col2 = st.columns(2)
    amount = col1.number_input("Salary (EGP)", min_value=1, value=5000, step=500)
    from_month = col2.selectbox("Month", months, index=0)

    result = salary_time_machine(df, amount, from_month, END)

    col1, col2, col3 = st.columns(3)
    col1.metric(f"Same buying power in {END}", f"{result['same_value_egp']:,.0f} EGP")
    col2.metric(
        "Lost if the salary never changed",
        f"{result['buying_power_lost_pct']:.1f}%",
    )
    col3.metric(
        "In dollars",
        f"${result['usd_now']:,.0f}",
        delta=f"{result['usd_now'] - result['usd_then']:,.0f} vs ${result['usd_then']:,.0f} then",
    )

    st.caption("Value = amount × CPI(latest) / CPI(month). Dollars use the official rate.")

    show_savings(df, amount, from_month)


def show_savings(df: pd.DataFrame, amount: float, from_month: str) -> None:
    st.subheader("Savings: cash, dollars or gold?")
    st.write(f"If you saved {amount:,.0f} EGP in {from_month}, what would it be worth in {END}?")

    result = savings_comparison(df, amount, from_month, END)

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Kept as cash", f"{result['cash_egp']:,.0f} EGP")
    col2.metric(f"Bought ${result['dollars']:,.0f}", f"{result['usd_egp']:,.0f} EGP")
    col3.metric(f"Bought {result['gold_grams']:,.2f} g of gold", f"{result['gold_egp']:,.0f} EGP")
    col4.metric("Needed to keep buying power", f"{result['needed_egp']:,.0f} EGP")

    # Same calculation for every month from from_month on
    start = df[df["month"].astype(str) == from_month].iloc[0]
    data = df[df["month"] >= start["month"]].set_index("date")

    chart = pd.DataFrame(index=data.index)
    chart["Cash"] = amount
    chart["Dollars"] = amount / start["egp_per_usd"] * data["egp_per_usd"]
    chart["Gold"] = amount / start["gold24_egp_per_gram"] * data["gold24_egp_per_gram"]
    chart["Needed (CPI)"] = amount * data["cpi_index"] / start["cpi_index"]
    line_chart(chart, "EGP")

    st.caption(
        "Cash means no bank interest. Gold ignores workmanship fees and the buy/sell spread. "
        "Dollars use the official rate, which was hard to get in some years. "
        "This describes the past and is not investment advice."
    )


def show_real_wages(df: pd.DataFrame) -> None:
    st.subheader("Q1 - Real minimum wage")

    sector = st.radio("Sector", SECTORS, horizontal=True)

    data = df.dropna(subset=[sector])

    st.write(f"**{sector.title()} minimum wage, EGP** (real = in {START} prices)")
    chart = data.set_index("date")[[sector, f"{sector}_real"]]
    chart.columns = ["Nominal", "Real"]
    line_chart(chart, "EGP")

    st.write(f"**{sector.title()} real wage in USD** (official rate)")
    line_chart(data.set_index("date")[f"{sector}_real_usd"], "USD")

    st.write("**Summary: first month vs latest month**")
    st.dataframe(summarize_real_wages(df).round(1), hide_index=True)


def show_recovery(df: pd.DataFrame) -> None:
    st.subheader("Q2 - Months to recover after each event")

    recovery = calculate_recovery(df, events_path=EVENTS_PATH)
    st.dataframe(recovery, hide_index=True)

    st.caption(
        "Recovery = first month from the event on where the real wage is back at "
        "the level of the month before the event. It shows timing, not cause."
    )


def show_fx_gap(df: pd.DataFrame) -> None:
    st.subheader("Q3 - Official vs gold-implied dollar")

    st.warning(
        "The implied rate comes from local vs world gold prices. It includes the local "
        "gold premium, so it is an indicator of pressure, **not** the parallel-market rate."
    )

    st.write("**EGP per USD**")
    rates = df.set_index("date")[["egp_per_usd", "implied_egp_per_usd"]]
    rates.columns = ["Official", "Gold-implied"]
    line_chart(rates, "EGP per USD")

    st.write("**Gap: (implied − official) / official, %**")
    line_chart(df.set_index("date")["implied_fx_gap_pct"], "%")

    with st.expander("Table"):
        table = df[["month", "egp_per_usd", "implied_egp_per_usd", "implied_fx_gap_pct"]]
        st.dataframe(table.astype({"month": str}).round(2), hide_index=True)


def show_stress(df: pd.DataFrame) -> None:
    st.subheader("Stress test - what if?")
    st.write(f"Start from {END} and apply a shock. No randomness: same inputs, same answer.")

    latest = df.iloc[-1]

    # Real wages are in START-month prices
    base_cpi = df.loc[df["month"] == pd.Period(START, freq="M"), "cpi_index"].iloc[0]

    sector = st.radio("Sector ", SECTORS, horizontal=True)
    fx_shock = st.slider("Dollar goes up by (%)", 0, 100, 10)
    inflation_shock = st.slider("Prices go up by (%)", 0, 100, 10)
    wage_growth = st.slider("Minimum wage goes up by (%)", 0, 100, 0)

    result = run_stress_scenario(
        wage=latest[sector],
        cpi=latest["cpi_index"],
        exchange_rate=latest["egp_per_usd"],
        fx_shock_pct=fx_shock,
        inflation_shock_pct=inflation_shock,
        wage_growth_pct=wage_growth,
        base_cpi=base_cpi,
    )

    col1, col2, col3 = st.columns(3)
    col1.metric(
        f"Real wage (EGP, {START} prices)",
        f"{result['new_real_wage']:,.0f}",
        delta=f"{result['impact_pct']:.1f}%",
    )
    col2.metric("Real wage in USD, before", f"${result['current_real_wage_usd']:,.1f}")
    col3.metric("Real wage in USD, after", f"${result['new_real_wage_usd']:,.1f}")


def show_forecasts() -> None:
    st.subheader("Forecasting monthly inflation (ADR 0006)")

    metrics = load_result("forecast_metrics.csv")
    forecasts = load_result("forecasts.csv")

    if metrics is None or forecasts is None:
        show_missing("run_forecasting.py")
        return

    horizon = st.radio("Horizon (months)", [1, 3], horizontal=True)

    st.write("**Relative MAE vs naive** (below 1 = better than naive)")
    table = metrics[(metrics["sample"] == "all") & (metrics["horizon"] == horizon)]
    table = table.pivot(index="model", columns="period", values="relative_mae")
    st.dataframe(table.round(3).sort_values("dev"))

    models = st.multiselect(
        "Models on the chart",
        sorted(forecasts["model"].unique()),
        default=["naive", "ridge_cpi"],
    )

    data = forecasts[forecasts["horizon"] == horizon]
    chart = data.pivot(index="target_month", columns="model", values="forecast")[models]
    chart["actual"] = data.groupby("target_month")["actual"].first()
    chart.index = pd.PeriodIndex(chart.index, freq="M").to_timestamp()

    st.write("**CPI change, % per month: forecast vs actual**")
    all_lines = ["actual", *sorted(forecasts["model"].unique())]
    line_chart(chart, "% per month", all_series=all_lines)

    st.caption(
        "Models were chosen on the dev period (targets up to Feb 2026). "
        "The holdout (Mar-Sep 2026) has only 7 targets: a description, not proof."
    )
    st.warning(
        "Only 120 months of data are available, so the models train on 48 to 110 "
        "months. Results may be weaker or change with more data. Better than naive "
        "does not mean precise: the typical error is about 0.7 points a month."
    )


def show_anomalies() -> None:
    st.subheader("Anomaly detection (ADR 0007)")

    flags = load_result("anomaly_flags.csv")
    scores = load_result("anomaly_scores.csv")

    if flags is None or scores is None:
        show_missing("run_anomaly.py")
        return

    feature = st.selectbox(
        "Feature",
        ["fx_log_change", "gap_change", "cpi_mom_pct", "gold_local_pct"],
    )

    chart = flags.copy()
    chart["date"] = pd.PeriodIndex(chart["month"], freq="M").to_timestamp()

    st.write(f"**{feature}**")
    line_chart(chart.set_index("date")[feature], feature)

    methods = ["robust_zscore", "forest_retrospective", "forest_expanding"]
    flag_columns = [f"{method}_flagged" for method in methods]

    st.write("**Flagged months**")
    flagged = flags[flags[flag_columns].any(axis=1)][["month", *flag_columns]]
    flagged.columns = ["month", *methods]
    st.dataframe(flagged, hide_index=True)

    st.write("**Score against the 6 pre-registered events** (±1 month)")
    st.dataframe(scores, hide_index=True)

    events = pd.read_csv(EVENTS_PATH)
    with st.expander("Events"):
        st.dataframe(events[["event_id", "month", "type", "description"]], hide_index=True)


st.set_page_config(page_title="Egypt Purchasing Power", layout="wide")

st.title("Egypt Purchasing Power Tracker")
st.caption(f"Monthly data {START} to {END}: CPI, official dollar, local and world gold.")

df = load_data()

tabs = st.tabs([
    "Time Machine",
    "Real wages",
    "Recovery",
    "FX gap",
    "Stress test",
    "Forecasts",
    "Anomalies",
])

with tabs[0]:
    show_time_machine(df)
with tabs[1]:
    show_real_wages(df)
with tabs[2]:
    show_recovery(df)
with tabs[3]:
    show_fx_gap(df)
with tabs[4]:
    show_stress(df)
with tabs[5]:
    show_forecasts()
with tabs[6]:
    show_anomalies()
