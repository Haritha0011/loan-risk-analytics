"""Write one self-contained query per dashboard chart source.

The BigQuery sandbox deletes tables after 60 days. These queries carry their own values and need no
tables, so a Data Studio report that uses them as custom queries keeps working.
"""
import pandas as pd

import warehouse

OUT, SQL = warehouse.ROOT / "outputs", warehouse.ROOT / "sql"


def interest():
    a = pd.read_csv(OUT / "monthly_actuals.csv")
    a = a[(a.series == "Interest income") & (a.month >= "2015-01-01")].actual
    f = pd.read_csv(OUT / "forecast_2019.csv")
    f = f[f.series == "Interest income"].forecast
    assert (len(a), len(f)) == (48, 12)
    values = [f"{v / 1e6:.1f}" for v in [*a, *f]]
    lines = ",\n".join("  " + ", ".join(values[i:i + 12]) for i in range(0, 60, 12))
    return f"""SELECT
  DATE_ADD(DATE '2015-01-01', INTERVAL i MONTH) AS month,
  IF(i < 48, v, NULL) AS actual_millions,
  IF(i >= 48, v, NULL) AS forecast_millions
FROM UNNEST([
{lines}
]) AS v WITH OFFSET AS i
"""


def from_script(table):
    """The SELECT for a table that dashboard_tables.sql already builds from plain values."""
    text = (SQL / "dashboard_tables.sql").read_text()
    return text.split(f"loans.{table} AS\n")[1].split(";")[0] + "\n"


if __name__ == "__main__":
    folder = SQL / "dashboard_queries"
    folder.mkdir(exist_ok=True)
    (folder / "dash_interest.sql").write_text(interest())
    for table in ("dash_risk", "dash_scenarios"):
        (folder / f"{table}.sql").write_text(from_script(table))
