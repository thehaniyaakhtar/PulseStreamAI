"""Reads posts from Redis and appends finished windows to the trend dataset."""
import csv

import redis

from config import CONSUMER_GROUP, REDIS_URL, STREAM_NAME, TREND_CSV
from producer import HASHTAG_POPULARITY
from window_aggregator import COLUMNS, WindowAggregator


def append_rows(rows, path=TREND_CSV):
    is_new = not path.exists()
    path.parent.mkdir(exist_ok=True)
    with open(path, "a", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS)
        if is_new:
            writer.writeheader()
        writer.writerows(rows)


def ensure_group(client):
    """Returns True the first time, when no window has been saved yet."""
    try:
        client.xgroup_create(STREAM_NAME, CONSUMER_GROUP, id="0", mkstream=True)
        return True
    except redis.ResponseError as error:
        if "BUSYGROUP" not in str(error):  # the group already exists
            raise
        return False


def consume_posts(client, path=TREND_CSV, forever=True):
    """A consumer group remembers what was read, so a restart doesn't recount.

    Posts are acknowledged once their window is saved. After a restart, posts from
    the unfinished window are read again rather than lost.
    """
    if ensure_group(client):
        path.unlink(missing_ok=True)  # don't mix a new stream with the sample data
    aggregator = WindowAggregator(HASHTAG_POPULARITY)
    unsaved = []
    position = "0"  # first re-read anything delivered but not acknowledged
    while True:
        replies = client.xreadgroup(
            CONSUMER_GROUP, "worker-1", {STREAM_NAME: position}, count=500,
            block=2000 if forever else None,
        )
        events = replies[0][1] if replies else []
        if not events:
            if position != ">":
                position = ">"
                continue
            if not forever:
                return
            continue

        for stream_id, post in events:
            rows = aggregator.add(post)
            if rows:
                append_rows(rows, path)
                client.xack(STREAM_NAME, CONSUMER_GROUP, *unsaved)
                unsaved = []
                counts = ", ".join(f"{row['hashtag']} {row['posts']}" for row in rows[-6:])
                print(f"Window {rows[-1]['timestamp']:%H:%M} saved: {counts}")
            unsaved.append(stream_id)
        if position != ">":
            position = events[-1][0]


if __name__ == "__main__":
    # The timeout must be longer than the time we wait for new posts.
    consume_posts(redis.Redis.from_url(REDIS_URL, decode_responses=True, socket_timeout=30))
