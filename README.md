# PulseStream AI

Spots which hashtags are taking off, forecasts where they are heading over the next 15
minutes, and flags unusual activity. The posts are simulated.

**[Live demo](https://pulsestreamai.streamlit.app/)**

**Built with:** Python, Redis Streams, Prophet, pandas, Streamlit, Plotly, Docker Compose

![Dashboard with a spike alert, and a chart comparing actual posts with the forecast](docs/screenshot.png)

```text
producer ──> Redis Streams ──> consumer ──> 60-second windows ──> features ──> Prophet ──> dashboard
(fake posts)                                (trend_dataset.csv)                (forecast.csv)
```

## See it in two minutes

You don't need Redis for this. The dashboard runs the same steps in memory.

```bash
git clone https://github.com/thehaniyaakhtar/PulseStreamAI.git
cd PulseStreamAI
python -m venv venv
venv\Scripts\activate          # Windows; on Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
streamlit run app/dashboard.py
```

## Run the full pipeline

```bash
docker compose up -d            # start Redis
python app/producer.py          # terminal 1: creates posts
python app/consumer.py          # terminal 2: counts them per minute
```

After about 45 minutes there is enough history to forecast:

```bash
python app/feature_engineering.py
python app/forecast.py
python app/analytics.py
```

Then choose **Redis pipeline files** in the dashboard. The repository includes four
hours of sample data, which `python app/run_offline.py` rebuilds.

Set `REDIS_URL` if Redis isn't on this computer.

## How it works

**Simulated posts.** Each hashtag's popularity rises and falls about once an hour, with
an occasional six-minute burst. Without that there would be nothing to forecast.

**Windows.** Posts are grouped by when they were made, not when they were read. A
consumer that starts late can catch up without creating a false spike.

**Reliability.** The consumer uses a Redis consumer group and only acknowledges posts
once their window is saved. After a restart it re-reads the unfinished window.

**Trend score.** A weighted mix of volume (35%), engagement rate (25%), shares per
impression (20%), engagement velocity (10%) and watch time (10%). Each is scaled from
0 to 1 first, so no single measure dominates.

**Forecast.** One Prophet model per hashtag predicts posts per minute.

**Alerts.** The latest 15 minutes are hidden from a second model, which predicts them.
Two or more of the last five minutes outside its 95% range raise an alert.

## How good are the forecasts?

Across 12 simulated four-hour runs, tested on 15 minutes the model hadn't seen:

| | Average error, posts per minute |
| --- | --- |
| Prophet | 3.3 |
| Assuming no change | 4.9 |

93% of actual values fell inside the 95% range. These are simulated posts with a regular
hourly rhythm that the model is told to look for, so expect real social data to be much
harder.

## Test

```bash
pip install fakeredis
python -m unittest discover -s tests
```
