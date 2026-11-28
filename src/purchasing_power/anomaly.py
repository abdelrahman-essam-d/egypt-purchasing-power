"""
Anomaly detection (ADR 0005 and ADR 0007).

Goal: find months where the economy moved in an unusual way, then check
whether those months match the six events written down in advance.

Two methods:
1. Rolling robust z-score (the simple baseline).
2. Isolation Forest, in two versions (retrospective and expanding).

Every method returns the same table: month, scored, flagged.
- scored  = the method had enough history to judge this month.
- flagged = the method thinks this month is unusual.
"""

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from purchasing_power.analysis import calculate_implied_fx
from purchasing_power.forecasting.features import calculate_cpi_mom

# All settings are fixed in ADR 0007. Do not tune them after a run.
FEATURE_COLUMNS = ["fx_log_change", "gap_change", "cpi_mom_pct", "gold_local_pct"]
WINDOW = 12
Z_THRESHOLD = 3.5
MAD_SCALE = 1.4826
N_ESTIMATORS = 200
CONTAMINATION = 0.05
RANDOM_STATE = 42
MIN_TRAIN_MONTHS = 36


# ---------------------------------------------------------------------------
# Features
# ---------------------------------------------------------------------------


def build_anomaly_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Build the four monthly change features from the merged dataset.

    Each value uses month t and month t-1 only.
    """

    # CPI change (also checks months are complete and in order).
    result = calculate_cpi_mom(df)

    # Implied dollar and its gap with the official rate.
    result = calculate_implied_fx(result)

    result["fx_log_change"] = np.log(result["egp_per_usd"]).diff()

    # Change of the gap in percentage points (e.g. from 10% to 25% = +15).
    result["gap_change"] = result["implied_fx_gap_pct"].diff()

    result["gold_local_pct"] = (
        result["gold24_egp_per_gram"].pct_change(fill_method=None) * 100
    )

    # The first month has no month before it, so all its changes are empty.
    result = result[["month", *FEATURE_COLUMNS]].dropna()

    return result.reset_index(drop=True)


# ---------------------------------------------------------------------------
# Method 1: rolling robust z-score
# ---------------------------------------------------------------------------


def robust_zscore(values: pd.Series, window: int = WINDOW) -> pd.Series:
    """
    Robust z-score of every value against the `window` values BEFORE it.

    z = (x - median) / (1.4826 * MAD)
    MAD = median of |past value - median|

    The first `window` values have no full history and get NaN.
    """

    values = values.reset_index(drop=True)
    scores = []

    for i in range(len(values)):

        if i < window:
            scores.append(np.nan)
            continue

        past = values.iloc[i - window:i]  # month i itself is NOT included
        current = values.iloc[i]

        median = past.median()
        mad = (past - median).abs().median()

        if mad == 0:
            # Flat past: any move away from it is unusual.
            scores.append(0.0 if current == median else np.inf)
        else:
            scores.append((current - median) / (MAD_SCALE * mad))

    return pd.Series(scores)


def zscore_flags(
    features: pd.DataFrame,
    window: int = WINDOW,
    threshold: float = Z_THRESHOLD,
) -> pd.DataFrame:
    """Flag a month when ANY feature has |z| above the threshold."""

    result = features[["month"]].copy().reset_index(drop=True)
    result["flagged"] = False

    for column in FEATURE_COLUMNS:
        z = robust_zscore(features[column], window)
        result[f"z_{column}"] = z
        result["flagged"] = result["flagged"] | (z.abs() > threshold)

    # Months inside the warm-up window cannot be judged.
    result["scored"] = result.index >= window

    return result


# ---------------------------------------------------------------------------
# Method 2: Isolation Forest
# ---------------------------------------------------------------------------


def _new_forest() -> IsolationForest:
    return IsolationForest(
        n_estimators=N_ESTIMATORS,
        contamination=CONTAMINATION,
        random_state=RANDOM_STATE,
    )


def isolation_forest_retrospective(features: pd.DataFrame) -> pd.DataFrame:
    """
    Fit ONE forest on all months, then flag the outliers.

    This looks at the future, so it describes the past.
    It is not a warning system.
    """

    forest = _new_forest()
    forest.fit(features[FEATURE_COLUMNS])

    # predict() returns -1 for outliers and 1 for normal months.
    predictions = forest.predict(features[FEATURE_COLUMNS])

    result = features[["month"]].copy().reset_index(drop=True)
    result["scored"] = True
    result["flagged"] = predictions == -1

    return result


def isolation_forest_expanding(
    features: pd.DataFrame,
    min_train_months: int = MIN_TRAIN_MONTHS,
) -> pd.DataFrame:
    """
    For every month t: fit a new forest on the months BEFORE t only,
    then judge month t. No future month is ever used in a fit.
    """

    features = features.reset_index(drop=True)

    result = features[["month"]].copy()
    result["scored"] = False
    result["flagged"] = False

    for i in range(min_train_months, len(features)):

        past = features.iloc[:i]
        current = features.iloc[[i]]  # double brackets keep it a table

        forest = _new_forest()
        forest.fit(past[FEATURE_COLUMNS])

        prediction = forest.predict(current[FEATURE_COLUMNS])[0]

        result.loc[i, "scored"] = True
        result.loc[i, "flagged"] = prediction == -1

    return result


# ---------------------------------------------------------------------------
# Scoring against the pre-registered events
# ---------------------------------------------------------------------------


def score_against_events(
    flags: pd.DataFrame,
    event_months,
    tolerance: int = 1,
) -> dict:
    """
    Compare a method's flags with the event list (ADR 0005).

    - detected: a flag in the event month or `tolerance` months around it.
    - not scorable: the event month itself was not scored (warm-up).
    - false alarm: a flag that is not near any event.
    """

    months = pd.PeriodIndex(flags["month"], freq="M")
    scored_months = set(months[flags["scored"].to_numpy()])
    flagged_months = set(months[flags["flagged"].to_numpy()])

    events = [pd.Period(month, freq="M") for month in event_months]

    detected = 0
    missed = 0
    not_scorable = 0
    months_near_events = set()

    for event in events:

        window = {event + step for step in range(-tolerance, tolerance + 1)}
        months_near_events.update(window)

        if event not in scored_months:
            not_scorable += 1
        elif window & flagged_months:  # any flag inside the window
            detected += 1
        else:
            missed += 1

    false_alarms = len(flagged_months - months_near_events)

    return {
        "events_scorable": detected + missed,
        "detected": detected,
        "missed": missed,
        "not_scorable": not_scorable,
        "false_alarms": false_alarms,
        "total_flags": len(flagged_months),
    }
