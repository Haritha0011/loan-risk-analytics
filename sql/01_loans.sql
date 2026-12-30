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
