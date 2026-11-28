"""Run anomaly detection (ADR 0007) and save flags and scores to reports/results/."""

from pathlib import Path

import pandas as pd

from purchasing_power.anomaly import (
    build_anomaly_features,
    isolation_forest_expanding,
    isolation_forest_retrospective,
    score_against_events,
    zscore_flags,
)

DATA_PATH = Path("data/processed/economic_indicators_monthly.csv")
EVENTS_PATH = Path("data/reference/events.csv")
FLAGS_PATH = Path("reports/results/anomaly_flags.csv")
SCORES_PATH = Path("reports/results/anomaly_scores.csv")


if __name__ == "__main__":

    print("Starting anomaly detection (ADR 0007)...")

    df = pd.read_csv(DATA_PATH)
    features = build_anomaly_features(df)
    print(f"Feature months: {features['month'].min()} to {features['month'].max()}")

    # Run the three methods
    print("Running robust z-score ...")
    zscore = zscore_flags(features)

    print("Running Isolation Forest (retrospective) ...")
    forest_retro = isolation_forest_retrospective(features)

    print("Running Isolation Forest (expanding, slow) ...")
    forest_expanding = isolation_forest_expanding(features)

    methods = {
        "robust_zscore": zscore,
        "forest_retrospective": forest_retro,
        "forest_expanding": forest_expanding,
    }

    # Events: all six, and without E6
    events = pd.read_csv(EVENTS_PATH)
    event_sets = {
        "all_events": events["month"],
        "without_E6": events.loc[events["event_id"] != "E6", "month"],
    }

    # Score every method against every event list
    scores = []

    for method_name, flags in methods.items():
        for set_name, event_months in event_sets.items():
            result = score_against_events(flags, event_months)
            scores.append({"method": method_name, "events": set_name, **result})

    scores = pd.DataFrame(scores)

    # All flags side by side
    all_flags = features.copy()
    for method_name, flags in methods.items():
        all_flags[f"{method_name}_scored"] = flags["scored"].to_numpy()
        all_flags[f"{method_name}_flagged"] = flags["flagged"].to_numpy()

    FLAGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    all_flags.to_csv(FLAGS_PATH, index=False)
    scores.to_csv(SCORES_PATH, index=False)

    print("\nEvents:")
    print(events[["event_id", "month", "type"]].to_string(index=False))

    print("\nFlagged months:")
    for method_name, flags in methods.items():
        flagged = flags.loc[flags["flagged"], "month"].astype(str).tolist()
        print(f"  {method_name:<21} {', '.join(flagged)}")

    print("\nScores:")
    print(scores.to_string(index=False))

    print(f"\nSaved flags to: {FLAGS_PATH}")
    print(f"Saved scores to: {SCORES_PATH}")
    print("\nAnomaly detection completed!")
