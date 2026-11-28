import pandas as pd
import pytest

from purchasing_power.time_machine import salary_time_machine, savings_comparison


@pytest.fixture
def data():
    return pd.DataFrame({
        "month": ["2020-01", "2021-01"],
        "cpi_index": [100.0, 200.0],  # prices doubled
        "egp_per_usd": [10.0, 40.0],  # dollar went x4
        "gold24_egp_per_gram": [500.0, 3000.0],  # gold went x6
    })


def test_time_machine_by_hand(data):
    result = salary_time_machine(data, 1000, "2020-01", "2021-01")

    # Prices doubled -> you need 2,000 to buy what 1,000 bought.
    assert result["same_value_egp"] == pytest.approx(2000)

    # A salary that stayed at 1,000 now buys half -> lost 50%.
    assert result["buying_power_lost_pct"] == pytest.approx(50)

    # 1,000 / 10 = $100 then, 1,000 / 40 = $25 now.
    assert result["usd_then"] == pytest.approx(100)
    assert result["usd_now"] == pytest.approx(25)


def test_same_month_changes_nothing(data):
    result = salary_time_machine(data, 1000, "2020-01", "2020-01")

    assert result["same_value_egp"] == pytest.approx(1000)
    assert result["buying_power_lost_pct"] == pytest.approx(0)


def test_invalid_inputs(data):
    with pytest.raises(ValueError):
        salary_time_machine(data, 0, "2020-01", "2021-01")

    with pytest.raises(ValueError):
        salary_time_machine(data, 1000, "2015-01", "2021-01")


def test_savings_by_hand(data):
    result = savings_comparison(data, 1000, "2020-01", "2021-01")

    # 1,000 / 10 = $100, and $100 x 40 = 4,000
    assert result["dollars"] == pytest.approx(100)
    assert result["usd_egp"] == pytest.approx(4000)

    # 1,000 / 500 = 2 grams, and 2 x 3,000 = 6,000
    assert result["gold_grams"] == pytest.approx(2)
    assert result["gold_egp"] == pytest.approx(6000)

    # Cash stays 1,000, but prices doubled, so 2,000 is needed
    assert result["cash_egp"] == pytest.approx(1000)
    assert result["needed_egp"] == pytest.approx(2000)


def test_savings_same_month_changes_nothing(data):
    result = savings_comparison(data, 1000, "2020-01", "2020-01")

    for key in ["cash_egp", "usd_egp", "gold_egp", "needed_egp"]:
        assert result[key] == pytest.approx(1000)


def test_savings_invalid_inputs(data):
    with pytest.raises(ValueError):
        savings_comparison(data, -5, "2020-01", "2021-01")

    with pytest.raises(ValueError):
        savings_comparison(data, 1000, "2020-01", "2030-01")
