# Loan Revenue Forecasting & Default Risk Analytics

Forecasts, a default model and profit analysis on **2,260,668 real loans** issued through LendingClub
from June 2007 to December 2018 ($34 billion), built with BigQuery SQL, Python and Data Studio.

**[Open the live dashboard](https://datastudio.google.com/reporting/8b7ab115-b566-492d-9eff-ad00bdf54d91)**

## Memo: how should the 2019 loan book be run?

**Tighten approvals on the riskiest tenth of 36-month loans, and plan 2019 on about $1.48 billion of
interest income.**

- **Returns on 36-month loans have halved.** Finished loans issued in 2013 earned 8.3% a year after
  defaults. Loans issued in early 2016 earned 4.2%.
- **The riskiest tenth lost money.** The default model's top risk group defaulted 33% of the time and
  lost $3.5 million on $462 million lent. Without it, the yearly return on 2015 and early 2016 loans
  would have been 5.2% instead of 4.7%.
- **Interest income should keep growing.** The 2019 forecast is $1.48 billion (monthly 80% ranges add
  up to $1.33 to $1.67 billion), against $1.33 billion in 2018.
- **New lending is the uncertain part.** No model beat simply repeating the last month, so the volume
  plan of $7.7 billion needs a monthly check.

![Default rate and return by risk group](docs/figures/risk_groups.png)

| 2019 loans, lifetime result | New lending | Credit losses | Net profit | Return per year |
|---|---|---|---|---|
| Best: 30% more lending, losses 25% lower | $10.0B | $0.66B | $1.38B | 8.8% |
| **Base** | **$7.7B** | **$0.68B** | **$0.89B** | **7.4%** |
| Worst: 20% less lending, losses 50% higher | $6.1B | $0.81B | $0.44B | 4.6% |

Losses would have to reach 2.3 times the base level before the 2019 loans lost money. "Net profit" is
before funding, servicing, marketing and tax costs, which are not in the data. A lender paying 5% for
its money would lose on the worst case.

The best-case loss level matches loans issued in 2013 and the worst case is a stress assumption, harsher
than any year in the data. Volume swings of this size happened in 12-month windows starting in 2015 and
2016.

## Dashboard

[Loan Risk Dashboard](https://datastudio.google.com/reporting/8b7ab115-b566-492d-9eff-ad00bdf54d91) in Data
Studio (called Looker Studio until April 2026).

![Dashboard with interest forecast, 2019 profit scenarios, default rate and return by risk group](docs/figures/data_studio_dashboard.png)

The BigQuery sandbox deletes tables after 60 days, so the dashboard is set up on
[queries that carry their own values](sql/dashboard_queries) instead of reading the project's tables. It is a
snapshot of the results, not a live feed.

## Forecasts: Prophet against ARIMA

Each model made 12-month forecasts from 11 start dates between June 2015 and December 2017, seeing only
earlier data. The table shows the average monthly error (MAPE); lower is better.

| | Interest income: 2015-16 starts | 2017 starts | Calendar 2018 | New lending: 2015-16 starts | 2017 starts | Calendar 2018 |
|---|---|---|---|---|---|---|
| Prophet | 14.5% | 3.3% | **2.3%** | 53.7% | 21.0% | **7.7%** |
| ARIMA | **10.6%** | **2.7%** | 2.4% | 67.9% | 22.5% | 25.1% |
| Repeat last month | **10.6%** | 4.3% | 4.0% | 32.3% | **9.9%** | 11.6% |
| Same month last year | 24.4% | 7.1% | 8.1% | **28.5%** | 19.1% | 16.9% |

- Both models carried the fast growth of 2012 to 2015 forward and missed the 2016 slowdown badly.
- For 2019, interest uses ARIMA and lending uses "repeat last month", the lowest errors over the 2017
  starts. That choice was made after seeing the scores, and the file has no 2019 loans to test it on.
- The models' 80% ranges are too narrow: they held 65% to 75% of actual months for interest and 38% to 67%
  for lending.

![Interest income forecast](docs/figures/interest_forecast.png)

## Default model

Trained on 287,714 36-month loans issued August 2012 to December 2014, tested on 372,811 issued January
2015 to March 2016. It sees only what was known at application.

| Model | AUC on later loans (95% CI) |
|---|---|
| Lender's own sub-grade | 0.682 (0.680 to 0.685) |
| Logistic regression | 0.683 (0.681 to 0.685) |
| **Gradient boosting** | **0.692 (0.690 to 0.694)** |
| Gradient boosting + the lender's interest rate | 0.705 (0.703 to 0.707) |

- **Top drivers:** credit score, accounts opened in the last 24 months, loan size against income, and debt
  against income. Small-business loans had 1.8 times the default odds of the reference group (car loans),
  other things equal.
- **It improves the lender's grade only a little,** by 0.008 to 0.013 AUC. The gain is in ranking the
  riskiest loans, not in replacing the grade.
- **It runs slightly low:** 13.7% predicted against 15.2% actual, because losses rose after the training
  period.
- Many outcomes for loans issued in 2013 and 2014 were not known in January 2015. A logistic model limited
  to loans finished by December 2015 still scores 0.685 on loans from early 2016, against 0.692.

## Finance

**Why contracted interest rose in 2018.** New loans carried $1,011 million of yearly interest, up $114
million. More lending added $184 million, a shift to safer grades took away $97 million, and higher rates
within each grade added $26 million.

![Rate, volume and mix](docs/figures/rate_volume_mix.png)

**Against budget.** LendingClub's real budget is not public, so the ARIMA forecast made with data to
December 2017 stands in for it. 2018 interest came in at $1,326 million, 2.3% below that $1,358 million.
The gap opened in the spring and then held at 2% to 3%. Against the Prophet forecast ($1,296 million) the
year was 2.4% *above*, so treat a gap of this size as forecast error rather than a business problem.

**Profit per loan.** Grade C 36-month loans earned $956 each after $1,156 of losses. Grade G lost $5. The
same grades over 60 months earned more per loan and per year, but fewer of those loans have finished.

![Return by year issued](docs/figures/returns_by_year.png)

## Query tuning on BigQuery

The monthly interest query was run three times each way in the BigQuery sandbox (medians, no cached
results). Both versions give the same answer for every month.

| | First draft | Tuned | Change |
|---|---|---|---|
| Elapsed time | 13.6 s | 2.6 s | 5 times faster |
| Compute (slot time) | 104.1 s | 10.9 s | 90% less |
| Data read | 161 MB | 109 MB | 33% less |

- **What changed:** the first draft reparsed text and expanded every loan into a row per month before adding
  up. The tuned query reads a typed table and sums loans with the same dates, term and rate first, so far
  fewer rows are expanded.
- **What it costs:** building the typed table takes 6.8 seconds and 78 seconds of compute, once. Every query
  after that reuses it.

## How it works

| Step | Where |
|---|---|
| Download, check the file and drop free-text and zip code fields | `src/prepare.py` |
| Clean, type and aggregate (BigQuery SQL) | `sql/01` to `sql/05` |
| Run the same SQL locally on DuckDB | `src/warehouse.py` |
| Forecasts, default model, finance | `src/forecast.py`, `src/default_model.py`, `src/finance.py` |
| Result tables | `outputs/` |
| Query tuning example | `sql/tuning_before.sql` and `sql/03_monthly_interest.sql` |

```bash
python -m venv .venv && source .venv/bin/activate   # Python 3.13
pip install -r requirements.txt
make all test                                       # about three minutes on four cores, plus a 390 MB download
```

## Limits

- **The SQL runs on BigQuery; the Python models run locally** on the same SQL through DuckDB. Row counts and
  total interest match between the two. Setup steps are in [docs/bigquery_setup.md](docs/bigquery_setup.md).
- **Monthly interest is partly estimated.** The file has each loan's total interest, not each payment. The
  total is spread over the loan's life on a standard repayment schedule, so totals are exact and the
  timing is approximate.
- **Loan profit covers finished loans only,** meaning the full term had passed by March 2019.
  Including young loans would understate defaults.
- **Approved loans only.** The model says nothing about applicants LendingClub declined.
- The data is LendingClub's public loan file, from
  [H2O's public copy](https://s3.amazonaws.com/h2o-public-test-data/bigdata/laptop/lending-club/accepted_2007_to_2018Q4.csv.gz).
