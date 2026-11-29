# Economic Definitions and Methodology

## 1. Real Minimum Wage

Real minimum wage measures the purchasing power of nominal wages after adjusting for inflation.

\[
RealWage_t = NominalWage_t \times \frac{CPI_{base}}{CPI_t}
\]

- Base month: October 2016.
- All real EGP wages are expressed in October 2016 purchasing power.
- CPI is the monthly consumer price index.

## 2. Wage in US Dollars

\[
WageUSD_t = \frac{NominalWageEGP_t}{OfficialFX_t}
\]

How many dollars the wage bought in that month, at that month's official rate. It is not adjusted for US inflation.

An earlier version divided the *real* EGP wage (Oct 2016 prices) by the *current* rate. That mixed prices from one year with a rate from another, so it was replaced.

## 3. Recovery Analysis

For each economic event:

- Baseline month: the month immediately preceding the event.
- Baseline wage: real wage in the baseline month.
- Recovery month: the first month from the event month onward in which real wage equals or exceeds the baseline.
- Months to recover: calendar-month difference between the recovery month and baseline month.
- Not recovered: baseline exists, but recovery was not observed by the end of the dataset.
- No baseline: insufficient wage data before the event.

Recovery is an observed threshold crossing, not proof that the event caused the wage movement.

## 4. Sensitivity Analysis

The disputed government minimum wage of EGP 1,400 in July 2017 is tested under two scenarios:

- With EGP 1,400.
- Without EGP 1,400, retaining EGP 1,200 until the next documented wage change.

Both scenarios produce the same E1 recovery month: July 2019 (33 months).

## 5. Implied Exchange Rate and Gap

The implied rate asks: "at what EGP/USD rate would Egyptian gold cost the same as world gold?"

\[
WorldGoldUSDperGram_t = \frac{WorldGoldUSDperOunce_t}{31.1035}
\]

\[
ImpliedFX_t = \frac{LocalGold24EGPperGram_t}{WorldGoldUSDperGram_t}
\]

\[
Gap_t = \frac{ImpliedFX_t - OfficialFX_t}{OfficialFX_t} \times 100
\]

- 31.1035 = grams in one troy ounce.
- Local gold: 24k, EGP per gram, last available day of the month (ayarak.com).
- World gold: USD per ounce, month close (TradingView `TVC:GOLD`).
- Official FX: month-end USD/EGP (Frankfurter API).

Example, October 2016: 709 / (1,276.75 / 31.1035) = 17.27 EGP per USD, while the official rate was 8.86, so the gap was +94.9%.

**The gap is an indicator, not the parallel-market rate.** It also contains the local gold premium (dealer margins, import costs, local demand for gold as a safe asset). A large positive gap means local gold is priced as if the pound were weaker than the official rate.

## 6. Data Limitations

- Monthly observations cannot identify within-month changes.
- The private-sector wage series starts in January 2022.
- Wage-source confidence varies across reference records.
- Only six selected economic events are analyzed.
- Recovery does not establish causation.
- The wage in USD uses the official exchange rate, not the parallel market.