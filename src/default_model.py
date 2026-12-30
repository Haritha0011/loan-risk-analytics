"""Predict which 36-month loans default, using only what was known at application.

Train: loans issued Aug 2012 to Jun 2014. Validate: Jul to Dec 2014. Test: Jan 2015 to Mar 2016, the
last loans whose full three years are visible. Anything recorded after issue (payments, later
credit scores, hardship flags) is left out because it gives the answer away. The lender's rate and
grade are also left out of the main models and used as the benchmark to beat.
"""
import json

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

import warehouse

OUT = warehouse.ROOT / "outputs"
SKEWED = ["funded_amount", "annual_income", "revolving_balance", "avg_account_balance",
          "total_card_limit", "total_credit_limit"]
PLAIN = ["dti", "fico", "delinq_2yrs", "inquiries_6m", "open_accounts", "public_records",
         "revolving_utilization", "total_accounts", "mortgage_accounts", "card_utilization",
         "accounts_opened_24m", "pct_cards_over_75", "months_since_new_account", "accounts_opened_12m",
         "employment_years", "credit_history_years", "loan_to_income"]
CATEGORIES = ["home_ownership", "purpose", "verification_status"]
FEATURES = SKEWED + PLAIN + CATEGORIES


def load():
    d = warehouse.connect().sql("""select * from loans.loans
        where term_months = 36 and is_matured and defaulted is not null
          and issue_month >= date '2012-08-01' order by loan_id""").df()
    d["employment_years"] = d.emp_length.replace({"< 1 year": "0 years"}).str.extract(r"(\d+)")[0].astype(float)
    d["credit_history_years"] = (d.issue_month - d.first_credit_month).dt.days / 365.25
    d["loan_to_income"] = (d.funded_amount / d.annual_income).clip(upper=5)
    d[SKEWED] = np.log1p(d[SKEWED].astype(float))
    d["purpose"] = d.purpose.where(d.purpose.map(d.purpose.value_counts()) >= 1000, "other")
    d[CATEGORIES] = d[CATEGORIES].astype("category")
    return d


def logistic():
    numeric = make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler())
    return make_pipeline(
        ColumnTransformer([("n", numeric, SKEWED + PLAIN), ("c", OneHotEncoder(drop="first"), CATEGORIES)]),
        LogisticRegression(alpha=10, max_iter=2000))


def boosting(leaves=15, rounds=300):
    return HistGradientBoostingClassifier(learning_rate=0.05, max_leaf_nodes=leaves, max_iter=rounds,
                                          min_samples_leaf=200, l2_regularization=1.0, early_stopping=False,
                                          categorical_features="from_dtype", random_state=0)


