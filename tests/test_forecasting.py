
import numpy as np
import pandas as pd
import pytest

from purchasing_power.forecasting.features import (
    MARKET_COLUMNS,
    add_market_changes,
    build_forecasting_frame,
    calculate_cpi_mom,
    get_information_set,
)


@pytest.fixture
def sample_data():
    return pd.DataFrame({
        "month": [
            "2025-01",
            "2025-02",
            "2025-03",
            "2025-04",
            "2025-05",
            "2025-06",
        ],
        "cpi_index": [
            100,
            102,
            105,
            108,
            110,
            115,
        ],
    })


def test_calculate_cpi_mom(sample_data):
    result = calculate_cpi_mom(sample_data)

    expected = (102 / 100 - 1) * 100

    assert result.loc[1, "cpi_mom_pct"] == pytest.approx(
        expected
    )

    assert pd.isna(result.loc[0, "cpi_mom_pct"])


def test_build_forecasting_frame_horizon_1(sample_data):
    data = calculate_cpi_mom(sample_data)

    result = build_forecasting_frame(
        data,
        horizon=1,
        lags=(0, 1),
    )

    first_row = result.iloc[0]

    # 2025-02 is dropped: its lag_1 is the CPI change of 2025-01, which is
    # empty (no month before it). So the first complete row is 2025-03.
    assert str(first_row["month"]) == "2025-03"

    assert str(first_row["target_month"]) == "2025-04"

    # Hand calculation: CPI went from 105 to 108 in April.
    assert first_row["target"] == pytest.approx(
        (108 / 105 - 1) * 100
    )


def test_features_do_not_use_future_values(sample_data):
    data = calculate_cpi_mom(sample_data)

    result = build_forecasting_frame(
        data,
        horizon=1,
        lags=(0, 1, 2),
    )

    first_row = result.iloc[0]

    # With lags (0, 1, 2) the first complete row is 2025-04.
    assert str(first_row["month"]) == "2025-04"

    # lag_0 = the row's own month (April: 105 -> 108)
    assert first_row["cpi_mom_lag_0"] == pytest.approx(
        (108 / 105 - 1) * 100
    )

    # lag_1 = one month before (March: 102 -> 105)
    assert first_row["cpi_mom_lag_1"] == pytest.approx(
        (105 / 102 - 1) * 100
    )

    # lag_2 = two months before (February: 100 -> 102)
    assert first_row["cpi_mom_lag_2"] == pytest.approx(
        (102 / 100 - 1) * 100
    )

    # The target is the NEXT month (May), never the same month.
    assert str(first_row["target_month"]) == "2025-05"


def test_horizon_3(sample_data):
    data = calculate_cpi_mom(sample_data)

    result = build_forecasting_frame(
        data,
        horizon=3,
        lags=(0, 1),
    )

    first_row = result.iloc[0]

    # First complete row is 2025-03, so the target is 3 months later.
    assert str(first_row["month"]) == "2025-03"

    assert str(first_row["target_month"]) == "2025-06"

    # Hand calculation: CPI went from 110 to 115 in June.
    assert first_row["target"] == pytest.approx(
        (115 / 110 - 1) * 100
    )


def test_invalid_horizon(sample_data):
    data = calculate_cpi_mom(sample_data)

    with pytest.raises(ValueError):
        build_forecasting_frame(
            data,
            horizon=0,
        )


# ---------------------------------------------------------------------------
# Information set and market features (ADR 0006)
# ---------------------------------------------------------------------------


@pytest.fixture
def market_data(sample_data):
    data = sample_data.copy()
    data["egp_per_usd"] = [10, 10, 20, 20, 25, 25]
    data["gold24_egp_per_gram"] = [100, 110, 110, 121, 121, 121]
    data["gold_usd_per_oz"] = [1000, 1000, 1000, 1000, 1100, 1100]
    return data


def build_pipeline(data, origin, horizon, market_cols=MARKET_COLUMNS):
    """Same steps the evaluation will use: full data -> known data -> frame."""
    data = calculate_cpi_mom(data)
    data = add_market_changes(data)
    known = get_information_set(data, origin)
    return build_forecasting_frame(
        known,
        horizon=horizon,
        lags=(0, 1),
        market_cols=market_cols,
    )


def test_add_market_changes(market_data):
    result = add_market_changes(market_data)

    # Dollar doubled from 10 to 20 in March -> log(2)
    assert result.loc[2, "fx_log_change"] == pytest.approx(np.log(2))

    # Local gold went from 100 to 110 in February -> 10%
    assert result.loc[1, "gold_local_pct"] == pytest.approx(10)

    # First month has no month before it
    assert pd.isna(result.loc[0, "fx_log_change"])


def test_information_set_removes_future_months(market_data):
    result = get_information_set(market_data, "2025-04")

    assert str(result["month"].max()) == "2025-04"
    assert len(result) == 4


def test_information_set_hides_cpi_of_origin_month(market_data):
    result = get_information_set(market_data, "2025-04")

    last_row = result.iloc[-1]

    # CPI of April is not published at the end of April...
    assert pd.isna(last_row["cpi_index"])

    # ...but the dollar of April is already known.
    assert last_row["egp_per_usd"] == 20

    # March CPI is known.
    assert result.iloc[-2]["cpi_index"] == 105


def test_information_set_does_not_change_input(market_data):
    before = market_data.copy()

    get_information_set(market_data, "2025-03")

    pd.testing.assert_frame_equal(market_data, before)


def test_frame_origin_and_market_features(market_data):
    data = add_market_changes(calculate_cpi_mom(market_data))

    result = build_forecasting_frame(
        data,
        horizon=1,
        lags=(0, 1),
        market_cols=("fx_log_change",),
    )

    first_row = result.iloc[0]

    # Latest CPI is March, so we stand at the end of April.
    assert str(first_row["month"]) == "2025-03"
    assert str(first_row["origin_month"]) == "2025-04"

    # Dollar change of the ORIGIN month (April: 20 -> 20) = 0
    assert first_row["fx_log_change_origin"] == pytest.approx(0)


def test_last_row_keeps_unknown_target(market_data):
    frame = build_pipeline(market_data, origin="2025-05", horizon=1)

    last_row = frame.iloc[-1]

    # At the end of May the latest CPI is April, and May CPI is unknown.
    assert str(last_row["month"]) == "2025-04"
    assert str(last_row["target_month"]) == "2025-05"
    assert pd.isna(last_row["target"])


# Run the check for both horizons AND both pipelines (CPI only, CPI + market).
@pytest.mark.parametrize("horizon", [1, 3])
@pytest.mark.parametrize("market_cols", [(), MARKET_COLUMNS])
def test_no_leakage_when_future_changes(market_data, horizon, market_cols):
    origin = "2025-05"

    frame_before = build_pipeline(market_data, origin, horizon, market_cols)

    # Change everything the model must NOT see:
    # CPI from the origin month onward, dollar and gold after the origin.
    changed = market_data.copy()
    months = pd.PeriodIndex(changed["month"], freq="M")
    origin_period = pd.Period(origin, freq="M")

    changed.loc[months >= origin_period, "cpi_index"] = 999
    changed.loc[months > origin_period, "egp_per_usd"] = 999
    changed.loc[months > origin_period, "gold24_egp_per_gram"] = 999
    changed.loc[months > origin_period, "gold_usd_per_oz"] = 999

    frame_after = build_pipeline(changed, origin, horizon, market_cols)

    pd.testing.assert_frame_equal(frame_before, frame_after)
