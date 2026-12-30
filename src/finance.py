"""Variance analysis, profit per loan and 2019 scenarios.

Net profit is seen from whoever holds the loan: interest + late fees + recoveries - collection fees
- principal lost. Funding, servicing, marketing and tax are not in the data and not included.
"""
import json

import pandas as pd

import warehouse

OUT = warehouse.ROOT / "outputs"
# Latest complete year of finished loans for each term.
RECENT = "((term_months = 36 and issue_quarter >= '2015-04-01') or (term_months = 60 and issue_quarter >= '2013-04-01'))"
SCENARIOS = {
    # volume against the base forecast, credit losses against the latest finished loans
    "Best": (1.30, 0.75),
    "Base": (1.00, 1.00),
    "Worst": (0.80, 1.50),
}


def budget_variance():
    """2018 interest against a budget: the chosen model's forecast made with data to December 2017."""
    b = pd.read_csv(OUT / "forecast_backtest.csv", parse_dates=["month", "origin"])
    chosen = json.loads((OUT / "forecast_choice.json").read_text())["Interest income"]
    b = b[(b.series == "Interest income") & (b.model == chosen) & (b.origin == "2017-12-01")]
    v = b[["month", "forecast", "actual"]].rename(columns={"forecast": "budget"})
    v["variance"] = v.actual - v.budget
    v["variance_pct"] = v.variance / v.budget * 100
    return v


def rate_volume_mix(con):
    """Split the 2018-over-2017 change in interest contracted on new loans. The parts add up exactly."""
    d = con.sql("select * from loans.contracted_interest").df().pivot(
        index=["grade", "term_months"], columns="issue_year", values=["funded_amount", "annual_interest"]).fillna(0)
    f0, f1 = d["funded_amount"][2017], d["funded_amount"][2018]
    i0, i1 = d["annual_interest"][2017], d["annual_interest"][2018]
    r0, r1 = i0 / f0, i1 / f1
    avg0 = i0.sum() / f0.sum()
    volume = (f1.sum() - f0.sum()) * avg0
    mix = (f1 * r0).sum() - f1.sum() * avg0
    rate = (f1 * (r1 - r0)).sum()
    parts = {"2017": i0.sum(), "Volume": volume, "Mix": mix, "Rate": rate, "2018": i1.sum()}
    assert abs(i0.sum() + volume + mix + rate - i1.sum()) < 1
    return pd.Series(parts, name="annual_interest").rename_axis("step").reset_index()


def unit_economics(con, by):
    return con.sql(f"""
        select {by}, sum(loans) as loans, sum(funded_amount) / sum(loans) as avg_loan,
               sum(defaults) / sum(resolved_loans) as default_rate,
               sum(interest_and_fees) / sum(loans) as interest_per_loan,
               sum(principal_lost - net_recoveries) / sum(loans) as loss_per_loan,
               sum(net_profit) / sum(loans) as profit_per_loan,
               sum(net_profit) / sum(dollar_years) as annual_return
        from loans.vintages group by {by} order by {by}""").df()


def scenarios(con):
    """Lifetime result of loans issued in 2019: 2018 mix and rates, recent repayment behaviour."""
    recent = con.sql(f"""select grade, term_months, sum(funded_amount) as funded,
        sum(interest_and_fees) / sum(funded_amount) as interest_yield,
        sum(principal_lost - net_recoveries) / sum(funded_amount) as loss_rate,
        sum(dollar_years) / sum(funded_amount) as years
        from loans.vintages where {RECENT} group by all""").df()
    mix = con.sql("""select grade, term_months, funded_amount as funded_2018,
        annual_interest / funded_amount as rate_2018 from loans.contracted_interest where issue_year = 2018""").df()
    d = mix.merge(recent, on=["grade", "term_months"], validate="one_to_one")
    assert len(d) == len(mix)
    share = d.funded_2018 / d.funded_2018.sum()
    interest_yield = (share * d.rate_2018 * d.years).sum()  # today's rates on recent paydown speed
    loss_rate = (share * d.loss_rate).sum()
    years = (share * d.years).sum()
    f = pd.read_csv(OUT / "forecast_2019.csv")
    base_volume = f[f.series == "Loan volume"].forecast.sum()
    rows, grid = [], []
    for name, (vol, loss) in SCENARIOS.items():
        funded = base_volume * vol
        interest, lost = funded * interest_yield, funded * loss_rate * loss
        rows.append({"scenario": name, "volume_factor": vol, "loss_factor": loss, "funded": funded,
                     "interest": interest, "credit_losses": lost, "net_profit": interest - lost,
                     "annual_return": (interest - lost) / (funded * years)})
    for loss in (0.75, 1.0, 1.25, 1.5, 1.75):
        for vol in (0.8, 0.9, 1.0, 1.15, 1.3):
            grid.append({"loss_factor": loss, "volume_factor": vol,
                         "net_profit": base_volume * vol * (interest_yield - loss_rate * loss)})
    return pd.DataFrame(rows), pd.DataFrame(grid), interest_yield / loss_rate


def main():
    con = warehouse.connect()
    v, rvm = budget_variance(), rate_volume_mix(con)
    sc, grid, breakeven = scenarios(con)
    v.to_csv(OUT / "variance_2018.csv", index=False)
    rvm.to_csv(OUT / "rate_volume_mix.csv", index=False)
    by_grade = unit_economics(con, "term_months, grade")
    by_year = unit_economics(con, "term_months, year(issue_quarter)::int").rename(columns=lambda c: "issue_year" if "year(" in c.lower() or c.startswith("CAST") else c)
    by_grade.to_csv(OUT / "unit_economics_by_grade.csv", index=False)
    by_year.to_csv(OUT / "unit_economics_by_year.csv", index=False)
    sc.to_csv(OUT / "scenarios_2019.csv", index=False)
    grid.to_csv(OUT / "scenario_grid.csv", index=False)
    groups = pd.read_csv(OUT / "risk_groups.csv")
    keep = groups[groups.risk_group < 10]
    summary = {"loss_multiple_at_zero_profit": breakeven,
               "budget_total": v.budget.sum(), "actual_total": v.actual.sum(),
               "test_net_profit": groups.net_profit.sum(), "without_riskiest_tenth": keep.net_profit.sum(),
               "return_all": groups.net_profit.sum() / groups.dollar_years.sum(),
               "return_without_riskiest_tenth": keep.net_profit.sum() / keep.dollar_years.sum()}
    (OUT / "finance_summary.json").write_text(json.dumps(summary, indent=1))
    for x in (v, rvm, by_grade.round(4), by_year.round(4), sc.round(4), summary):
        print(x if isinstance(x, dict) else x.to_string())


if __name__ == "__main__":
    main()
