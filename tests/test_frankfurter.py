import pandas as pd
import pytest
import requests

from purchasing_power.ingest.frankfurter import fetch_data, save_data_csv, to_month_end


def test_fetch_data_success(mocker):

    mock_response = mocker.Mock()

    mock_response.json.return_value = [
        {"date": "2026-01-01", "base": "USD", "quote": "EGP", "rate": 47.5}
    ]

    mocker.patch(  # dont send real request, and send our mock req.
        "purchasing_power.ingest.frankfurter.requests.get", return_value=mock_response
    )

    result = fetch_data(start_date="2026-01-01", end_date="2026-01-31", quote="EGP", base="USD")

    assert len(result) == 1
    assert result[0]["rate"] == 47.5


def test_fetch_data_http_error(mocker):

    mock_response = mocker.Mock()

    mock_response.raise_for_status.side_effect = requests.exceptions.HTTPError(
        "404 Client Error: Not Found"
    )

    mocker.patch("purchasing_power.ingest.frankfurter.requests.get", return_value=mock_response)

    with pytest.raises(requests.exceptions.HTTPError):
        fetch_data(start_date="2026-01-01", end_date="2026-01-31", quote="EGP", base="USD")


def test_save_data_csv(mocker, tmp_path):

    data = [{"date": "2026-01-01", "rate": 47.5}, {"date": "2026-01-02", "rate": 47.6}]

    file_path = tmp_path / "raw" / "frankfurter.csv"

    result = save_data_csv(data, file_path)

    assert result.exists()

    df = pd.read_csv(result)

    assert len(df) == 2
    assert df.loc[0, "rate"] == 47.5


def daily_rates(rows):
    return pd.DataFrame([
        {"date": date, "base": "USD", "quote": "EGP", "rate": rate}
        for date, rate in rows
    ])


def test_to_month_end_keeps_last_day():
    daily = daily_rates([
        ("2024-01-02", 30.0),
        ("2024-01-31", 31.0),
        ("2024-02-01", 32.0),
        ("2024-02-28", 47.0),  # Feb 29 missing -> the 28th is the last day
        ("2024-03-01", 48.0),  # outside the window
    ])

    result = to_month_end(daily, "2024-01", "2024-02")

    assert result["month"].tolist() == ["2024-01", "2024-02"]
    assert result["date"].tolist() == ["2024-01-31", "2024-02-28"]
    assert result["rate"].tolist() == [31.0, 47.0]


def test_to_month_end_order_does_not_matter():
    daily = daily_rates([("2024-01-31", 31.0), ("2024-01-02", 30.0)])

    result = to_month_end(daily, "2024-01", "2024-01")

    assert result["rate"].tolist() == [31.0]


def test_to_month_end_missing_month():
    daily = daily_rates([("2024-01-31", 31.0), ("2024-03-29", 48.0)])

    with pytest.raises(ValueError, match="2024-02"):
        to_month_end(daily, "2024-01", "2024-03")
