"""Download the public Lending Club file and write the slim file BigQuery loads.

Keeps the columns the project uses, as text, so the cleaning happens in SQL. Free-text and
near-identifying fields (job title, description, listing URL, zip code) are dropped here.
"""
import hashlib
import pathlib
import subprocess

import duckdb

URL = ("https://s3.amazonaws.com/h2o-public-test-data/bigdata/laptop/lending-club/"
       "accepted_2007_to_2018Q4.csv.gz")
SHA256 = "55c16f75120f897683f02e7aabcf080d0e4a20c4832feb1d592cfa941bd62a2d"
DATA = pathlib.Path(__file__).resolve().parents[1] / "data"
COLUMNS = """id issue_d term funded_amnt int_rate grade sub_grade loan_status purpose
application_type emp_length home_ownership annual_inc verification_status dti delinq_2yrs earliest_cr_line
fico_range_low inq_last_6mths open_acc pub_rec revol_bal revol_util total_acc mort_acc bc_util
acc_open_past_24mths avg_cur_bal total_bc_limit percent_bc_gt_75 tot_hi_cred_lim mo_sin_rcnt_tl
num_tl_op_past_12m total_rec_prncp total_rec_int total_rec_late_fee recoveries
collection_recovery_fee last_pymnt_d""".split()


def main():
    DATA.mkdir(exist_ok=True)
    src = DATA / "accepted_2007_to_2018Q4.csv.gz"
    if not src.exists():
        subprocess.run(["curl", "-fsS", "--retry", "3", "-o", str(src), URL], check=True)
    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    if digest != SHA256:
        raise SystemExit(f"Unexpected file contents: {digest}")
    out = DATA / "raw_loans.parquet"
    con = duckdb.connect()
    con.execute(f"""
        copy (select {', '.join(COLUMNS)}
              from read_csv('{src}', all_varchar=true, header=true, quote='"', escape='"',
                            null_padding=true, strict_mode=false, parallel=false))
        to '{out}' (format parquet, compression zstd, compression_level 15)""")
    n = con.execute(f"select count(*) from '{out}'").fetchone()[0]
    print(f"{n:,} rows, {out.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
