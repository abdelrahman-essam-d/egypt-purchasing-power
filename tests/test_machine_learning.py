import numpy as np
import pandas as pd
import pytest

from purchasing_power.forecasting.evaluation import (
    forecast_at_origin,
    mae,
    rolling_origin_forecasts,
)
from purchasing_power.forecasting.features import MARKET_COLUMNS, add_market_changes
from purchasing_power.forecasting.machine_learning import (
    ridge_cpi_model,
    ridge_market_model,
)


def make_data(cpi_mom, fx_changes):
    """
    Build a small dataset in the same shape as the real one.

    cpi_mom: CPI change of every month (first one should be empty).
    fx_changes: log change of the dollar every month.
    Gold is kept flat, so its changes are 0.
    """

    n = len(cpi_mom)

    data = pd.DataFrame({
        "month": pd.period_range("2020-01", periods=n, freq="M"),
        "cpi_mom_pct": cpi_mom,
        # Rebuild the price from its log changes: price = 10 * e^(sum of changes)
        "egp_per_usd": 10 * np.exp(np.cumsum(fx_changes)),
        "gold24_egp_per_gram": [100.0] * n,
        "gold_usd_per_oz": [1000.0] * n,
    })

    return add_market_changes(data)


@pytest.fixture
def linked_data():
    """
    CPI change of a month = 1 + 20 * dollar change of the SAME month.

    At the origin the dollar of month t is known but its CPI is not,
    so only the market version of Ridge can use this link.
    """

    rng = np.random.default_rng(seed=0)
    fx = rng.normal(0, 0.05, size=60)

    cpi_mom = 1 + 20 * fx
    cpi_mom[0] = np.nan

    return make_data(cpi_mom, fx)


def test_constant_history_gives_constant_forecast():
    cpi_mom = [np.nan] + [2.0] * 39
    data = make_data(cpi_mom, np.zeros(40))

    origin = data["month"].max()

    assert forecast_at_origin(data, origin, 1, ridge_cpi_model) == pytest.approx(2)


def test_ridge_learns_a_repeating_pattern():
    # 1, 3, 1, 3, ... -> after a 3 comes a 1.
    # The extra 1.0 at the end is the origin month (its CPI gets hidden).
    cpi_mom = [np.nan] + [1.0, 3.0] * 20 + [1.0]
    data = make_data(cpi_mom, np.zeros(42))

    # Origin = last month (CPI hidden). Latest known value is a 3,
    # so the next value should be close to 1, not 3.
    origin = data["month"].max()
    latest_known = data["cpi_mom_pct"].iloc[-2]
    assert latest_known == 3

    forecast = forecast_at_origin(data, origin, 1, ridge_cpi_model)

    assert forecast < 2


def test_market_features_help_when_dollar_drives_cpi(linked_data):
    cpi_only = rolling_origin_forecasts(
        linked_data, ridge_cpi_model, "ridge_cpi", horizon=1, initial_train_size=45
    )
    with_market = rolling_origin_forecasts(
        linked_data, ridge_market_model, "ridge_market", horizon=1, initial_train_size=45
    )

    # The market version sees this month's dollar, so it should be much better.
    assert mae(with_market["abs_error"]) < 0.5 * mae(cpi_only["abs_error"])


def test_not_enough_rows_raises():
    data = make_data([np.nan, 1.0, 2.0, 3.0, 4.0, 5.0], np.zeros(6))

    with pytest.raises(ValueError):
        forecast_at_origin(data, data["month"].max(), 1, ridge_cpi_model)


@pytest.mark.parametrize("model", [ridge_cpi_model, ridge_market_model])
@pytest.mark.parametrize("horizon", [1, 3])
def test_ridge_does_not_change_when_future_changes(linked_data, model, horizon):
    origin = pd.Period("2023-10", freq="M")

    before = forecast_at_origin(linked_data, origin, horizon, model)

    # Change everything the model must not see.
    changed = linked_data.copy()
    changed.loc[changed["month"] >= origin, "cpi_mom_pct"] = 999
    for column in MARKET_COLUMNS:
        changed.loc[changed["month"] > origin, column] = 999

    after = forecast_at_origin(changed, origin, horizon, model)

    assert before == pytest.approx(after)
