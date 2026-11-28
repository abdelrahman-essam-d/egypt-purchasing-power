"""
Promise from ADR 0003: the code is not tied to 120 months.

This test builds a fake 240-month world (2005-01 to 2024-12) with numbers
simple enough to check by hand, and runs the whole pipeline on it.
If any function had "120" hidden inside, this test would break.
"""

import numpy as np
import pandas as pd
import pytest

from purchasing_power.analysis import calculate_implied_fx, calculate_recovery
from purchasing_power.anomaly import build_anomaly_features, score_against_events, zscore_flags
from purchasing_power.forecasting.baselines import naive_model
from purchasing_power.forecasting.evaluation import mae, rolling_origin_forecasts
from purchasing_power.forecasting.features import add_market_changes, calculate_cpi_mom
from purchasing_power.transform import (
    build_monthly_min_wage,
    calculate_real_wage,
    calculate_real_wage_usd,
)
from purchasing_power.validate import validate_dataset, validate_reference_tables

START = "2005-01"
END = "2024-12"
FLOAT_MONTH = "2015-01"  # the dollar jumps from 5 to 10 here
N_MONTHS = 240


@pytest.fixture
def economic():
    """
    - CPI grows exactly 1% every month.
    - Dollar = 5 before the float, 10 after, with a tiny wiggle.
    - Local gold is always 5% above (world gold x official dollar),
      so the implied-dollar gap is exactly 5% every month.
    """

    months = pd.period_range(START, END, freq="M")
    i = np.arange(N_MONTHS)

    fx = np.where(months < pd.Period(FLOAT_MONTH, freq="M"), 5.0, 10.0)
    fx = fx * (1 + 0.002 * np.sin(i))

    gold_world = 1000 + 5 * np.sin(i)
    gold_local = gold_world / 31.1035 * fx * 1.05

    return pd.DataFrame({
        "month": months.astype(str),
        "cpi_index": 100 * 1.01 ** i,
        "egp_per_usd": fx,
        "gold24_egp_per_gram": gold_local,
        "gold_usd_per_oz": gold_world,
    })


@pytest.fixture
def reference_files(tmp_path):
    """Small min_wage.csv and events.csv in a temporary folder."""

    min_wage = pd.DataFrame({
        "sector": ["government", "government", "private"],
        "amount_egp": [1000, 2000, 1500],
        "announce_date": ["", "", ""],
        "effective_date": ["2004-01-01", "2015-07-01", "2010-01-01"],
        "source_1": ["test"] * 3,
        "source_2": [""] * 3,
        "confidence": ["high"] * 3,
        "note": [""] * 3,
    })

    events = pd.DataFrame({
        "event_id": ["E1"],
        "event_date": ["2015-01-15"],
        "month": [FLOAT_MONTH],
        "type": ["official_float"],
        "description": ["synthetic float"],
        "fx_before_egp_per_usd": [5.0],
        "fx_after_egp_per_usd": [10.0],
        "policy_rate_change_bp": [""],
        "source_1": ["test"],
        "source_2": ["test"],
        "confidence": ["high"],
        "note": [""],
    })

    min_wage_path = tmp_path / "min_wage.csv"
    events_path = tmp_path / "events.csv"
    min_wage.to_csv(min_wage_path, index=False)
    events.to_csv(events_path, index=False)

    return min_wage_path, events_path


def test_validation_accepts_240_months(economic, reference_files, monkeypatch):
    validate_dataset(
        economic,
        month_col="month",
        value_cols=["cpi_index", "egp_per_usd", "gold24_egp_per_gram", "gold_usd_per_oz"],
        start=START,
        end=END,
    )

    # validate.py did `from config import START, END`, so it holds its own copy.
    # We change THAT copy, exactly as if config.py said 2005-01 .. 2024-12.
    monkeypatch.setattr("purchasing_power.validate.START", START)
    monkeypatch.setattr("purchasing_power.validate.END", END)

    min_wage_path, events_path = reference_files
    assert validate_reference_tables(min_wage_path, events_path)


def test_wage_series_and_recovery_on_240_months(economic, reference_files):
    min_wage_path, events_path = reference_files

    wages = build_monthly_min_wage(file_path=min_wage_path, start=START, end=END)
    assert len(wages) == N_MONTHS

    economic = economic.copy()
    economic["month"] = pd.PeriodIndex(economic["month"], freq="M")
    df = pd.merge(wages, economic, on="month", how="inner")

    for sector in ["government", "private"]:
        df = calculate_real_wage(df, wage_col=sector, base_month=START)
        df = calculate_real_wage_usd(df, real_wage_col=f"{sector}_real")

    assert len(df) == N_MONTHS

    # In the base month, real wage = nominal wage.
    assert df.loc[0, "government_real"] == pytest.approx(1000)

    recovery = calculate_recovery(df, events_path=events_path)
    government = recovery[recovery["sector"] == "government"].iloc[0]

    # Baseline = Dec 2014 (wage 1000). Prices rise 1% a month, so real wage
    # keeps falling until the raise to 2000 in Jul 2015:
    # 2000 / 1.01^7 = 1866 > 1000 -> recovered in Jul 2015 = 7 months.
    assert government["status"] == "recovered"
    assert government["recovery_month"] == "2015-07"
    assert government["months_to_recover"] == 7


def test_implied_fx_on_240_months(economic):
    result = calculate_implied_fx(economic)

    assert len(result) == N_MONTHS
    # Local gold was built 5% above the official price -> gap is 5% every month.
    assert np.allclose(result["implied_fx_gap_pct"], 5)


def test_forecasting_on_240_months(economic):
    df = add_market_changes(calculate_cpi_mom(economic))

    forecasts = rolling_origin_forecasts(
        df, naive_model, "naive", horizon=1, holdout_start="2024-06"
    )

    # CPI change exists from month 2 (index 1). At origin index k we know
    # indexes 1..k-1, so 48 known values first happen at k = 49.
    # Origins 49..239 -> 191 forecasts. Holdout = Jun..Dec 2024 = 7.
    assert len(forecasts) == N_MONTHS - 49
    assert (forecasts["period"] == "holdout").sum() == 7

    # CPI grows exactly 1% every month, so naive is always right.
    assert mae(forecasts["abs_error"]) == pytest.approx(0, abs=1e-9)


def test_anomaly_on_240_months(economic):
    features = build_anomaly_features(economic)
    assert len(features) == N_MONTHS - 1  # first month has no change

    flags = zscore_flags(features)
    score = score_against_events(flags, [FLOAT_MONTH])

    # The jump from 5 to 10 must be found.
    assert score["detected"] == 1
