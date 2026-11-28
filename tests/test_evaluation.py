import numpy as np
import pandas as pd
import pytest

from purchasing_power.forecasting.baselines import drift_model, naive_model
from purchasing_power.forecasting.evaluation import (
    forecast_at_origin,
    mae,
    mark_breaks,
    mase,
    naive_scale,
    rolling_origin_forecasts,
    summarize_forecasts,
)


@pytest.fixture
def data():
    """
    Small CPI-change series that is easy to follow by hand.

    Jan  Feb  Mar  Apr  May  Jun  Jul  Aug
    nan   1    2    4    3    5    6    2
    """
    return pd.DataFrame({
        "month": pd.period_range("2025-01", "2025-08", freq="M"),
        "cpi_mom_pct": [np.nan, 1, 2, 4, 3, 5, 6, 2],
    })


def run_naive(data, horizon, holdout_start="2030-01"):
    return rolling_origin_forecasts(
        data,
        model=naive_model,
        model_name="naive",
        horizon=horizon,
        initial_train_size=3,
        holdout_start=holdout_start,
    )


# ---------------------------------------------------------------------------
# Rolling-origin loop
# ---------------------------------------------------------------------------


def test_first_origin_waits_for_enough_history(data):
    result = run_naive(data, horizon=1)

    # At the end of May we know Feb, Mar, Apr = 3 values (May CPI not yet).
    assert str(result.iloc[0]["origin_month"]) == "2025-05"
    assert len(result) == 4  # origins May, Jun, Jul, Aug


def test_horizon_1_targets_the_origin_month(data):
    result = run_naive(data, horizon=1)

    assert (result["target_month"] == result["origin_month"]).all()


def test_naive_errors_by_hand(data):
    result = run_naive(data, horizon=1)

    # origin May: forecast Apr=4, actual May=3 -> |1|
    # origin Jun: forecast May=3, actual Jun=5 -> |2|
    # origin Jul: forecast Jun=5, actual Jul=6 -> |1|
    # origin Aug: forecast Jul=6, actual Aug=2 -> |4|
    assert list(result["forecast"]) == [4, 3, 5, 6]
    assert list(result["abs_error"]) == [1, 2, 1, 4]


def test_horizon_3_targets_two_months_after_origin(data):
    result = run_naive(data, horizon=3)

    # origin May -> target Jul, origin Jun -> target Aug, then no more data.
    assert [str(m) for m in result["target_month"]] == ["2025-07", "2025-08"]
    assert (result["target_month"] == result["origin_month"] + 2).all()

    # origin May: forecast Apr=4, actual Jul=6 -> |2|
    assert result.iloc[0]["abs_error"] == pytest.approx(2)


def test_period_split_uses_target_month(data):
    result = run_naive(data, horizon=1, holdout_start="2025-07")

    assert list(result["period"]) == ["dev", "dev", "holdout", "holdout"]


def test_model_only_receives_known_data(data):
    """A spy model that writes down what it was given."""

    seen = []

    def spy_model(known, horizon):
        seen.append(known.copy())
        return 0.0

    result = rolling_origin_forecasts(
        data, spy_model, "spy", horizon=1, initial_train_size=3
    )

    for known, origin in zip(seen, result["origin_month"]):
        # Nothing after the origin...
        assert known["month"].max() == origin
        # ...and the CPI of the origin month is hidden.
        assert pd.isna(known.iloc[-1]["cpi_mom_pct"])


# ---------------------------------------------------------------------------
# Leakage invariance test (ADR 0006)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("model", [naive_model, drift_model])
@pytest.mark.parametrize("horizon", [1, 3])
def test_forecast_does_not_change_when_future_changes(data, model, horizon):
    origin = pd.Period("2025-06", freq="M")

    before = forecast_at_origin(data, origin, horizon, model)

    changed = data.copy()
    changed.loc[changed["month"] >= origin, "cpi_mom_pct"] = 999

    after = forecast_at_origin(changed, origin, horizon, model)

    assert before == pytest.approx(after)


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


def test_naive_scale_by_hand():
    # steps: |2 - 1| = 1, |4 - 2| = 2 -> average 1.5
    assert naive_scale(pd.Series([1.0, 2.0, 4.0])) == pytest.approx(1.5)


def test_naive_scale_of_flat_history_is_empty():
    assert np.isnan(naive_scale(pd.Series([3.0, 3.0, 3.0])))


def test_naive_scale_needs_two_values():
    with pytest.raises(ValueError):
        naive_scale(pd.Series([1.0]))


def test_mae_by_hand():
    assert mae(pd.Series([1.0, 2.0, 1.0, 4.0])) == pytest.approx(2)


def test_mase_by_hand():
    # 1/2 = 0.5 and 2/4 = 0.5 -> average 0.5
    result = mase(pd.Series([1.0, 2.0]), pd.Series([2.0, 4.0]))

    assert result == pytest.approx(0.5)


def test_relative_mae_against_naive():
    months = pd.period_range("2025-01", "2025-02", freq="M")

    forecasts = pd.DataFrame({
        "model": ["naive", "naive", "better", "better"],
        "horizon": [1, 1, 1, 1],
        "period": ["dev"] * 4,
        "target_month": list(months) * 2,
        "abs_error": [2.0, 2.0, 1.0, 1.0],
        "scale": [1.0] * 4,
    })

    summary = summarize_forecasts(forecasts).set_index("model")

    assert summary.loc["naive", "relative_mae"] == pytest.approx(1)
    # MAE 1 vs naive MAE 2 -> 0.5 (twice as good)
    assert summary.loc["better", "relative_mae"] == pytest.approx(0.5)
    assert summary.loc["better", "mase"] == pytest.approx(1)


# ---------------------------------------------------------------------------
# Structural breaks
# ---------------------------------------------------------------------------


def test_mark_breaks_covers_event_and_two_months_after():
    forecasts = pd.DataFrame({
        "target_month": pd.period_range("2025-05", "2025-09", freq="M"),
    })

    result = mark_breaks(forecasts, event_months=["2025-06"], months_after=2)

    #                May    Jun   Jul   Aug   Sep
    assert list(result["is_break"]) == [False, True, True, True, False]
