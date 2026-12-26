import math
import random
import time
from datetime import datetime

from faker import Faker

from config import REDIS_URL, STREAM_NAME

# Create a Faker object to generate realistic fake data
fake = Faker()


# Hashtag Popularity
# Assigned numbers act as weights, not %
HASHTAG_POPULARITY = {
    "#AI": 35,
    "#Python": 25,
    "#DataScience": 15,
    "#MachineLearning": 10,
    "#Climate": 10,
    "#Football": 5
}

# Possible media attached to a post
MEDIA_TYPES = ["image", "video", "text"]

# User Profiles
# Each profile contains, follower count range
# expected engagement rate range
# if acc is verified

USER_TYPES = {
    "casual": {
        "followers": (100, 5_000),
        "engagement": (0.04, 0.10),  # 4% - 10%
        "verified": False
    },
    "creator": {
        "followers": (5_000, 100_000),
        "engagement": (0.02, 0.06),  # 2% - 6%
        "verified": False
    },
    "celebrity": {
        "followers": (100_000, 5_000_000),
        "engagement": (0.01, 0.03),  # 1% - 3%
        "verified": True
    }
}

# How each hashtag's popularity moves: a slow wave, plus occasional bursts.
# Without this every hashtag would be flat noise, with nothing to forecast.
WAVE_MINUTES = 60
BURST_EVERY_MINUTES = 90
BURST_MINUTES = 6
BURST_SIZE = 3.0
POSTS_PER_MINUTE = 45


def current_popularity(now):
    """Expected posts per minute for each hashtag at a moment in time."""
    minutes = now.timestamp() / 60
    total = sum(HASHTAG_POPULARITY.values())
    rates = {}
    for index, (hashtag, weight) in enumerate(HASHTAG_POPULARITY.items()):
        phase = 2 * math.pi * index / len(HASHTAG_POPULARITY)
        wave = 1 + 0.45 * math.sin(2 * math.pi * minutes / WAVE_MINUTES + phase)
        # Each hashtag bursts at its own point in the cycle.
        since_burst = (minutes + index * 37) % BURST_EVERY_MINUTES
        burst = BURST_SIZE if since_burst < BURST_MINUTES else 1
        rates[hashtag] = POSTS_PER_MINUTE * weight / total * wave * burst
    return rates


def generate_user():
    # Generate a random user profile
    user_type = random.choices(
        list(USER_TYPES.keys()),
        weights=[80, 18, 2],
        k = 1
    )[0]
    
    # Retrieve settings for selected user type
    profile = USER_TYPES[user_type]
    
    return{
        "user_id": fake.uuid4(),
        "user_type": user_type,
        "followers": random.randint(*profile["followers"]),
        "verified": str(profile["verified"]),
        "country": fake.country()
    }

def generate_content(now):
    # Popular hashtags appear more often, and popularity changes over time
    rates = current_popularity(now)
    hashtag = random.choices(list(rates), weights=list(rates.values()), k=1)[0]

    return {
        "hashtag": hashtag,
        "caption": fake.sentence(nb_words=10),
        "media_type": random.choice(MEDIA_TYPES)
    }


def generate_engagement(user, content):
    # Estimate likes, comments and shares based on popularity, engagement rate etc
    # get engagment range for users category
    profile = USER_TYPES[user["user_type"]]
    
    # pick a random engagement rate within allowed range
    engagement_rate  = random.uniform(
        profile["engagement"][0],
        profile["engagement"][1]
    )
    
    # Popular hashtags to slightly increase engagement
    hashtag_boost = 1 + (
        HASHTAG_POPULARITY[content["hashtag"]] / 100                 
    )
    
    media_boost = {
        "text": 1.0, 
        "image": 1.1,
        "video": 1.3
    }
    
    likes = int(
        user["followers"]
        * engagement_rate
        * hashtag_boost
        * media_boost[content["media_type"]]
    )
    
    # Average watch time (seconds)
    watch_time = round(
        random.uniform(3, 60),
        2
    )

    # Click-through rate
    ctr = round(
        random.uniform(1.5, 12),
        2
    )

    # Sentiment score
    sentiment = round(
        random.uniform(-1, 1),
        2
    )

    # Engagement velocity
    engagement_velocity = round(
        likes / random.uniform(5, 60),
        2
    )
    
    comments = int(likes * random.uniform(0.05, 0.15))
    shares = int(likes * random.uniform(0.02, 0.10))
    
    impressions = int(
        likes * random.uniform(2.0, 6.0)
    )
    
    return{
        "likes": likes,
        "comments": comments,
        "shares": shares,
        "impressions": impressions,
        "watch_time": watch_time,
        "ctr": ctr,
        "sentiment": sentiment,
        "engagement_velocity": engagement_velocity
    }

def generate_post(now=None):
    # combine user data, content, engagement into single media post
    now = now or datetime.now()
    user = generate_user()
    content = generate_content(now)
    engagement = generate_engagement(user, content)

    return {
        "post_id": fake.uuid4(),
        "timestamp": now.isoformat(),
        **user,
        **content,
        **engagement
    }


def stream_posts():
    # continuously generate posts and push them into the Redis stream
    import redis

    client = redis.Redis.from_url(REDIS_URL, decode_responses=True)
    while True:
        now = datetime.now()
        post = {key: str(value) for key, value in generate_post(now).items()}
        # Keep the stream from growing without limit
        stream_id = client.xadd(STREAM_NAME, post, maxlen=100_000, approximate=True)
        print(f"Sent: {stream_id} | {post['hashtag']}")
        # Busier moments produce posts faster, at random intervals
        time.sleep(random.expovariate(sum(current_popularity(now).values()) / 60))


if __name__ == "__main__":
    stream_posts()
