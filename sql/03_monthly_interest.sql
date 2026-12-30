-- Interest income by month. The source has each loan's total interest but not its payment history,
-- so the total is spread over the months the loan was paying, in proportion to a standard
-- amortization schedule. Totals per loan are unchanged; the timing within a loan is an estimate.
--
-- Weight for payment k = (1+r)^n - (1+r)^(k-1), the balance before that payment. The share is
-- linear in interest received, so loans with the same dates, term and rate are summed first and
-- far fewer rows are expanded.
CREATE OR REPLACE TABLE loans.monthly_interest AS
WITH paying AS (
  SELECT
    issue_month,
    term_months AS n,
    interest_rate / 12 AS r,
    LEAST(GREATEST(DATE_DIFF(last_payment_month, issue_month, MONTH), 1), term_months) AS m,
    SUM(interest_received + late_fees_received) AS interest
  FROM loans.loans
  WHERE interest_received + late_fees_received > 0 AND last_payment_month IS NOT NULL
  GROUP BY issue_month, n, r, m
)
SELECT
  DATE_ADD(issue_month, INTERVAL k MONTH) AS month,
  SUM(interest * (POW(1 + r, n) - POW(1 + r, k - 1))
      / (m * POW(1 + r, n) - (POW(1 + r, m) - 1) / r)) AS interest_income
FROM paying, UNNEST(GENERATE_ARRAY(1, m)) AS k
GROUP BY month;
