# Are eggs the best grocery inflation indicator?

Initial research plan · December 4, 2026

## 1. Question and scope

**Which individual grocery item's price changes most reliably track changes in grocery prices overall, and how do eggs compare?**

Start with monthly, national U.S. data. This is a working geographic assumption, and the results will describe the national urban-consumer average rather than any particular household or store.

Use **CPI-U food at home** as the main benchmark. Interpret “average price of groceries” as the price level of a representative, expenditure-weighted grocery basket, rather than an arithmetic average of prices for products sold in incompatible units. BLS documents how component indexes and weights form the aggregate in its [CPI calculation methodology](https://www.bls.gov/opub/hom/cpi/calculation.htm).

Keep three questions distinct:

- **Primary: tracking.** Does an item's inflation rate closely match grocery inflation in the same month?
- **Secondary: forecasting.** Can an item's past price changes improve predictions of future grocery inflation?
- **Optional extension: economy-wide inflation.** Repeat the comparison against all-items CPI-U. A good grocery indicator need not track housing, services, or inflation overall.

Do not assume eggs are the best indicator or that a single-item substitute will be useful.

## 2. Data and candidate items

Use official BLS data as the source of record. Retrieve data through the [BLS public data tools/API](https://www.bls.gov/developers/), with documented downloads as a fallback. Record source URLs, series definitions, retrieval dates, units, seasonal-adjustment status, and publication notes.

| Role | Proposed data | Purpose |
| --- | --- | --- |
| Main benchmark | Monthly CPI-U food at home, U.S. city average, not seasonally adjusted; `CUUR0000SAF11` | Measure grocery inflation. [BLS series reference](https://www.bls.gov/cpi/tables/relative-importance/weight-update-comparison-2026.htm) |
| Egg baseline | Average retail price of Grade A large eggs per dozen; `APU0000708111` | Represent the visible shelf-price signal. [BLS series](https://data.bls.gov/timeseries/APU0000708111) |
| Other individual groceries | BLS average retail price series for milk, white bread, rice, flour, chicken, ground beef, bananas, apples, potatoes, and coffee, subject to coverage | Compare familiar products across grocery groups |
| Measurement sensitivity | Corresponding detailed CPI item indexes where available | Check whether conclusions depend on using dollar-price averages versus price indexes |
| Optional broad benchmark | Monthly all-items CPI-U, U.S. city average | Test the separate claim about overall inflation |

Confirm exact product definitions and series IDs before downloading. Use the [BLS average-price publication list](https://www.bls.gov/cpi/additional-resources/average-price-publication-list.htm) to establish the candidate inventory. Include all eligible individual food series in an expanded comparison if practical; freeze eligibility rules before calculating rankings. Keep broad categories separate from individual-item results.

Target January 2000 through the latest common published month, retrieving at least 12 earlier months to calculate initial annual changes. Determine the actual endpoint from downloaded data, rather than assuming the current month is available.

For the main comparison, require at least 95% usable annual-change observations over the chosen window. Audit availability first; if that leaves too few items, document a shorter common window before inspecting performance. Report excluded items and reasons. Longer or shorter histories can support separate sensitivity analyses.

## 3. Build a comparable analysis dataset

1. Preserve raw responses and create a series metadata table.
2. Build a complete monthly calendar; validate unique dates, numeric values, units, coverage, and definition changes. Exclude annual-average records from monthly data.
3. Preserve publication gaps as missing. Do not automatically interpolate or carry forward prices. Calculate changes only when the required calendar-month endpoints exist; do not let software silently fill gaps.
4. Use the same evaluation months for all main-ranking candidates. Report the sample size and coverage lost through this restriction; show pairwise results separately if useful.
5. Calculate annual inflation as `100 × (value[t] / value[t−12] − 1)` for both each item and the benchmark. All tracking errors will therefore be in percentage points.
6. Rebase series to 100 in a shared month for illustrative price-level charts only. Do not rank correlations between trending price levels.

BLS explains that average retail prices and CPI indexes serve different purposes, and that sample composition and publication gaps require care. Treat corresponding item CPI indexes as a separate robustness exercise, rather than splicing them into average-price histories. See [BLS average-price methodology](https://www.bls.gov/cpi/factsheets/average-prices.htm).

## 4. Define “best” before looking at results

The primary measure is **mean absolute error (MAE)** between an item's annual inflation rate and annual food-at-home inflation. This directly tests whether watching the item's percentage change gives a reasonable estimate of grocery inflation without calibration.

Also report:

- **RMSE:** sensitivity to occasional large misses.
- **Mean signed error:** systematic overstatement or understatement.
- **Pearson and Spearman correlations:** co-movement, alongside accuracy rather than in its place.
- **Relative volatility and rolling 60-month MAE/correlation:** whether the item is noisy or only works during one period.

A highly correlated item can still exaggerate inflation substantially. Keep direct tracking results separate from any fitted regression that rescales an item's signal.

Precommit to choosing the lowest development-period MAE, then test whether its advantage over eggs persists in unseen data and across periods. If differences are small, uncertain, or unstable, report a shortlist or conclude that there is no reliable single-item winner.

## 5. Analysis and validation

### Descriptive comparison

Plot eggs, candidate items, and the benchmark as annual inflation rates. Produce a ranked development-period scorecard and inspect periods where eggs diverge most. Compare pre-2020 and 2020-onward results, plus rolling windows, without selecting dates to favor a candidate.

### Held-out evaluation

Reserve the latest 36 months as a final evaluation period before ranking candidates. Use earlier data to choose the candidate and lock analysis choices; assess the selected candidate and eggs on identical held-out months. Do not select a new winner from the final-period scores.

For uncertainty, use paired moving-block bootstrap intervals for the difference in absolute error between each development finalist and eggs. Start with 12-month blocks and check longer blocks because annual inflation observations overlap and are serially dependent. Treat a short held-out sample as limited evidence, even if the point estimate favors one item.

### Robustness checks

- Repeat with corresponding item CPI indexes and with alternative start dates.
- Check monthly changes using consistently seasonally adjusted CPI series where available. Label unadjusted monthly changes separately; annual changes reduce, but do not eliminate, seasonal concerns.
- Examine extreme-movement months without deleting them from the primary result. Investigate potential item-specific supply shocks using dated primary sources if the observed divergences warrant it.
- Recognize that each item contributes to the benchmark it tracks. If feasible, approximate a benchmark excluding the item's matching CPI component using historical [BLS relative-importance weights](https://www.bls.gov/cpi/tables/relative-importance/). Label the reconstruction approximate and document the aggregation method; do not subtract dollar prices from an index or use today's weights throughout history.

### Optional forecasting and small-basket extensions

Only after completing the tracking analysis, test whether lagged item inflation improves 1-, 3-, or 6-month-ahead predictions over a benchmark-only persistence or autoregressive model. Use rolling-origin evaluation, training-only preprocessing, and appropriate gaps for overlapping annual-change targets. Respect actual release timing; retrospective analysis of revised data is not a real-time forecasting claim.

Separately test a simple basket of three to five groceries, combining item percentage changes with explicitly defined weights. Select items and fit any weights using development data only. Compare its held-out accuracy with eggs and the selected single item.

## 6. Deliverables and execution order

1. **Data audit:** verified series inventory, coverage table, fixed sample window, candidate eligibility, and held-out dates.
2. **Reproducible dataset:** raw snapshots, cleaned monthly table, metadata, and documented transformations.
3. **Analysis:** a notebook or script producing the scorecard, price-level and inflation charts, rolling comparisons, and uncertainty estimates.
4. **Findings:** a short report stating how eggs rank, whether an alternative is meaningfully more accurate, when it fails, and whether a small basket helps if tested.

Suggested future structure:

```text
data/raw/
data/processed/
notebooks/
src/
reports/figures/
```

Start with Python, pandas, NumPy, matplotlib/seaborn, and statsmodels; record dependency versions and random seeds when implementation begins. The immediate next step is the data audit, not modeling.

## 7. Interpretation limits

This study measures association and tracking accuracy, not whether egg prices cause inflation. National averages cannot establish which item best represents every household, region, retailer, or dietary pattern. Changes in product mix, package sizes, and quality can affect comparisons. The best observed item may also change over time.

The final answer should distinguish **“best among the items tested”** from **“a dependable proxy for grocery inflation.”** If every individual item tracks poorly, the appropriate answer is to follow the grocery index itself.
