"""
Run anomaly detection (ADR 0007) and score it against the events (ADR 0005).

Saves:
- reports/results/anomaly_flags.csv   one row per month, flags of every method
- reports/results/anomaly_scores.csv  detected / missed / false alarms

Run from the project root:
    python notebooks/run_anomaly.py
"""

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

    # 1. Features
    df = pd.read_csv(DATA_PATH)
    features = build_anomaly_features(df)
    print(f"Feature months: {features['month'].min()} to {features['month'].max()}")

    # 2. Run the three methods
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

    # 3. Event lists: all six, and without E6 (the market move)
    events = pd.read_csv(EVENTS_PATH)
    event_sets = {
        "all_events": events["month"],
        "without_E6": events.loc[events["event_id"] != "E6", "month"],
    }

    # 4. Score every method against every event list
    scores = []

    for method_name, flags in methods.items():
        for set_name, event_months in event_sets.items():
            result = score_against_events(flags, event_months)
            scores.append({"method": method_name, "events": set_name, **result})

    scores = pd.DataFrame(scores)

    # 5. One table with all flags side by side
    all_flags = features.copy()
    for method_name, flags in methods.items():
        all_flags[f"{method_name}_scored"] = flags["scored"].to_numpy()
        all_flags[f"{method_name}_flagged"] = flags["flagged"].to_numpy()

    # 6. Save
    FLAGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    all_flags.to_csv(FLAGS_PATH, index=False)
    scores.to_csv(SCORES_PATH, index=False)

    # 7. Print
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
