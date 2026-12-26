import random
from datetime import datetime

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from analytics import build_insights
from config import FORECAST_CSV, HORIZON, INSIGHTS_CSV, ML_CSV, WINDOW_SECONDS
from feature_engineering import add_features
from forecast import accuracy, forecast_all
from simulation import Simulation

REFRESH_SECONDS = 3
WINDOWS_PER_FORECAST = 5
BLUE, ORANGE, GRID = "#257de0", "#f47230", "#e7e7e7"

st.set_page_config(page_title="PulseStream AI", page_icon="📈", layout="wide")


# ---------- Data ----------

def refresh_forecast(state):
    state.features = add_features(state.simulation.frame())
    state.forecast = forecast_all(state.features)
    state.insights = build_insights(state.features, state.forecast)
    state.windows_since_forecast = 0


def start_simulation(state):
    state.simulation = Simulation(datetime.now(), seed=random.randrange(10**6))
    state.simulation.advance(180)
    refresh_forecast(state)


def step_simulation(state):
    state.simulation.advance(1)
    state.windows_since_forecast += 1
    if state.windows_since_forecast >= WINDOWS_PER_FORECAST:
        refresh_forecast(state)
    else:
        state.features = add_features(state.simulation.frame())


@st.cache_data(ttl=5)
def load_pipeline_files():
    return (
        pd.read_csv(ML_CSV, parse_dates=["timestamp"]),
        pd.read_csv(FORECAST_CSV, parse_dates=["ds"]),
        pd.read_csv(INSIGHTS_CSV, keep_default_na=False),
    )


# ---------- Charts ----------

def base_layout(figure, height, y_title):
    figure.update_layout(
        height=height, margin=dict(l=0, r=0, t=8, b=0), hovermode="x unified",
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", y=1.12, x=0),
        # Keeps the visitor's zoom when new data arrives.
        uirevision="keep",
    )
    figure.update_xaxes(showgrid=False, linecolor=GRID)
    figure.update_yaxes(title=y_title, gridcolor=GRID, rangemode="tozero")
    return figure


def forecast_chart(features, forecast, hashtag):
    history = features[features["hashtag"] == hashtag].tail(90)
    rows = forecast[forecast["hashtag"] == hashtag]
    tested, future = (rows[rows["kind"] == kind] for kind in ("backtest", "future"))

    figure = go.Figure()
    for part in (tested, future):
        figure.add_scatter(
            x=[*part["ds"], *part["ds"][::-1]],
            y=[*part["yhat_upper"], *part["yhat_lower"][::-1]],
            fill="toself", fillcolor="rgba(244,114,48,0.14)", line=dict(width=0),
            name="95% range", showlegend=part is future, hoverinfo="skip",
        )
    figure.add_scatter(
        x=history["timestamp"], y=history["posts"], name="Actual posts", mode="lines",
        line=dict(color=BLUE, width=2),
    )
    figure.add_scatter(
        x=tested["ds"], y=tested["yhat"], name="Predicted earlier, to check accuracy", mode="lines",
        line=dict(color=ORANGE, width=2, dash="dot"), hovertemplate="%{y:.1f}",
    )
    figure.add_scatter(
        x=future["ds"], y=future["yhat"], name="Forecast", mode="lines",
        line=dict(color=ORANGE, width=2), hovertemplate="%{y:.1f}",
    )
    return base_layout(figure, 380, "Posts per minute")


def score_chart(insights):
    ranked = insights.sort_values("trend_score")
    figure = go.Figure(go.Bar(
        x=ranked["trend_score"], y=ranked["hashtag"], orientation="h",
        marker=dict(color=BLUE, cornerradius=4), text=ranked["trend_score"].map("{:.2f}".format),
        textposition="outside", cliponaxis=False, hovertemplate="%{y}: %{x:.2f}<extra></extra>",
    ))
    figure = base_layout(figure, 270, "")
    figure.update_layout(hovermode="closest", bargap=0.45, margin=dict(r=40))
    figure.update_xaxes(visible=False, range=[0, max(ranked["trend_score"].max() * 1.1, 0.1)])
    return figure


# ---------- Page ----------

st.title("PulseStream AI")
st.write(
    "Which hashtags are taking off, where they are heading next, and what looks unusual. "
    "All posts here are simulated."
)

