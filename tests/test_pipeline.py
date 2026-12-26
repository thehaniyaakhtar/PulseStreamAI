import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import fakeredis
import pandas as pd

from analytics import build_insights
from config import CONSUMER_GROUP, STREAM_NAME
from consumer import consume_posts
from feature_engineering import add_features
from producer import generate_post
from simulation import Simulation
from window_aggregator import WindowAggregator

START = datetime(2026, 1, 1, 9, 0)


def post(minute, hashtag="#AI"):
    return {**generate_post(START + timedelta(minutes=minute)), "hashtag": hashtag}


class AggregationTests(unittest.TestCase):
    def test_a_backlog_is_split_by_when_posts_were_made(self):
        aggregator = WindowAggregator(["#AI", "#Python"])
        rows = [row for minute in (0, 0.5, 1, 3) for row in aggregator.add(post(minute))]
        counts = [(row["timestamp"].minute, row["posts"]) for row in rows if row["hashtag"] == "#AI"]
        self.assertEqual(counts, [(0, 2), (1, 1), (2, 0)])
        self.assertTrue(all(r["posts"] == 0 for r in rows if r["hashtag"] == "#Python"))

    def test_redis_consumer_does_not_lose_or_repeat_posts_after_a_restart(self):
        client = fakeredis.FakeRedis(decode_responses=True)
        path = Path(tempfile.mkdtemp()) / "trend.csv"

        def send(*minutes):
            for minute in minutes:
                client.xadd(STREAM_NAME, {k: str(v) for k, v in post(minute).items()})

        send(0, 0.2, 1, 1.5)
        consume_posts(client, path, forever=False)
        self.assertEqual(client.xpending(STREAM_NAME, CONSUMER_GROUP)["pending"], 2)
        send(2)
        consume_posts(client, path, forever=False)  # a new process after a restart
        ai = pd.read_csv(path).query("hashtag == '#AI'")
        self.assertEqual(ai["posts"].tolist(), [2, 2])


class AnalysisTests(unittest.TestCase):
    def test_features_handle_empty_windows(self):
        simulation = Simulation(START, seed=1)
        simulation.advance(20)
        features = add_features(simulation.frame())
        self.assertFalse(features.isna().any().any())
        self.assertTrue(features["trend_score"].between(0, 1).all())
        self.assertEqual(len(features), 20 * 6)

    def test_alerts_compare_posts_with_predicted_posts(self):
        times = pd.date_range(START, periods=10, freq="min")
        features = pd.DataFrame({"timestamp": times, "hashtag": "#AI", "posts": 10.0, "trend_score": 0.5})
        columns = dict(hashtag="#AI", yhat=10.0, yhat_lower=5.0, yhat_upper=15.0, naive=10.0)

        def direction_and_alert(actuals, ahead):
            tested = pd.DataFrame({"ds": times[-5:], "actual": actuals, "kind": "backtest", **columns})
            future = pd.DataFrame({"ds": times[-5:], "kind": "future", **columns, "yhat": ahead})
            row = build_insights(features, pd.concat([tested, future])).iloc[0]
            return row["direction"], row["anomaly"]

        self.assertEqual(direction_and_alert([10] * 5, 10), ("Steady", ""))
        self.assertEqual(direction_and_alert([10, 10, 10, 10, 40], 20), ("Rising", ""))
        self.assertEqual(direction_and_alert([10, 10, 10, 30, 40], 5), ("Falling", "Spike"))


if __name__ == "__main__":
    unittest.main()
