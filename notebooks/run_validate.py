"""
Check the data before anything else runs.

Exits with code 1 if any check fails, so CI (GitHub Actions) stops
and shows a red X instead of silently passing.

Run from the project root:
    python notebooks/run_validate.py
"""

import sys
from pathlib import Path

import pandas as pd

from purchasing_power.config import END, START
from purchasing_power.validate import validate_dataset, validate_reference_tables

DATA_DIR = Path("data/processed")

# The merged file is in git, so it is always checked.
MERGED_FILE = {
    "economic_indicators_monthly.csv": [
        "cpi_index",
        "egp_per_usd",
        "gold24_egp_per_gram",
        "gold_usd_per_oz",
    ],
}

# The four source files are not in git (only on the machine that built them).
# They are checked when they exist and skipped otherwise.
SOURCE_FILES = {
    "cpi_egypt_monthly.csv": ["cpi_index"],
    "usd_egp_monthly.csv": ["rate"],
    "gold_egypt_egp_monthly.csv": ["gold24_egp_per_gram"],
    "gold_world_usd_monthly.csv": ["gold_usd_per_oz"],
}


def check_file(file_name: str, value_cols: list[str], required: bool) -> bool:
    """Validate one monthly file. Return True if it passed (or was skipped)."""

    path = DATA_DIR / file_name
    print(f"Checking {file_name} ... ", end="")

    if not path.exists():
        if required:
            print("FAILED: file not found")
            return False
        print("SKIPPED (not in git)")
        return True

    try:
        df = pd.read_csv(path)
        validate_dataset(df, month_col="month", value_cols=value_cols, start=START, end=END)
    except Exception as error:  # noqa: BLE001 - we want to report any problem
        print(f"FAILED\n  Reason: {error}")
        return False

    print("PASSED")
    return True


def check_reference_tables() -> bool:
    print("Checking min_wage.csv and events.csv ... ", end="")

    try:
        validate_reference_tables()
    except Exception as error:  # noqa: BLE001
        print(f"FAILED\n  Reason: {error}")
        return False

    print("PASSED")
    return True


if __name__ == "__main__":

    print("Starting data validation...\n")

    results = []

    for file_name, value_cols in MERGED_FILE.items():
        results.append(check_file(file_name, value_cols, required=True))

    for file_name, value_cols in SOURCE_FILES.items():
        results.append(check_file(file_name, value_cols, required=False))

    results.append(check_reference_tables())

    failed = results.count(False)

    if failed:
        print(f"\n{failed} check(s) FAILED.")
        sys.exit(1)

    print("\nAll checks passed.")
