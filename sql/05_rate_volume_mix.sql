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
