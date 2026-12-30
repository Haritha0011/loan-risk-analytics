-- Lifetime results for loans whose full term has passed, by issue quarter, term and grade.
CREATE OR REPLACE TABLE loans.vintages AS
SELECT
  DATE_TRUNC(issue_month, QUARTER) AS issue_quarter,
  term_months,
  grade,
  COUNT(*) AS loans,
  SUM(funded_amount) AS funded_amount,
  SUM(defaulted) AS defaults,
  COUNT(defaulted) AS resolved_loans,
  SUM(interest_received + late_fees_received) AS interest_and_fees,
  SUM(funded_amount - principal_received) AS principal_lost,
  SUM(recoveries - collection_fee) AS net_recoveries,
  SUM(net_profit) AS net_profit,
  SUM(interest_received / interest_rate) AS dollar_years
FROM loans.loans
WHERE is_matured
GROUP BY issue_quarter, term_months, grade;
