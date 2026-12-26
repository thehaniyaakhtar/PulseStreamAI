"""Turns a stream of posts into one row per hashtag per time window."""
from collections import defaultdict
from datetime import datetime, timedelta

from config import WINDOW_SECONDS

# Post field -> column in the aggregated dataset
TOTALS = {
    "likes": int,
    "comments": int,
    "shares": int,
    "impressions": int,
    "watch_time": float,
    "ctr": float,
    "sentiment": float,
    "engagement_velocity": float,
}
COLUMNS = ["timestamp", "hashtag", "posts", *TOTALS]


def window_start(moment, seconds=WINDOW_SECONDS):
    day = moment.replace(hour=0, minute=0, second=0, microsecond=0)
    elapsed = int((moment - day).total_seconds())
    return day + timedelta(seconds=elapsed - elapsed % seconds)


class WindowAggregator:
    """Groups posts by when they were made, not by when they were read.

    A consumer that starts late reads a backlog in a rush. Using arrival time
    would pile all of those posts into a single huge window.
    """

    def __init__(self, hashtags, seconds=WINDOW_SECONDS):
        self.hashtags = list(hashtags)
        self.seconds = seconds
        self.start = None
        self.totals = self._empty()

    @staticmethod
    def _empty():
        return defaultdict(lambda: {"posts": 0, **dict.fromkeys(TOTALS, 0)})

    def _close(self):
        # Quiet hashtags get a row of zeros, so every series is complete.
        rows = [
            {"timestamp": self.start, "hashtag": tag, **self.totals[tag]}
            for tag in self.hashtags
        ]
        self.start += timedelta(seconds=self.seconds)
        self.totals = self._empty()
        return rows

    def advance_to(self, moment):
        """Close every window that ended before this moment."""
        current = window_start(moment, self.seconds)
        if self.start is None:
            self.start = current
        rows = []
        while self.start < current:
            rows += self._close()
        return rows

    def add(self, post):
        """Count a post. Returns the rows of any windows it completed."""
        rows = self.advance_to(datetime.fromisoformat(post["timestamp"]))
        totals = self.totals[post["hashtag"]]
        totals["posts"] += 1
        for field, convert in TOTALS.items():
            totals[field] += convert(post[field])
        return rows
