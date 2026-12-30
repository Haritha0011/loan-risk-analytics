"""Write the BigQuery script that builds the dashboard tables.

Actuals and returns come from the BigQuery tables. Forecasts, risk groups and scenarios come from the
Python results in outputs/, written in as values so nothing else has to be uploaded.
"""
import pandas as pd

import warehouse

OUT = warehouse.ROOT / "outputs"


def rows(records):
    return ",\n".join("  (" + ", ".join(repr(v) if isinstance(v, str) else str(v) for v in r) + ")" for r in records)


def build():
    f = pd.read_csv(OUT / "forecast_2019.csv")
    f = f[f.series == "Interest income"]
    fc = ",\n".join(f"  STRUCT(DATE '{r.month}' AS month, {r.forecast / 1e6:.1f} AS forecast)"
                    if i == 0 else f"  (DATE '{r.month}', {r.forecast / 1e6:.1f})"
                    for i, r in enumerate(f.itertuples()))
    g = pd.read_csv(OUT / "risk_groups.csv")
    risk = rows([(r.risk_group, r.loans, round(r.actual_default * 100, 1), round(r.annual_return * 100, 1),
                  round(r.net_profit / 1e6, 1)) for r in g.itertuples()])
    s = pd.read_csv(OUT / "scenarios_2019.csv")
    scen = rows([(r.scenario, round(r.funded / 1e9, 2), round(r.credit_losses / 1e9, 2),
                  round(r.net_profit / 1e9, 2), round(r.annual_return * 100, 1)) for r in s.itertuples()])
    first = lambda text, names: "  STRUCT(" + ", ".join(  # noqa: E731
        f"{v} AS {n}" for v, n in zip(text.split("\n")[0].strip().rstrip(",").strip("()").split(", "), names)) + ")," \
        + "\n" + "\n".join(text.split("\n")[1:])
    risk = first(risk, ["risk_group", "loans", "default_pct", "return_pct", "profit_millions"])
    scen = first(scen, ["scenario", "lending_billions", "losses_billions", "profit_billions", "return_pct"])
    return f"""CREATE OR REPLACE TABLE loans.dash_interest AS
WITH next_year AS (
  SELECT * FROM UNNEST([
{fc}
  ])
)
SELECT month, ROUND(interest_income / 1e6, 1) AS actual_millions, NULL AS forecast_millions
FROM loans.monthly_interest
WHERE month BETWEEN DATE '2015-01-01' AND DATE '2018-12-01'
UNION ALL
SELECT month, NULL, forecast FROM next_year;

CREATE OR REPLACE TABLE loans.dash_risk AS
SELECT * FROM UNNEST([
{risk}
]);

CREATE OR REPLACE TABLE loans.dash_scenarios AS
SELECT * FROM UNNEST([
{scen}
]);

CREATE OR REPLACE TABLE loans.dash_returns AS
SELECT
  EXTRACT(YEAR FROM issue_quarter) AS issue_year,
  ROUND(100 * SUM(IF(term_months = 36, net_profit, 0)) / NULLIF(SUM(IF(term_months = 36, dollar_years, 0)), 0), 1) AS return_36_month_pct,
  ROUND(100 * SUM(IF(term_months = 60, net_profit, 0)) / NULLIF(SUM(IF(term_months = 60, dollar_years, 0)), 0), 1) AS return_60_month_pct
FROM loans.vintages
WHERE issue_quarter >= DATE '2010-01-01'
GROUP BY issue_year;
"""


if __name__ == "__main__":
    (warehouse.ROOT / "sql" / "dashboard_tables.sql").write_text(build())
