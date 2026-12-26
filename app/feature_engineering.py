import pandas as pd

from config import ML_CSV, TREND_CSV

# What makes a hashtag "trend", and how much each part counts.
TREND_WEIGHTS = {
    "posts": 0.35,
    "engagement_rate": 0.25,
    "virality_score": 0.20,
    "avg_velocity": 0.10,
    "avg_watch_time": 0.10,
}


def scale(series):
    """0 for the lowest value and 1 for the highest."""
    spread = series.max() - series.min()
    return (series - series.min()) / spread if spread else series * 0.0


def add_features(trend):
    df = trend.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    posts = df["posts"].replace(0, float("nan"))
    impressions = df["impressions"].replace(0, float("nan"))

    df["engagement"] = df["likes"] + df["comments"] + df["shares"]
    df["engagement_rate"] = df["engagement"] / impressions
    df["virality_score"] = df["shares"] / impressions
    df["avg_watch_time"] = df["watch_time"] / posts
    df["avg_ctr"] = df["ctr"] / posts
    df["avg_velocity"] = df["engagement_velocity"] / posts
    df["avg_sentiment"] = df["sentiment"] / posts
    df = df.fillna(0.0)

    # Scaled first. Otherwise the feature with the biggest raw numbers
    # (engagement velocity) decides the whole score.
    df["trend_score"] = sum(
        weight * scale(df[name]) for name, weight in TREND_WEIGHTS.items()
    )
    return df.sort_values(["timestamp", "hashtag"]).reset_index(drop=True)


if __name__ == "__main__":
    features = add_features(pd.read_csv(TREND_CSV))
    features.to_csv(ML_CSV, index=False)
    print(f"Saved {len(features)} rows to {ML_CSV.name}")
