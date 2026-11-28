import numpy as np
import pandas as pd
import pytest

from purchasing_power.anomaly import (
    FEATURE_COLUMNS,
    _new_forest,
    build_anomaly_features,
    isolation_forest_expanding,
    isolation_forest_retrospective,
    robust_zscore,
    score_against_events,
    zscore_flags,
)


@pytest.fixture
def features_with_spike():
    """
    60 calm months with small noise, and one big jump in month 45.
    """

    rng = np.random.default_rng(seed=1)
    n = 60

    features = pd.DataFrame({
        "month": pd.period_range("2018-01", periods=n, freq="M"),
    })

    for column in FEATURE_COLUMNS:
        features[column] = rng.normal(0, 1, size=n)

    features.loc[45, "fx_log_change"] = 25.0  # the "float"

    return features


SPIKE_MONTH = pd.Period("2021-10", freq="M")  # row 45 of the fixture


# ---------------------------------------------------------------------------
# Features
# ---------------------------------------------------------------------------


def test_build_anomaly_features_by_hand():
    """
    World gold = 311.035 $/oz = 10 $/gram, so implied dollar = local gold / 10.

    month   cpi  fx  gold24  implied  gap
    Jan     100  10   100      10      0%
    Feb     110  20   100      10    -50%
    Mar     121  20   150      15    -25%
    """

    data = pd.DataFrame({
        "month": ["2020-01", "2020-02", "2020-03"],
        "cpi_index": [100, 110, 121],
        "egp_per_usd": [10, 20, 20],
        "gold24_egp_per_gram": [100, 100, 150],
        "gold_usd_per_oz": [311.035, 311.035, 311.035],
    })

    result = build_anomaly_features(data)

    # January is dropped: it has no month before it.
    assert len(result) == 2
    assert str(result.loc[0, "month"]) == "2020-02"

    feb = result.loc[0]
    assert feb["fx_log_change"] == pytest.approx(np.log(2))
    assert feb["gap_change"] == pytest.approx(-50)  # 0% -> -50%
    assert feb["cpi_mom_pct"] == pytest.approx(10)
    assert feb["gold_local_pct"] == pytest.approx(0)

    mar = result.loc[1]
    assert mar["fx_log_change"] == pytest.approx(0)
    assert mar["gap_change"] == pytest.approx(25)  # -50% -> -25%
    assert mar["gold_local_pct"] == pytest.approx(50)


# ---------------------------------------------------------------------------
# Robust z-score
# ---------------------------------------------------------------------------


def test_robust_zscore_by_hand():
    """
    Past 12 values: 1..12 -> median 6.5
    Distances from 6.5: 0.5, 0.5, 1.5, 1.5, ..., 5.5, 5.5 -> MAD = 3
    New value 20: z = (20 - 6.5) / (1.4826 * 3) = 3.035
    """

    values = pd.Series(list(range(1, 13)) + [20])

    z = robust_zscore(values, window=12)

    assert z.iloc[:12].isna().all()  # warm-up
    assert z.iloc[12] == pytest.approx(13.5 / (1.4826 * 3))


def test_robust_zscore_with_flat_past():
    values = pd.Series([5.0, 5.0, 5.0, 5.0, 6.0])

    z = robust_zscore(values, window=3)

    assert z.iloc[3] == 0  # same as the flat past
    assert np.isinf(z.iloc[4])  # any move away from a flat past


def test_robust_zscore_ignores_one_old_spike():
    # A single old spike does not move the median, so a normal value stays normal.
    values = pd.Series([1, 2, 1, 2, 1, 100, 1, 2, 1, 2, 1, 2, 1.5])

    z = robust_zscore(values, window=12)

    assert abs(z.iloc[12]) < 1


def test_zscore_flags_finds_the_spike(features_with_spike):
    result = zscore_flags(features_with_spike)

    flagged_row = result[result["month"] == SPIKE_MONTH].iloc[0]
    assert flagged_row["flagged"]

    # Warm-up months are not scored.
    assert not result.loc[:11, "scored"].any()
    assert result.loc[12:, "scored"].all()


# ---------------------------------------------------------------------------
# Isolation Forest
# ---------------------------------------------------------------------------


def test_retrospective_forest_finds_the_spike(features_with_spike):
    result = isolation_forest_retrospective(features_with_spike)

    assert result["scored"].all()
    assert result.loc[result["month"] == SPIKE_MONTH, "flagged"].iloc[0]


def test_expanding_forest_warm_up(features_with_spike):
    result = isolation_forest_expanding(features_with_spike, min_train_months=50)

    assert not result.loc[:49, "scored"].any()
    assert result.loc[50:, "scored"].all()


def test_forest_cannot_see_how_far_beyond_training_range(features_with_spike):
    """
    Known limit of Isolation Forest: trees only split inside the training
    range, so 5 and 1000 land in the same leaf and get the SAME score.
    The forest knows a value is "at the edge", not how far past the edge.
    (The z-score has no such limit.)
    """

    calm = features_with_spike.drop(index=45)

    forest = _new_forest().fit(calm[FEATURE_COLUMNS])

    def score(fx_value):
        row = pd.DataFrame([[fx_value, 0.0, 0.0, 0.0]], columns=FEATURE_COLUMNS)
        return forest.score_samples(row)[0]

    assert score(5) == pytest.approx(score(1000))


def test_expanding_forest_does_not_use_the_future(features_with_spike):
    """Changing months from row 52 on must not change the flags before it."""

    before = isolation_forest_expanding(features_with_spike, min_train_months=45)

    changed = features_with_spike.copy()
    changed.loc[52:, FEATURE_COLUMNS] = 999

    after = isolation_forest_expanding(changed, min_train_months=45)

    pd.testing.assert_frame_equal(before.loc[:51], after.loc[:51])


def test_zscore_does_not_use_the_future(features_with_spike):
    before = zscore_flags(features_with_spike)

    changed = features_with_spike.copy()
    changed.loc[50:, FEATURE_COLUMNS] = 999

    after = zscore_flags(changed)

    pd.testing.assert_frame_equal(before.loc[:49], after.loc[:49])


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------


def test_score_against_events_by_hand():
    """
    Months Jan..Dec 2020. Jan-Mar not scored (warm-up).
    Flags: May and Sep.

    Event Feb -> not scored             -> not scorable
    Event Apr -> May is within +-1      -> detected
    Event Jul -> no flag in Jun-Aug     -> missed
    Flag Sep  -> not near any event     -> false alarm
    """

    months = pd.period_range("2020-01", "2020-12", freq="M")

    flags = pd.DataFrame({
        "month": months,
        "scored": [False, False, False] + [True] * 9,
        "flagged": [m in ("2020-05", "2020-09") for m in months.astype(str)],
    })

    result = score_against_events(flags, ["2020-02", "2020-04", "2020-07"])

    assert result == {
        "events_scorable": 2,
        "detected": 1,
        "missed": 1,
        "not_scorable": 1,
        "false_alarms": 1,
        "total_flags": 2,
    }


def test_removing_an_event_turns_its_flag_into_false_alarm():
    months = pd.period_range("2020-01", "2020-06", freq="M")

    flags = pd.DataFrame({
        "month": months,
        "scored": [True] * 6,
        "flagged": [False, False, True, False, False, False],  # March
    })

    with_event = score_against_events(flags, ["2020-03"])
    without_event = score_against_events(flags, [])

    assert with_event["false_alarms"] == 0
    assert without_event["false_alarms"] == 1
