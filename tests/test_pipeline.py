"""Checks on the built tables and results. Run after `make all`."""
import json
import pathlib
import sys

import pandas as pd
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import default_model  # noqa: E402
import warehouse  # noqa: E402

OUT = warehouse.ROOT / "outputs"


@pytest.fixture(scope="module")
def con():
    return warehouse.connect()


def one(con, sql):
    return con.execute(sql).fetchone()


def test_every_loan_kept_once(con):
    raw, clean, distinct = one(con, """select (select count(*) from loans.raw_loans where funded_amnt is not null),
        count(*), count(distinct loan_id) from loans.loans""")
    assert raw == clean == distinct == 2_260_668


def test_monthly_interest_adds_up_to_interest_received(con):
    monthly, received = one(con, """select (select sum(interest_income) from loans.monthly_interest),
        (select sum(interest_received + late_fees_received) from loans.loans where last_payment_month is not null)""")
    assert monthly == pytest.approx(received, rel=1e-9)


def test_tuned_query_matches_the_slow_one(con):
    slow = con.execute(warehouse.translate("tuning_before")).df().set_index("month").interest_income
    fast = con.execute("select * from loans.monthly_interest").df().set_index("month").interest_income
    pd.testing.assert_series_equal(slow.sort_index(), fast.sort_index(), rtol=1e-6)


def test_interest_schedule_for_one_loan():
    """The shares used in SQL match an ordinary amortization table."""
    rate, n, principal = 0.12 / 12, 36, 10_000
    payment = principal * rate / (1 - (1 + rate) ** -n)
    balance, interest = principal, []
    for _ in range(20):
        interest.append(balance * rate)
        balance += interest[-1] - payment
    total = 20 * (1 + rate) ** n - ((1 + rate) ** 20 - 1) / rate
    shares = [((1 + rate) ** n - (1 + rate) ** (k - 1)) / total for k in range(1, 21)]
    assert shares == pytest.approx([i / sum(interest) for i in interest])


def test_vintages_hold_only_finished_loans(con):
    assert one(con, """select max(issue_month + to_months(term_months::int)) from loans.loans
        where is_matured""")[0].isoformat()[:10] <= "2019-03-01"


def test_no_after_the_fact_columns_in_the_default_model():
    leaks = {"principal_received", "interest_received", "late_fees_received", "recoveries", "collection_fee",
             "net_profit", "loan_status", "last_payment_month", "interest_rate", "grade", "sub_grade"}
    assert not leaks & set(default_model.FEATURES)


def test_forecasts_only_look_forward():
    b = pd.read_csv(OUT / "forecast_backtest.csv", parse_dates=["origin", "month"])
    assert (b.month > b.origin).all() and b.actual.notna().all()


def test_rate_volume_mix_adds_up():
    s = pd.read_csv(OUT / "rate_volume_mix.csv").set_index("step").annual_interest
    assert s["2017"] + s["Volume"] + s["Mix"] + s["Rate"] == pytest.approx(s["2018"])


def test_risk_groups_are_ordered_and_match_the_population(con):
    g = pd.read_csv(OUT / "risk_groups.csv")
    assert g.actual_default.is_monotonic_increasing
    profit = one(con, """select sum(net_profit) from loans.loans where term_months = 36 and is_matured
        and defaulted is not null and issue_month >= date '2015-01-01'""")[0]
    assert g.net_profit.sum() == pytest.approx(profit)
    assert g.loans.sum() == json.loads((OUT / "default_summary.json").read_text())["test_loans"]
