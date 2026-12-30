# Running it on BigQuery (free sandbox)

The [sandbox](https://docs.cloud.google.com/bigquery/docs/sandbox) needs a Google account and no credit card.

1. Open https://console.cloud.google.com/bigquery and create a project.
2. Create a dataset named `loans`, location **US**.
3. In the dataset, choose **Create table**, source **Upload**, file `data/raw_loans.parquet` (88 MB), format
   **Parquet**, table name `raw_loans`.
4. Run `sql/01_loans.sql` to `sql/05_rate_volume_mix.sql` in order.
5. For the tuning example, turn off **Use cached results** in the query settings, then run
   `sql/tuning_before.sql` and `sql/03_monthly_interest.sql` three times each. Note bytes processed, slot
   time and elapsed time from **Job information**.
6. For the dashboard, upload the files in `outputs/` as tables and connect
   [Data Studio](https://cloud.google.com/looker-studio) (called Looker Studio until April 2026).

Sandbox limits that shaped the SQL:

- Tables and partitions expire after 60 days. `loans` is clustered rather than partitioned by month, because
  date partitions from 2007 to 2018 would already be past that age.
- A dashboard that reads sandbox tables stops working when they expire.
- `UPDATE`, `INSERT` and `DELETE` are not available, so every table is built with
  `CREATE OR REPLACE TABLE ... AS`.