def main():
    d = load()
    train = d[d.issue_month < "2014-07-01"]
    valid = d[(d.issue_month >= "2014-07-01") & (d.issue_month < "2015-01-01")]
    test = d[d.issue_month >= "2015-01-01"].copy()
    y = test.defaulted

    # Boosting size is picked on the validation months; both models then refit on train + validation.
    grid = {(l, r): roc_auc_score(valid.defaulted, boosting(l, r).fit(train[FEATURES], train.defaulted)
                                  .predict_proba(valid[FEATURES])[:, 1]) for l in (8, 15, 31) for r in (200, 400)}
    leaves, rounds = max(grid, key=grid.get)
    fit = pd.concat([train, valid])
    logit = logistic().fit(fit[FEATURES], fit.defaulted)
    gbm = boosting(leaves, rounds).fit(fit[FEATURES], fit.defaulted)
    priced = [*FEATURES, "interest_rate"]
    gbm_priced = boosting(leaves, rounds).fit(fit[priced], fit.defaulted)
    # Would this have worked with outcomes known at the time? Train on loans finished by Dec 2015.
    early = d[d.issue_month <= "2012-12-01"]
    q1 = test[test.issue_month >= "2016-01-01"]
    as_of = logistic().fit(early[FEATURES], early.defaulted).predict_proba(q1[FEATURES])[:, 1]

    scores = {"Lender's sub-grade": test.sub_grade.rank(method="dense"),
              "Logistic regression": logit.predict_proba(test[FEATURES])[:, 1],
              "Gradient boosting": gbm.predict_proba(test[FEATURES])[:, 1],
              "Gradient boosting + lender's rate": gbm_priced.predict_proba(test[priced])[:, 1]}
    rng = np.random.default_rng(0)
    samples = [rng.integers(0, len(test), len(test)) for _ in range(100)]
    rows, boot = [], {}
    for name, p in scores.items():
        p = np.asarray(p, float)
        boot[name] = np.array([roc_auc_score(y.to_numpy()[i], p[i]) for i in samples])
        prob = name != "Lender's sub-grade"
        rows.append({"model": name, "auc": roc_auc_score(y, p), "auc_low": np.quantile(boot[name], .025),
                     "auc_high": np.quantile(boot[name], .975), "avg_precision": average_precision_score(y, p),
                     "brier": brier_score_loss(y, p) if prob else np.nan,
                     "avg_predicted": p.mean() if prob else np.nan, "actual_rate": y.mean()})
    pd.DataFrame(rows).round(4).to_csv(OUT / "default_scores.csv", index=False)

    test["pd"] = scores["Gradient boosting"]
    test["risk_group"] = pd.qcut(test.pd.rank(method="first"), 10, labels=range(1, 11))
    test["funded"] = np.expm1(test.funded_amount)
    test["avg_rate"] = test.interest_rate * test.funded
    test["dollar_years"] = test.interest_received / test.interest_rate
    g = test.groupby("risk_group", observed=True).agg(
        loans=("pd", "size"), predicted_default=("pd", "mean"), actual_default=("defaulted", "mean"),
        funded=("funded", "sum"), avg_rate=("avg_rate", "sum"), net_profit=("net_profit", "sum"),
        dollar_years=("dollar_years", "sum"))
    g["avg_rate"] /= g.funded
    g["profit_per_loan"] = g.net_profit / g.loans
    g["annual_return"] = g.net_profit / g.dollar_years
    g.round(4).to_csv(OUT / "risk_groups.csv")

    names = [n.split("__")[-1] for n in logit[0].get_feature_names_out()]
    odds = pd.Series(np.exp(logit[-1].coef_[0]), names).rename("odds_ratio")
    odds.round(4).to_csv(OUT / "logistic_odds.csv", index_label="feature")
    sample = test.sample(40_000, random_state=0)
    imp = permutation_importance(gbm, sample[FEATURES], sample.defaulted, scoring="roc_auc", n_repeats=3,
                                 random_state=0, n_jobs=1)
    drivers = pd.Series(imp.importances_mean, FEATURES).sort_values(ascending=False).rename("auc_drop")
    drivers.round(5).to_csv(OUT / "boosting_drivers.csv", index_label="feature")

    gap = boot["Gradient boosting"] - boot["Lender's sub-grade"]
    gap2 = boot["Gradient boosting"] - boot["Logistic regression"]
    summary = {"train_loans": len(fit), "test_loans": len(test), "test_default_rate": y.mean(),
               "leaves": leaves, "rounds": rounds, "validation_auc": max(grid.values()),
               "boosting_minus_grade_ci": np.quantile(gap, [.025, .975]).tolist(),
               "boosting_minus_logistic_ci": np.quantile(gap2, [.025, .975]).tolist(),
               "as_of_2015_logistic_auc_q1_2016": roc_auc_score(q1.defaulted, as_of),
               "same_quarter_logistic_auc": roc_auc_score(q1.defaulted, logit.predict_proba(q1[FEATURES])[:, 1])}
    (OUT / "default_summary.json").write_text(json.dumps(summary, indent=1))
    print(pd.DataFrame(rows).round(4).to_string(), g.round(4).to_string(), odds.sort_values().round(3).to_string(),
          drivers.head(12).round(4).to_string(), json.dumps(summary, indent=1), sep="\n")


if __name__ == "__main__":
    main()
