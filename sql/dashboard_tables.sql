CREATE OR REPLACE TABLE loans.dash_interest AS
WITH next_year AS (
  SELECT * FROM UNNEST([
  STRUCT(DATE '2019-01-01' AS month, 117.5 AS forecast),
  (DATE '2019-02-01', 118.6),
  (DATE '2019-03-01', 119.7),
  (DATE '2019-04-01', 120.9),
  (DATE '2019-05-01', 122.0),
  (DATE '2019-06-01', 123.1),
  (DATE '2019-07-01', 124.3),
  (DATE '2019-08-01', 125.4),
  (DATE '2019-09-01', 126.6),
  (DATE '2019-10-01', 127.7),
  (DATE '2019-11-01', 128.9),
  (DATE '2019-12-01', 130.1)
  ])
)
SELECT month, ROUND(interest_income / 1e6, 1) AS actual_millions, NULL AS forecast_millions
FROM loans.monthly_interest
WHERE month BETWEEN DATE '2015-01-01' AND DATE '2018-12-01'
UNION ALL
SELECT month, NULL, forecast FROM next_year;

CREATE OR REPLACE TABLE loans.dash_risk AS
SELECT * FROM UNNEST([
  STRUCT(1 AS risk_group, 37282 AS loans, 3.2 AS default_pct, 5.8 AS return_pct, 43.5 AS profit_millions),
  (2, 37281, 6.0, 6.0, 42.8),
  (3, 37281, 8.4, 6.0, 39.4),
  (4, 37281, 10.4, 5.9, 37.0),
  (5, 37281, 12.5, 5.6, 33.4),
  (6, 37281, 15.1, 5.3, 30.3),
  (7, 37281, 17.6, 4.7, 26.2),
  (8, 37281, 20.8, 3.9, 21.5),
  (9, 37281, 24.5, 2.7, 14.9),
  (10, 37281, 33.4, -0.6, -3.5)
]);

CREATE OR REPLACE TABLE loans.dash_scenarios AS
SELECT * FROM UNNEST([
  STRUCT('Best' AS scenario, 9.95 AS lending_billions, 0.66 AS losses_billions, 1.38 AS profit_billions, 8.8 AS return_pct),
  ('Base', 7.65, 0.68, 0.89, 7.4),
  ('Worst', 6.12, 0.81, 0.44, 4.6)
]);

CREATE OR REPLACE TABLE loans.dash_returns AS
SELECT
  EXTRACT(YEAR FROM issue_quarter) AS issue_year,
  ROUND(100 * SUM(IF(term_months = 36, net_profit, 0)) / NULLIF(SUM(IF(term_months = 36, dollar_years, 0)), 0), 1) AS return_36_month_pct,
  ROUND(100 * SUM(IF(term_months = 60, net_profit, 0)) / NULLIF(SUM(IF(term_months = 60, dollar_years, 0)), 0), 1) AS return_60_month_pct
FROM loans.vintages
WHERE issue_quarter >= DATE '2010-01-01'
GROUP BY issue_year;
