import os
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TREND_CSV = DATA_DIR / "trend_dataset.csv"
ML_CSV = DATA_DIR / "ml_dataset.csv"
FORECAST_CSV = DATA_DIR / "forecast.csv"
INSIGHTS_CSV = DATA_DIR / "insights.csv"

WINDOW_SECONDS = 60
HORIZON = 15          # windows to forecast ahead
MIN_WINDOWS = 30      # least history needed per hashtag

STREAM_NAME = "social_posts"
CONSUMER_GROUP = "trend_engine"
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
