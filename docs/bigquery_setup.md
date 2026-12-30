# Running it on BigQuery (free sandbox)

The [sandbox](https://docs.cloud.google.com/bigquery/docs/sandbox) needs a Google account and no credit card.

1. Open https://console.cloud.google.com/bigquery and create a project.
2. Create a dataset named `loans`, location **US**.
3. In the dataset, choose **Create table**, source **Upload**, file `data/raw_loans.parquet` (88 MB), format
   **Parquet**, table name `raw_loans`.
4. Paste `sql/bigquery_run_all.sql` into the editor and run it. It builds the tables and runs the slow and the
   tuned query three times each.
5. Run `sql/bigquery_report.sql` for the timings and checks. Expect 2,260,668 loans, 785,915 finished loans
   and $5,499,992,680 of interest.
6. Run `sql/dashboard_tables.sql`, then connect the `dash_` tables in
   [Data Studio](https://datastudio.google.com) (called Looker Studio until April 2026).

Sandbox limits that shaped the SQL:

- Tables and partitions expire after 60 days. `loans` is clustered rather than partitioned by month, because
  date partitions from 2007 to 2018 would already be past that age.
- A dashboard that reads sandbox tables stops working when they expire.
- `UPDATE`, `INSERT` and `DELETE` are not available, so every table is built with
  `CREATE OR REPLACE TABLE ... AS`.
