"""Run the BigQuery SQL files locally on DuckDB, so there is one copy of the SQL."""
import pathlib
import time

import duckdb
import sqlglot

ROOT = pathlib.Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "warehouse.duckdb"
MODELS = ["01_loans", "02_monthly_originations", "03_monthly_interest", "04_vintages", "05_rate_volume_mix"]


def translate(name):
    text = (ROOT / "sql" / f"{name}.sql").read_text()
    tree = sqlglot.parse_one(text, read="bigquery")
    for cluster in list(tree.find_all(sqlglot.exp.Cluster)):
        cluster.pop()
    return tree.sql(dialect="duckdb")


def connect(read_only=True):
    return duckdb.connect(str(DB), read_only=read_only)


def main():
    con = connect(read_only=False)
    con.execute("create schema if not exists loans")
    con.execute(f"create or replace view loans.raw_loans as select * from '{ROOT}/data/raw_loans.parquet'")
    for name in MODELS:
        start = time.time()
        con.execute(translate(name))
        print(f"{name}: {time.time() - start:.1f}s")


if __name__ == "__main__":
    main()
