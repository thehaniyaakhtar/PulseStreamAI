"""Rebuilds every file in data/ from a simulated feed, without Redis."""
import random
from datetime import datetime

from faker import Faker

from analytics import build_insights
from config import DATA_DIR, FORECAST_CSV, INSIGHTS_CSV, ML_CSV, TREND_CSV
from feature_engineering import add_features
from forecast import accuracy, forecast_all
from simulation import Simulation

SEED = 7

if __name__ == "__main__":
    random.seed(SEED)
    Faker.seed(SEED)
    DATA_DIR.mkdir(exist_ok=True)
    simulation = Simulation(datetime(2026, 12, 1, 9, 0), seed=SEED)
    simulation.advance(240)

    trend = simulation.frame()
    features = add_features(trend)
    forecast = forecast_all(features)
    insights = build_insights(features, forecast)

    trend.to_csv(TREND_CSV, index=False, float_format="%.4f")
    features.to_csv(ML_CSV, index=False, float_format="%.4f")
    forecast.to_csv(FORECAST_CSV, index=False, float_format="%.4f")
    insights.to_csv(INSIGHTS_CSV, index=False, float_format="%.4f")
    print(accuracy(forecast))
    print(insights.round(2).to_string(index=False))
