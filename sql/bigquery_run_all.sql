-- One clean, typed row per loan. Clustered, not partitioned by date: the BigQuery sandbox expires
-- partitions after 60 days, so date partitions for 2007 to 2018 could be dropped.
CREATE OR REPLACE TABLE loans.loans
CLUSTER BY issue_month, term_months, grade AS
WITH typed AS (
  SELECT
    SAFE_CAST(id AS INT64) AS loan_id,
    PARSE_DATE('%d-%b-%Y', CONCAT('01-', issue_d)) AS issue_month,
    PARSE_DATE('%d-%b-%Y', CONCAT('01-', last_pymnt_d)) AS last_payment_month,
    CAST(SUBSTR(TRIM(term), 1, 2) AS INT64) AS term_months,
    CAST(funded_amnt AS FLOAT64) AS funded_amount,
    CAST(int_rate AS FLOAT64) / 100 AS interest_rate,
    grade,
    sub_grade,
    REPLACE(loan_status, 'Does not meet the credit policy. Status:', '') AS loan_status,
    purpose,
    application_type,
    NULLIF(emp_length, '') AS emp_length,
    CASE WHEN home_ownership IN ('MORTGAGE', 'OWN', 'RENT') THEN home_ownership ELSE 'OTHER' END AS home_ownership,
    NULLIF(CAST(annual_inc AS FLOAT64), 0) AS annual_income,
    verification_status,
    CASE WHEN CAST(dti AS FLOAT64) BETWEEN 0 AND 100 THEN CAST(dti AS FLOAT64) END AS dti,
    CAST(delinq_2yrs AS FLOAT64) AS delinq_2yrs,
    PARSE_DATE('%d-%b-%Y', CONCAT('01-', earliest_cr_line)) AS first_credit_month,
    CAST(fico_range_low AS FLOAT64) AS fico,
    CAST(inq_last_6mths AS FLOAT64) AS inquiries_6m,
    CAST(open_acc AS FLOAT64) AS open_accounts,
    CAST(pub_rec AS FLOAT64) AS public_records,
    CAST(revol_bal AS FLOAT64) AS revolving_balance,
    CAST(revol_util AS FLOAT64) AS revolving_utilization,
    CAST(total_acc AS FLOAT64) AS total_accounts,
    CAST(mort_acc AS FLOAT64) AS mortgage_accounts,
    CAST(bc_util AS FLOAT64) AS card_utilization,
    CAST(acc_open_past_24mths AS FLOAT64) AS accounts_opened_24m,
    CAST(avg_cur_bal AS FLOAT64) AS avg_account_balance,
    CAST(total_bc_limit AS FLOAT64) AS total_card_limit,
    CAST(percent_bc_gt_75 AS FLOAT64) AS pct_cards_over_75,
    CAST(tot_hi_cred_lim AS FLOAT64) AS total_credit_limit,
    CAST(mo_sin_rcnt_tl AS FLOAT64) AS months_since_new_account,
    CAST(num_tl_op_past_12m AS FLOAT64) AS accounts_opened_12m,
    CAST(total_rec_prncp AS FLOAT64) AS principal_received,
    CAST(total_rec_int AS FLOAT64) AS interest_received,
    CAST(total_rec_late_fee AS FLOAT64) AS late_fees_received,
    CAST(recoveries AS FLOAT64) AS recoveries,
    CAST(collection_recovery_fee AS FLOAT64) AS collection_fee
  FROM loans.raw_loans
  WHERE funded_amnt IS NOT NULL  -- drops the 33 footer lines in the source file
)
SELECT
  *,
  DATE_ADD(issue_month, INTERVAL term_months MONTH) <= DATE '2019-03-01' AS is_matured,
  CASE loan_status WHEN 'Charged Off' THEN 1 WHEN 'Default' THEN 1 WHEN 'Fully Paid' THEN 0 END AS defaulted,
  principal_received + interest_received + late_fees_received + recoveries
    - collection_fee - funded_amount AS net_profit
FROM typed;

CREATE OR REPLACE TABLE loans.monthly_originations AS
SELECT
  issue_month AS month,
  COUNT(*) AS loans,
  SUM(funded_amount) AS funded_amount,
  SUM(funded_amount * interest_rate) / SUM(funded_amount) AS avg_rate
FROM loans.loans
GROUP BY month;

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

-- Annual interest contracted on new loans, by grade and term, 2017 and 2018.
CREATE OR REPLACE TABLE loans.contracted_interest AS
SELECT
  EXTRACT(YEAR FROM issue_month) AS issue_year,
  grade,
  term_months,
  SUM(funded_amount) AS funded_amount,
  SUM(funded_amount * interest_rate) AS annual_interest
FROM loans.loans
WHERE EXTRACT(YEAR FROM issue_month) IN (2017, 2018)
GROUP BY issue_year, grade, term_months;

FOR attempt IN (SELECT n FROM UNNEST([1, 2, 3]) AS n) DO

-- BEFORE: interest income by month, first draft. Reparses text and joins every loan to every
-- month of its life before it aggregates anything.
CREATE OR REPLACE TABLE loans.bench_before AS
WITH typed AS (
  SELECT
    *,
    PARSE_DATE('%d-%b-%Y', CONCAT('01-', issue_d)) AS issued,
    PARSE_DATE('%d-%b-%Y', CONCAT('01-', last_pymnt_d)) AS last_paid,
    CAST(SUBSTR(TRIM(term), 1, 2) AS INT64) AS n,
    CAST(int_rate AS FLOAT64) / 1200 AS r,
    CAST(total_rec_int AS FLOAT64) + CAST(total_rec_late_fee AS FLOAT64) AS interest
  FROM loans.raw_loans
  WHERE funded_amnt IS NOT NULL
),
schedule AS (
  SELECT
    t.id,
    DATE_ADD(t.issued, INTERVAL k MONTH) AS month,
    t.interest,
    POW(1 + t.r, t.n) - POW(1 + t.r, k - 1) AS weight
  FROM typed AS t
  JOIN UNNEST(GENERATE_ARRAY(1, 60)) AS k
    ON k <= LEAST(GREATEST(DATE_DIFF(t.last_paid, t.issued, MONTH), 1), t.n)
  WHERE t.interest > 0
),
shares AS (
  SELECT month, interest * weight / SUM(weight) OVER (PARTITION BY id) AS interest_income
  FROM schedule
)
SELECT month, SUM(interest_income) AS interest_income
FROM shares
GROUP BY month;

-- Interest income by month. The source has each loan's total interest but not its payment history,
-- so the total is spread over the months the loan was paying, in proportion to a standard
-- amortization schedule. Totals per loan are unchanged; the timing within a loan is an estimate.
--
-- Weight for payment k = (1+r)^n - (1+r)^(k-1), the balance before that payment. The share is
-- linear in interest received, so loans with the same dates, term and rate are summed first and
-- far fewer rows are expanded.
CREATE OR REPLACE TABLE loans.bench_after AS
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

END FOR;
