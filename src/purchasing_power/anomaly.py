"""
Anomaly detection: robust z-score and Isolation Forest (ADR 0007).

Each method returns month, scored (enough history) and flagged (unusual).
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


def build_anomaly_features(df: pd.DataFrame) -> pd.DataFrame:
    """Build the four monthly change features (month t vs t-1)."""

    result = calculate_cpi_mom(df)
    result = calculate_implied_fx(result)

    result["fx_log_change"] = np.log(result["egp_per_usd"]).diff()

    # Gap change in percentage points
    result["gap_change"] = result["implied_fx_gap_pct"].diff()

    result["gold_local_pct"] = (
        result["gold24_egp_per_gram"].pct_change(fill_method=None) * 100
    )

    result = result[["month", *FEATURE_COLUMNS]].dropna()

    return result.reset_index(drop=True)


def robust_zscore(values: pd.Series, window: int = WINDOW) -> pd.Series:
    """
    z = (x - median) / (1.4826 * MAD), using only the `window` values before x.
    The first `window` values get NaN.
    """

    values = values.reset_index(drop=True)
    scores = []

    for i in range(len(values)):

        if i < window:
            scores.append(np.nan)
            continue

        past = values.iloc[i - window:i]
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

    result["scored"] = result.index >= window

    return result


def _new_forest() -> IsolationForest:
    return IsolationForest(
        n_estimators=N_ESTIMATORS,
        contamination=CONTAMINATION,
        random_state=RANDOM_STATE,
    )


def isolation_forest_retrospective(features: pd.DataFrame) -> pd.DataFrame:
    """Fit one forest on all months. Sees the future, so it only describes the past."""

    forest = _new_forest()
    forest.fit(features[FEATURE_COLUMNS])

    # -1 = outlier, 1 = normal
    predictions = forest.predict(features[FEATURE_COLUMNS])

    result = features[["month"]].copy().reset_index(drop=True)
    result["scored"] = True
    result["flagged"] = predictions == -1

    return result


def isolation_forest_expanding(
    features: pd.DataFrame,
    min_train_months: int = MIN_TRAIN_MONTHS,
) -> pd.DataFrame:
    """For every month t, fit a new forest on the months before t only."""

    features = features.reset_index(drop=True)

    result = features[["month"]].copy()
    result["scored"] = False
    result["flagged"] = False

    for i in range(min_train_months, len(features)):

        past = features.iloc[:i]
        current = features.iloc[[i]]

        forest = _new_forest()
        forest.fit(past[FEATURE_COLUMNS])

        prediction = forest.predict(current[FEATURE_COLUMNS])[0]

        result.loc[i, "scored"] = True
        result.loc[i, "flagged"] = prediction == -1

    return result


def score_against_events(
    flags: pd.DataFrame,
    event_months,
    tolerance: int = 1,
) -> dict:
    """
    Compare flags with the events. An event is detected if there is a flag
    within `tolerance` months of it; any other flag is a false alarm.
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
        elif window & flagged_months:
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
