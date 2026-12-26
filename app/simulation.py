"""Runs the same generate-and-aggregate steps in memory, without Redis.

The hosted dashboard uses this, so visitors see data moving.
"""
from datetime import timedelta

import numpy as np
import pandas as pd

from config import WINDOW_SECONDS
from producer import HASHTAG_POPULARITY, current_popularity, generate_post
from window_aggregator import WindowAggregator, window_start


class Simulation:
    def __init__(self, start, seed=None):
        self.now = window_start(start)
        self.random = np.random.default_rng(seed)
        self.aggregator = WindowAggregator(HASHTAG_POPULARITY)
        self.aggregator.advance_to(self.now)
        self.rows = []
        self.latest_posts = []

    def advance(self, windows=1, keep=240):
        """Simulate some windows, keeping only the most recent history."""
        for _ in range(windows):
            rate = sum(current_popularity(self.now).values()) * WINDOW_SECONDS / 60
            offsets = np.sort(self.random.uniform(0, WINDOW_SECONDS, self.random.poisson(rate)))
            posts = [generate_post(self.now + timedelta(seconds=float(s))) for s in offsets]
            for post in posts:
                self.rows += self.aggregator.add(post)
            self.now += timedelta(seconds=WINDOW_SECONDS)
            self.rows += self.aggregator.advance_to(self.now)
            self.latest_posts = posts[-6:][::-1]
        self.rows = self.rows[-keep * len(HASHTAG_POPULARITY):]

    def frame(self):
        return pd.DataFrame(self.rows)