with st.sidebar:
    source = st.radio(
        "Data source", ["Live simulation", "Redis pipeline files"],
        help="The pipeline files are written by the producer, consumer and forecasting scripts.",
    )
    live = source == "Live simulation"
    running = st.toggle("Keep running", value=True, disabled=not live)
    if live:
        st.caption(f"Each update adds one simulated minute, every {REFRESH_SECONDS} seconds.")
        if st.button("Start over"):
            st.session_state.pop("simulation", None)

state = st.session_state
if live and "simulation" not in state:
    with st.spinner("Simulating three hours of posts…"):
        start_simulation(state)


@st.fragment(run_every=REFRESH_SECONDS if (live and running) else None)
def dashboard():
    if live:
        if running:
            step_simulation(state)
        features, forecast, insights = state.features, state.forecast, state.insights
    else:
        try:
            features, forecast, insights = load_pipeline_files()
        except FileNotFoundError:
            st.info("No pipeline files yet. Run `python app/run_offline.py`, or follow the Redis steps in the README.")
            return

    latest = features["timestamp"].max()
    last_hour = features[features["timestamp"] > latest - pd.Timedelta(hours=1)]
    rising = insights.sort_values("change", ascending=False).iloc[0]
    quality = accuracy(forecast)
    alerts = insights[insights["is_anomaly"].astype(str) == "True"]

    columns = st.columns(4)
    columns[0].metric("Top hashtag now", insights.iloc[0]["hashtag"])
    columns[1].metric("Expected to grow most", rising["hashtag"], f"{rising['change']:+.0%}")
    columns[2].metric("Posts in the last hour", f"{int(last_hour['posts'].sum()):,}")
    columns[3].metric(
        "Forecast error", f"±{quality['model_error']:.1f} posts",
        help=f"Average miss per minute over the last {HORIZON} minutes, which the model hadn't "
             f"seen. Guessing 'no change' would miss by {quality['naive_error']:.1f}.",
    )

    for alert in alerts.itertuples():
        text = (f"**{alert.hashtag}** is running at {alert.posts_now:.0f} posts a minute. "
                f"The model expected about {alert.posts_expected:.0f}.")
        if alert.anomaly == "Spike":
            st.warning(f"Spike: {text}", icon="⬆️")
        else:
            st.warning(f"Drop: {text}", icon="⬇️")

    left, right = st.columns([2, 1], gap="large")
    with left:
        # Alphabetical, so the list doesn't reorder while someone is choosing.
        hashtag = st.selectbox("Hashtag", sorted(insights["hashtag"]), key="hashtag")
        st.plotly_chart(forecast_chart(features, forecast, hashtag), key="forecast")
    with right:
        st.subheader("Trend score")
        st.plotly_chart(score_chart(insights), key="scores", config={"displayModeBar": False})
        st.caption("Combines volume, engagement rate, shares, velocity and watch time, from 0 to 1.")

    st.subheader("All hashtags")
    st.dataframe(
        insights[["rank", "hashtag", "trend_score", "posts_now", "posts_forecast", "change", "direction"]],
        hide_index=True,
        column_config={
            "rank": "Rank", "hashtag": "Hashtag", "direction": "Next 15 minutes",
            "trend_score": st.column_config.NumberColumn("Trend score", format="%.2f"),
            "posts_now": st.column_config.NumberColumn("Posts/min now", format="%.1f"),
            "posts_forecast": st.column_config.NumberColumn("Posts/min forecast", format="%.1f"),
            "change": st.column_config.NumberColumn("Change", format="percent"),
        },
    )

    if live and state.simulation.latest_posts:
        st.subheader("Latest posts")
        st.dataframe(
            pd.DataFrame(state.simulation.latest_posts)[
                ["hashtag", "caption", "user_type", "country", "media_type", "likes", "shares"]
            ],
            hide_index=True,
        )


dashboard()

with st.expander("How this works"):
    st.markdown(f"""
1. A **producer** generates posts. In the full pipeline they go through **Redis Streams**.
2. A **consumer** counts them per hashtag in {WINDOW_SECONDS}-second windows.
3. **Feature engineering** turns the counts into engagement measures and a trend score.
4. One **Prophet** model per hashtag forecasts posts for the next {HORIZON} minutes.
5. Forecasts are checked against minutes the model hadn't seen. Two or more recent
   minutes outside the 95% range raise an alert.
""")
