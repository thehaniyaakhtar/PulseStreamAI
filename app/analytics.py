"""Ranks hashtags, labels their direction and flags unusual activity."""
import numpy as np
import pandas as pd

from config import FORECAST_CSV, INSIGHTS_CSV, ML_CSV

RECENT = 5            # windows that count as "now"
MEANINGFUL = 0.10     # smaller changes than this are called steady


def build_insights(features, forecast):
    rows = []
    for hashtag, group in features.groupby("hashtag"):
        predicted = forecast[forecast["hashtag"] == hashtag]
        future = predicted[predicted["kind"] == "future"]
        tested = predicted[predicted["kind"] == "backtest"].tail(RECENT)
        if future.empty or tested.empty:
            continue
        recent = group.sort_values("timestamp").tail(RECENT)
        now, ahead = recent["posts"].mean(), future["yhat"].mean()
        change = (ahead - now) / max(now, 1)

        # Compare like with like: actual posts against posts predicted for the
        # same minutes by a model that hadn't seen them. One window outside the
        # range can be chance, so an alert needs two.
        above = (tested["actual"] > tested["yhat_upper"]).sum()
        below = (tested["actual"] < tested["yhat_lower"]).sum()
        rows.append({
            "hashtag": hashtag,
            "trend_score": recent["trend_score"].mean(),
            "posts_now": now,
            "posts_expected": tested["yhat"].mean(),
            "posts_forecast": ahead,
            "change": change,
            "direction": (
                "Rising" if change > MEANINGFUL
                else "Falling" if change < -MEANINGFUL else "Steady"
            ),
            "is_anomaly": bool(max(above, below) >= 2),
            "anomaly": "Spike" if above >= 2 else "Drop" if below >= 2 else "",
        })
    insights = pd.DataFrame(rows).sort_values("trend_score", ascending=False)
    insights.insert(0, "rank", np.arange(1, len(insights) + 1))
    return insights.reset_index(drop=True)


if __name__ == "__main__":
    insights = build_insights(
        pd.read_csv(ML_CSV, parse_dates=["timestamp"]),
        pd.read_csv(FORECAST_CSV, parse_dates=["ds"]),
    )
    insights.to_csv(INSIGHTS_CSV, index=False, float_format="%.4f")
    print(insights[["rank", "hashtag", "trend_score", "direction", "anomaly"]].to_string(index=False))
