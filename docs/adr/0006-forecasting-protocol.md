# ADR 0006: Forecasting Protocol

- **Status:** Accepted
- **Date:** 2026-11-19

## 1. Objective

Evaluate whether forecasting models can predict Egyptian monthly inflation more accurately than simple baseline models.

The goal is economic intelligence, not merely model accuracy.

## 2. Target Variable

Target: `cpi_mom_pct`

Formula:

\[
CPI_{MoM} = \left(\frac{CPI_t}{CPI_{t-1}}-1\right)\times 100
\]

The target represents the monthly percentage change in Egypt's CPI.

## 3. Forecast Horizons

- 1 month ahead.
- 3 months ahead.

Each horizon will be evaluated separately.

## 4. Models

### Baseline models
1. Naive: predicts the latest observed CPI monthly change.
2. Drift: extrapolates the average historical trend.

### Statistical model
3. ETS: Exponential Smoothing model.

### Machine Learning model
4. Ridge Regression using lagged economic indicators.

All models must use past information only.

## 5. Evaluation Strategy

Use expanding-window rolling-origin evaluation.

- Initial training window: 48 monthly observations.
- Evaluation target months: March 2026 through September 2026.
- Forecast horizons: 1 and 3 months.
- Training data at each origin must not include observations after that origin.
- Model specifications and hyperparameters must be fixed before evaluating the holdout period.
- Actual observations may enter subsequent training windows as they become available.

For a 3-month horizon, the forecast origin must be three months before the target month.

## 6. Evaluation Metrics

### MAE

Mean Absolute Error:

\[
MAE = \frac{1}{n}\sum_{i=1}^{n}|y_i-\hat{y}_i|
\]

### MASE

Mean Absolute Scaled Error.

MASE will compare forecasting errors against the in-sample one-step naive benchmark.

Interpretation:
- MASE below 1: better than the naive benchmark.
- MASE equal to 1: equivalent to the benchmark.
- MASE above 1: worse than the benchmark.

## 7. Data Leakage Prevention

- No future observations in training features.
- All lagged features must be constructed using past observations only.
- Preprocessing and scaling must be fitted on training data only.
- Hyperparameters must not be tuned using the evaluation period.
- Each forecast must be reproducible from its forecast origin.

## 8. Limitations

- The available dataset contains approximately 120 monthly observations.
- The evaluation period is short.
- Results are descriptive and do not establish economic causality.
- Model performance may change during structural economic breaks.
- Forecasts should not be interpreted as guaranteed future outcomes.

## 9. Decision Rule

A complex model will only be considered useful if it demonstrates better out-of-sample performance than the naive baseline.

If the naive model performs best, that result will be reported honestly.

## 10. Strict Data Leakage Controls

1. Every forecast must have an explicit forecast origin.
2. Features must contain only information available at that origin.
3. Observation dates and publication dates must be distinguished whenever publication dates are available.
4. All preprocessing transformations must be fitted exclusively on the training window.
5. Lagged features must be constructed without backward-looking access to future observations.
6. Random train-test splitting is prohibited.
7. Model selection and hyperparameter tuning must not use the final evaluation period.
8. Forecast outputs must record the origin date, target date, horizon, and model version.
9. Any feature without a defensible availability date must be excluded from real-time forecasting or explicitly treated as a retrospective experiment.


## Forecast Origin, Information Set, and Horizon

### Forecast Origin

The forecast origin is the end of calendar month `t`.

At this point, the latest published CPI observation is assumed to
belong to month `t-1`, while monthly FX and gold observations through
month `t` are available.

### Information Set

At the end of month `t`, the information available to a forecasting
model is:

| Variable | Latest Available Month |
|---|---|
| CPI | t-1 |
| USD/EGP | t |
| Egypt 24k Gold | t |
| World Gold USD | t |

No CPI observation from month `t` or later may be used as an input
at this forecast origin.

### Forecast Horizon Definition

The forecast horizon `h` is defined as the number of months after
the latest published CPI observation.

