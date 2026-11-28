import numpy as np
import pandas as pd
import pytest

from purchasing_power.forecasting.baselines import drift_forecast, naive_forecast
from purchasing_power.forecasting.features import calculate_cpi_mom, get_information_set


@pytest.fixture
def history():
    return pd.Series([1.0, 2.0, 4.0])


# ---------------------------------------------------------------------------
# Naive
# ---------------------------------------------------------------------------


def test_naive_returns_last_value(history):
    assert naive_forecast(history, horizon=1) == pytest.approx(4)


def test_naive_is_same_for_every_horizon(history):
    assert naive_forecast(history, horizon=3) == pytest.approx(4)


# ---------------------------------------------------------------------------
# Drift (hand calculation: average step = (4 - 1) / 2 = 1.5)
# ---------------------------------------------------------------------------


def test_drift_horizon_1(history):
    # 4 + 1 * 1.5
    assert drift_forecast(history, horizon=1) == pytest.approx(5.5)


def test_drift_horizon_3(history):
    # 4 + 3 * 1.5
    assert drift_forecast(history, horizon=3) == pytest.approx(8.5)


def test_drift_of_flat_history_is_flat():
    flat = pd.Series([3.0, 3.0, 3.0])

    assert drift_forecast(flat, horizon=3) == pytest.approx(3)


def test_drift_needs_two_values():
    with pytest.raises(ValueError):
        drift_forecast(pd.Series([1.0]), horizon=1)


# ---------------------------------------------------------------------------
# Shared checks
# ---------------------------------------------------------------------------


def test_empty_values_are_ignored():
    # Empty at the start (first month) and at the end (origin month CPI).
    history = pd.Series([np.nan, 1.0, 2.0, 4.0, np.nan])

    assert naive_forecast(history, horizon=1) == pytest.approx(4)
    assert drift_forecast(history, horizon=1) == pytest.approx(5.5)


@pytest.mark.parametrize("model", [naive_forecast, drift_forecast])
def test_invalid_horizon(model, history):
    with pytest.raises(ValueError):
        model(history, horizon=0)


@pytest.mark.parametrize("model", [naive_forecast, drift_forecast])
def test_empty_history(model):
    with pytest.raises(ValueError):
        model(pd.Series([np.nan, np.nan]), horizon=1)


def test_naive_uses_only_known_cpi():
    """
    At the end of May the latest published CPI is April,
    so naive must return April's change, not May's.
    """

    data = pd.DataFrame({
        "month": ["2025-01", "2025-02", "2025-03", "2025-04", "2025-05"],
        "cpi_index": [100, 102, 105, 108, 110],
    })

    known = get_information_set(calculate_cpi_mom(data), origin="2025-05")

    forecast = naive_forecast(known["cpi_mom_pct"], horizon=1)

    # April: 105 -> 108
    assert forecast == pytest.approx((108 / 105 - 1) * 100)
