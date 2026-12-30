"""Join the SQL files into one script to paste into the BigQuery editor.

It builds every table, then runs the slow and the tuned interest query three times each. Each run
writes a table, so BigQuery cannot answer it from its results cache.
"""
import re

import warehouse

SQL = warehouse.ROOT / "sql"


def build():
    parts = [(SQL / f"{name}.sql").read_text().strip() for name in warehouse.MODELS]
    slow = (SQL / "tuning_before.sql").read_text().strip()
    fast = (SQL / "03_monthly_interest.sql").read_text().strip()
    slow = slow.replace("WITH typed AS (", "CREATE OR REPLACE TABLE loans.bench_before AS\nWITH typed AS (", 1)
    slow = re.sub(r"\nORDER BY month;$", ";", slow)
    fast = fast.replace("loans.monthly_interest", "loans.bench_after", 1)
    assert "bench_before" in slow and "bench_after" in fast and "ORDER BY" not in slow
    loop = f"FOR attempt IN (SELECT n FROM UNNEST([1, 2, 3]) AS n) DO\n\n{slow}\n\n{fast}\n\nEND FOR;"
    return "\n\n".join([*parts, loop]) + "\n"


if __name__ == "__main__":
    (SQL / "bigquery_run_all.sql").write_text(build())