The target month is:

`target_month = t + h - 1`

The forecasting target is:

`CPI_MoM(target_month)`

Therefore:

| Horizon | Forecast Origin | Target Month | Forecast Type |
|---|---|---|---|
| h=1 | End of t | t | Nowcast |
| h=3 | End of t | t+2 | Forecast |

For `h=1`, the model estimates current-month inflation before the
current month's CPI has been published.

For `h=3`, the model estimates inflation two calendar months beyond
the current forecast-origin month.

This convention is consistent with `forecast(steps=h)`:
the first forecast step is the month immediately after the latest
observed CPI month.

### Model-Specific Information Sets

- Naive and Drift use CPI observations through `t-1`.
- ETS and ARIMA use CPI observations through `t-1`.
- Ridge uses CPI history through `t-1`.
- Ridge may additionally use FX and gold observations through `t`.

Two Ridge specifications must be evaluated:

1. CPI-history-only Ridge.
2. Ridge with CPI history plus contemporaneously available FX
   and gold features.

This comparison measures the incremental predictive value of
the external economic indicators.

### Forecast Evaluation Alignment

For a target month `m`:

- The `h=1` forecast origin is the end of month `m`.
- The `h=3` forecast origin is the end of month `m-2`.

Development evaluation targets must end in February 2026.

Final holdout targets are March through September 2026.

For each target and horizon, all input data must respect the
information set available at its corresponding forecast origin.

### Data Leakage Invariance Test

For a forecast origin at the end of month `t`:

1. Generate and store the forecast using the permitted information set.
2. Modify all CPI values from month `t` onward.
3. Modify FX and gold values after month `t`.
4. Re-run the forecast using the same origin.
5. Assert that the forecast remains unchanged.

The test must be applied independently to both horizons and
all relevant model pipelines.

For Ridge, the test must also verify that feature generation
and preprocessing do not access observations outside the
permitted information set.

A changed forecast indicates potential future-data leakage.



### Forecast Evaluation Metrics

The following metrics will be reported separately for each
forecast horizon:

- MAE: Mean Absolute Error.
- MASE: Mean Absolute Scaled Error, scaled using the
  one-step naive forecast error calculated on training data.
- Relative MAE: Model MAE divided by the Naive MAE on the
  same evaluation targets and the same forecast horizon.

Relative MAE is the primary metric for determining whether
a model outperforms the Naive baseline at a specific horizon.

Interpretation:

- Relative MAE < 1: Better than Naive.
- Relative MAE = 1: Equal to Naive.
- Relative MAE > 1: Worse than Naive.

MASE < 1 does not necessarily mean that a model outperforms
the Naive model at the same multi-step forecast horizon.



### Model Selection and Hyperparameter Tuning

Model configurations must be defined before final holdout evaluation.

Two approaches are permitted:

1. Predefined fixed configurations.
2. A small predefined parameter grid evaluated using training
   data only.

For ARIMA, candidate orders may be compared using AIC within
the available training window.

For Ridge, alpha selection must use training-only validation.

All Ridge preprocessing, including StandardScaler, must be
fitted inside the training pipeline and never on evaluation
or holdout data.

ETS will initially use a non-seasonal specification.

No model configuration may be selected or modified using
final holdout results.




### Development and Final Holdout Protocol

Initial training window: 48 months.

Development evaluation:
- Forecast origins begin after the initial 48-month training window.
- Development targets end in February 2026.
- Expanding-window evaluation is used.
- Model configurations may be selected using development
  data under the predefined selection protocol.

Final holdout:
- Target months: March 2026 through September 2026.
- Seven monthly target observations.
- Model specifications and configurations must be frozen
  before evaluation.
- Final holdout evaluation is performed once.
- Holdout results are descriptive and must not be interpreted
  as statistically strong evidence of model superiority.

For h=3, forecast origins are two months before their
corresponding target months. These origins are valid provided
that each forecast uses only information available at that origin.
