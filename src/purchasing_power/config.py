START = "2016-10"
END = "2026-09"

# Forecasting protocol (ADR 0006)
INITIAL_TRAIN_SIZE = 48  # months of CPI change needed before the first forecast
HOLDOUT_START = "2026-03"  # final holdout targets: HOLDOUT_START .. END
