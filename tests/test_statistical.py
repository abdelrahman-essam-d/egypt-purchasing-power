import numpy as np
import pandas as pd
import pytest

from purchasing_power.forecasting.baselines import naive_forecast
from purchasing_power.forecasting.evaluation import forecast_at_origin
from purchasing_power.forecasting.statistical import ets_forecast, ets_model


@pytest.fixture
def history():
    return pd.Series([1.0, 2.0, 4.0])


def test_ets_by_hand_with_fixed_alpha(history):
    """
    alpha = 0.5, start level = first value = 1

    after 1: 0.5 * 1 + 0.5 * 1    = 1
    after 2: 0.5 * 2 + 0.5 * 1    = 1.5
    after 4: 0.5 * 4 + 0.5 * 1.5  = 2.75  <- forecast
    """

    result = ets_forecast(history, horizon=1, smoothing_level=0.5)

    assert result == pytest.approx(2.75)


def test_ets_with_alpha_1_is_the_naive_model(history):
    # alpha = 1 means "only trust the latest month" = naive.
    result = ets_forecast(history, horizon=1, smoothing_level=1.0)

    assert result == pytest.approx(naive_forecast(history, horizon=1))


def test_ets_forecast_is_flat_across_horizons():
    # No trend -> the same value for 1 month and 3 months ahead.
    values = pd.Series([1.0, 2, 4, 3, 5, 6, 2, 3, 4, 3, 5, 4])

    one_month = ets_forecast(values, horizon=1)
    three_months = ets_forecast(values, horizon=3)

    assert one_month == pytest.approx(three_months)


def test_ets_stays_inside_history_range():
    # The level is a weighted average, so it cannot leave the data range.
    values = pd.Series([1.0, 2, 4, 3, 5, 6, 2, 3, 4, 3, 5, 4])

    result = ets_forecast(values, horizon=1)

    assert values.min() <= result <= values.max()


def test_ets_of_flat_history_is_flat():
    flat = pd.Series([3.0] * 10)

    assert ets_forecast(flat, horizon=1) == pytest.approx(3)


def test_ets_ignores_empty_values(history):
    with_gaps = pd.Series([np.nan, 1.0, 2.0, 4.0, np.nan])

    assert ets_forecast(with_gaps, 1, smoothing_level=0.5) == pytest.approx(
        ets_forecast(history, 1, smoothing_level=0.5)
    )


def test_ets_invalid_inputs():
    with pytest.raises(ValueError):
        ets_forecast(pd.Series([1.0, 2.0]), horizon=0)

    with pytest.raises(ValueError):
        ets_forecast(pd.Series([1.0]), horizon=1)


@pytest.mark.parametrize("horizon", [1, 3])
def test_ets_does_not_change_when_future_changes(horizon):
    data = pd.DataFrame({
        "month": pd.period_range("2024-01", "2025-06", freq="M"),
        "cpi_mom_pct": [np.nan, 1, 2, 4, 3, 5, 6, 2, 3, 4, 3, 5, 4, 2, 3, 6, 5, 4],
    })
    origin = pd.Period("2025-02", freq="M")

    before = forecast_at_origin(data, origin, horizon, ets_model)

    changed = data.copy()
    changed.loc[changed["month"] >= origin, "cpi_mom_pct"] = 999

    after = forecast_at_origin(changed, origin, horizon, ets_model)

    assert before == pytest.approx(after)
