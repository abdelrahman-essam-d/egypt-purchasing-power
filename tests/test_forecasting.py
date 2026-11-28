
import pandas as pd
import pytest

from purchasing_power.forecasting.features import (
    build_forecasting_frame,
    calculate_cpi_mom,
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
