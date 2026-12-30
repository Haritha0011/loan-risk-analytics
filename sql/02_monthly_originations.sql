CREATE OR REPLACE TABLE loans.monthly_originations AS
SELECT
  issue_month AS month,
  COUNT(*) AS loans,
  SUM(funded_amount) AS funded_amount,
  SUM(funded_amount * interest_rate) / SUM(funded_amount) AS avg_rate
FROM loans.loans
GROUP BY month;
