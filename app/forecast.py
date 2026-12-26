"""Forecasts posts per window for each hashtag, and checks how good that is."""
import logging

import pandas as pd

from config import FORECAST_CSV, HORIZON, MIN_WINDOWS, ML_CSV

logging.getLogger("cmdstanpy").setLevel(logging.WARNING)
logging.getLogger("prophet").setLevel(logging.WARNING)

COLUMNS = ["yhat", "yhat_lower", "yhat_upper"]


def fit_and_predict(history, periods):
    """history has columns ds and y. Returns the forecast for the next periods."""
    from prophet import Prophet

    model = Prophet(
        interval_width=0.95,
        daily_seasonality=False, weekly_seasonality=False, yearly_seasonality=False,
        changepoint_prior_scale=0.02,
    )
    # The simulated feed rises and falls about once an hour. Learning a cycle
    # needs to have seen it repeat.
    if history["ds"].max() - history["ds"].min() >= pd.Timedelta(hours=2):
        model.add_seasonality(name="hourly", period=1 / 24, fourier_order=2)
    model.fit(history)

    step = history["ds"].diff().median()
    future = pd.DataFrame({"ds": [history["ds"].max() + step * (i + 1) for i in range(periods)]})
    result = model.predict(future)[["ds", *COLUMNS]]
    result[COLUMNS] = result[COLUMNS].clip(lower=0)  # there can't be negative posts
    return result


def forecast_all(features, horizon=HORIZON):
    """Two forecasts per hashtag.

    "future" uses all the data. "backtest" hides the latest windows and predicts
    them, so it can be compared with what really happened.
    """
    parts = []
    for hashtag, group in features.groupby("hashtag"):
        series = group.sort_values("timestamp")[["timestamp", "posts"]]
        series = series.set_axis(["ds", "y"], axis=1)
        if len(series) < MIN_WINDOWS + horizon:
            continue
        known, hidden = series.iloc[:-horizon], series.iloc[-horizon:]

        backtest = fit_and_predict(known, horizon).assign(kind="backtest")
        backtest["actual"] = hidden["y"].to_numpy()
        backtest["naive"] = known["y"].iloc[-1]  # "nothing will change"
        future = fit_and_predict(series, horizon).assign(kind="future")
        parts += [part.assign(hashtag=hashtag) for part in (backtest, future)]
    if not parts:
        raise ValueError(
            f"Each hashtag needs at least {MIN_WINDOWS + horizon} windows of history."
        )
    return pd.concat(parts, ignore_index=True)


def accuracy(forecast):
    """Average error in posts per window, next to a no-change forecast."""
    tested = forecast[forecast["kind"] == "backtest"]
    inside = tested["actual"].between(tested["yhat_lower"], tested["yhat_upper"])
    return {
        "model_error": float((tested["actual"] - tested["yhat"]).abs().mean()),
        "naive_error": float((tested["actual"] - tested["naive"]).abs().mean()),
        "coverage": float(inside.mean()),
    }


if __name__ == "__main__":
    forecast = forecast_all(pd.read_csv(ML_CSV, parse_dates=["timestamp"]))
    forecast.to_csv(FORECAST_CSV, index=False)
    result = accuracy(forecast)
    print(f"Average error: {result['model_error']:.2f} posts per window "
          f"(no-change forecast: {result['naive_error']:.2f})")
