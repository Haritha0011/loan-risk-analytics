-- Run after bigquery_run_all.sql. Median of the runs, plus checks that the tables are right.
WITH jobs AS (
  SELECT
    destination_table.table_id AS item,
    TIMESTAMP_DIFF(end_time, start_time, MILLISECOND) / 1000 AS seconds,
    total_slot_ms / 1000 AS compute_seconds,
    total_bytes_processed / 1e6 AS mb_read
  FROM `region-us`.INFORMATION_SCHEMA.JOBS_BY_USER
  WHERE creation_time > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 1 DAY)
    AND destination_table.dataset_id = 'loans'
    AND destination_table.table_id IN ('loans', 'bench_before', 'bench_after')
    AND job_type = 'QUERY' AND state = 'DONE' AND error_result IS NULL
)
SELECT
  item,
  COUNT(*) AS runs,
  ROUND(APPROX_QUANTILES(seconds, 2)[OFFSET(1)], 2) AS seconds,
  ROUND(APPROX_QUANTILES(compute_seconds, 2)[OFFSET(1)], 1) AS compute_seconds,
  ROUND(AVG(mb_read), 1) AS mb_read,
  NULL AS value
FROM jobs
GROUP BY item
UNION ALL
SELECT 'check: loans', NULL, NULL, NULL, NULL, COUNT(*) FROM loans.loans
UNION ALL
SELECT 'check: finished loans', NULL, NULL, NULL, NULL, COUNTIF(is_matured) FROM loans.loans
UNION ALL
SELECT 'check: total interest', NULL, NULL, NULL, NULL, ROUND(SUM(interest_income)) FROM loans.monthly_interest
UNION ALL
SELECT 'check: biggest slow-fast gap', NULL, NULL, NULL, NULL, ROUND(MAX(ABS(b.interest_income - a.interest_income)), 2)
FROM loans.bench_before AS b FULL JOIN loans.bench_after AS a USING (month)
ORDER BY item;
