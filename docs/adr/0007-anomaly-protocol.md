# 0007 - Anomaly detection protocol

- **Status:** Accepted
- **Date:** 2026-11-28

## Context

ADR 0005 fixed the event list (E1-E6) and the scoring rule before any anomaly model is run. This ADR fixes everything else: the features, the two methods, their settings, and how results are counted. It is committed **before** the first run on real data, for the same reason as ADR 0005: settings chosen after seeing the output would be tuned to the six events.

## Decision

### Features (rates of change, not levels)

One row per month. All four are computed from month `t` and month `t-1` only.

| Feature | Formula | Why |
|---|---|---|
| `fx_log_change` | `log(USD/EGP_t / USD/EGP_t-1)` | A float is a jump in the official rate. |
| `gap_change` | `gap_t - gap_t-1` (percentage points), gap = `implied_fx_gap_pct` | Pressure before a devaluation shows up in the gap. |
| `cpi_mom_pct` | `(CPI_t / CPI_t-1 - 1) x 100` | Pass-through of a devaluation to prices. |
| `gold_local_pct` | `(gold24_t / gold24_t-1 - 1) x 100` | Local gold reacts to the expected rate. |

The first month of the window has no previous month and is dropped.

### Method 1 (baseline): rolling robust z-score

For each feature and month `t`:

- median and MAD of the **12 months before t** (month `t` itself is not included).
- `z = (x_t - median) / (1.4826 x MAD)`. The 1.4826 makes MAD comparable to a standard deviation.
- If MAD is 0 (a flat 12 months): `z = 0` when `x_t` equals the median, otherwise the month is flagged.
- A month is flagged when **any** feature has `|z| > 3.5` (the usual cut-off for a robust z-score).
- The first 12 months cannot be scored (not enough history).

### Method 2: Isolation Forest

Settings: `n_estimators=200`, `contamination=0.05`, `random_state=42`, no scaling (trees split one feature at a time). `0.05` of ~119 months is ~6 flags, the same order as the six events. It is not tuned.

Two versions:

1. **Retrospective:** fit once on all months, flag months predicted as outliers. This uses the future and is reported as a description of the past, not as a warning system.
2. **Expanding:** for every month `t`, fit only on the months before `t`, then score month `t`. The first fit needs **36 months**; earlier months are not scored.

"Expanding" means no future month enters the fit. It is not a real-time system: CPI for month `t` is published in month `t+1` (see ADR 0006), and this delay is ignored here.

### Scoring (from ADR 0005)

- An event is **detected** if a method flags the event month or one month either side (±1).
- A **false alarm** is a flagged month that is not within ±1 month of any event.
- An event that falls in a method's warm-up period (no score possible) is reported as **not scorable**, not as a miss. E1 (Nov 2016) is the second month of the data, so only the retrospective forest can score it.
- Every result table is reported twice: with all six events, and without E6 (the market move). Without E6, flags near March 2026 count as false alarms.
- Reported per method: events scorable, detected, missed, false alarms, total flags.

### What may not change after the first run

The features, the 12-month window, the 3.5 cut-off, the forest settings, the 36-month warm-up and the ±1 rule. A change needs a new ADR, and both results are reported.

## Consequences

- Six events is too few to rank the methods. The table is a description, not a test.
- `gap_change` includes the local gold premium (see `docs/gold_decision.md`): a gap move is a signal, not a parallel-market rate.
- Monthly data hides the exact day of the move. A float late in a month can show up in the next month, which is one reason for the ±1 rule.
- Flags that are not events are not automatically errors: they may be real stress months that are not in the list. They are counted as false alarms anyway, because the list was fixed in advance.
