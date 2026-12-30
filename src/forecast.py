"""Forecast monthly loan volume and interest income: ARIMA against Prophet, with naive baselines.

Every model makes a 12-month forecast from eleven quarterly start dates, seeing only data up to that
date. Results are reported separately for starts in 2015-2016, when growth broke, and in 2017. The
2019 forecast uses the model with the lowest error over the 2017 starts, the regime closest to 2019.
That choice was made after seeing the scores, and no 2019 actuals exist to test it.
"""
import json
import logging
import pathlib
import warnings
from concurrent.futures import ProcessPoolExecutor
from itertools import product

import numpy as np
import pandas as pd
from prophet import Prophet
from statsmodels.tsa.statespace.sarimax import SARIMAX

import warehouse

logging.getLogger("cmdstanpy").disabled = True
warnings.filterwarnings("ignore")
OUT = warehouse.ROOT / "outputs"
START = "2012-01-01"
HORIZON = 12
LEVEL = 0.8
ORIGINS = pd.date_range("2015-06-01", "2017-12-01", freq="QS-DEC")
BUDGET_ORIGIN = pd.Timestamp("2017-12-01")


def naive(y):
    point = np.repeat(y.iloc[-1], HORIZON)
    return point, point, point


def seasonal_naive(y):
    point = y.iloc[-12:].to_numpy()
    return point, point, point


def arima(y):
    """Lowest AICc over a small grid, on the log scale with one difference, with or without drift."""
    best = None
    for p, q, seasonal, trend in product(range(3), range(3), [(0, 0, 0, 0), (1, 0, 0, 12)], ["n", "c"]):
        fit = SARIMAX(np.log(y), order=(p, 1, q), seasonal_order=seasonal, trend=trend).fit(
            disp=False, maxiter=500)
        if fit.mle_retvals["converged"] and (best is None or fit.aicc < best.aicc):
            best = fit
    f = best.get_forecast(HORIZON)
    band = np.exp(f.conf_int(alpha=1 - LEVEL).to_numpy())
    return np.exp(f.predicted_mean.to_numpy()), band[:, 0], band[:, 1]


def prophet(y):
    m = Prophet(yearly_seasonality=True, weekly_seasonality=False, daily_seasonality=False,
                interval_width=LEVEL)
    np.random.seed(0)
    m.fit(pd.DataFrame({"ds": y.index, "y": np.log(y.to_numpy())}), seed=0)
    f = m.predict(m.make_future_dataframe(HORIZON, freq="MS")).tail(HORIZON)
    return tuple(np.exp(f[c].to_numpy()) for c in ("yhat", "yhat_lower", "yhat_upper"))


MODELS = {"Last value": naive, "Same month last year": seasonal_naive, "ARIMA": arima, "Prophet": prophet}


def run(job):
    series, y, model, origin = job
    history = y[START:origin]
    point, low, high = MODELS[model](history)
    months = pd.date_range(origin + pd.offsets.MonthBegin(), periods=HORIZON, freq="MS")
    return pd.DataFrame({"series": series, "model": model, "origin": origin, "month": months,
                         "forecast": point, "low": low, "high": high, "actual": y.reindex(months).to_numpy()})


def mape(d):
    return float((d.forecast / d.actual - 1).abs().mean() * 100)


def load():
    con = warehouse.connect()
    volume = con.sql("select month, funded_amount from loans.monthly_originations order by month").df()
    # January to March 2019 lack interest from loans issued in 2019, so the series stops in 2018.
    interest = con.sql("""select month, interest_income from loans.monthly_interest
                          where month < date '2019-01-01' order by month""").df()
    out = {}
    for name, frame in (("Loan volume", volume), ("Interest income", interest)):
        s = frame.set_index(pd.to_datetime(frame.month)).iloc[:, 1].asfreq("MS")
        s = s.round()  # whole dollars: parallel sums differ in the last digits, enough to move an ARIMA fit
        assert s[START:].notna().all()
        out[name] = s
    return out


def main():
    data = load()
    jobs = [(s, y, m, o) for s, y in data.items() for m in MODELS for o in ORIGINS]
    with ProcessPoolExecutor(4) as pool:
        backtest = pd.concat(pool.map(run, jobs), ignore_index=True)
        groups = {"mape_2015_2016_starts": backtest[backtest.origin < "2017-01-01"],
                  "mape_2017_starts": backtest[backtest.origin >= "2017-01-01"],
                  "mape_2018": backtest[backtest.origin == BUDGET_ORIGIN]}
        scores = pd.DataFrame({k: d.groupby(["series", "model"]).apply(mape) for k, d in groups.items()})
        bands = backtest[backtest.model.isin(["ARIMA", "Prophet"])]
        inside = (bands.actual >= bands.low) & (bands.actual <= bands.high)
        scores["pct_inside_80_band"] = inside.groupby([bands.series, bands.model]).mean() * 100
        scores = scores.reset_index()
        chosen = scores.loc[scores.groupby("series").mape_2017_starts.idxmin()].set_index("series").model.to_dict()
        final = pd.concat(pool.map(run, [(s, y, chosen[s], y.index[-1]) for s, y in data.items()]))
    backtest.to_csv(OUT / "forecast_backtest.csv", index=False)
    scores.round(2).to_csv(OUT / "forecast_scores.csv", index=False)
    final.drop(columns="actual").to_csv(OUT / "forecast_2019.csv", index=False)
    pd.concat([y.rename("actual").reset_index().assign(series=s) for s, y in data.items()]).to_csv(
        OUT / "monthly_actuals.csv", index=False)
    (OUT / "forecast_choice.json").write_text(json.dumps(chosen, indent=1))
    print(scores.round(2).to_string(), chosen, final.groupby("series")[["forecast", "low", "high"]].sum() / 1e6, sep="\n")


if __name__ == "__main__":
    main()
