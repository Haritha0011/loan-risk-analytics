-- BEFORE: interest income by month, first draft. Reparses text and joins every loan to every
-- month of its life before it aggregates anything.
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
GROUP BY month
ORDER BY month;
