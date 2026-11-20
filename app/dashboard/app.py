"""Streamlit dashboard: reads the gold tables produced by the pipeline.

Run locally:  streamlit run dashboard/app.py   (from the app/ folder)
"""
from __future__ import annotations

import hmac
import math
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import pydeck as pdk
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flights import config, loader, model  # noqa: E402
from flights.aggregate import DAY_NAMES  # noqa: E402
from flights.storage import get_storage  # noqa: E402

st.set_page_config(page_title="US Flight Delays 2015", page_icon="✈️", layout="wide")


# ---------------------------------------------------------------- data access
@st.cache_resource
def storage():
    return get_storage()


@st.cache_data(ttl=60, show_spinner=False)
def gold_table(name: str) -> pd.DataFrame | None:
    path = f"tables/{name}.parquet"
    return storage().read_parquet(config.GOLD, path) if storage().exists(config.GOLD, path) else None


@st.cache_data(ttl=60, show_spinner=False)
def reference(name: str) -> pd.DataFrame | None:
    path = f"reference/{name}.parquet"
    return storage().read_parquet(config.GOLD, path) if storage().exists(config.GOLD, path) else None


@st.cache_data(ttl=30, show_spinner=False)
def pipeline_status() -> dict:
    return storage().read_json(config.GOLD, "status.json") if storage().exists(config.GOLD, "status.json") else {}


@st.cache_resource(ttl=300, show_spinner=False)
def delay_model():
    path = "model/model.joblib"
    return model.from_bytes(storage().read_bytes(config.GOLD, path)) if storage().exists(config.GOLD, path) else None


def pct(x: float) -> str:
    return f"{x:.1%}"


def no_data_message() -> None:
    st.info("No data yet. Open the **Data & pipeline** page, load one or more months, "
            "then come back once the pipeline has run.")


def haversine_miles(lat1, lon1, lat2, lon2) -> float:
    r = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


# ---------------------------------------------------------------- pages
def page_overview() -> None:
    st.title("✈️ US flight delays, 2015")
    st.caption("Which airlines, airports and times of day carry the highest delay risk?")
    status, monthly = pipeline_status(), gold_table("monthly")
    if monthly is None or not status.get("months_loaded"):
        no_data_message()
        return

    overall = status.get("overall", {})
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Months loaded", len(status["months_loaded"]))
    c2.metric("Flights analysed", f"{status['rows_total']:,}")
    c3.metric("Delayed (15+ min late)", pct(overall.get("delay_rate", 0)))
    c4.metric("Cancelled", pct(overall.get("cancel_rate", 0)))

    st.subheader("Delay and cancellation rate by month")
    long = monthly.melt(id_vars="MONTH", value_vars=["delay_rate", "cancel_rate"], var_name="metric", value_name="rate")
    long["metric"] = long["metric"].map({"delay_rate": "Delayed", "cancel_rate": "Cancelled"})
    chart = (
        alt.Chart(long)
        .mark_line(point=True)
        .encode(
            x=alt.X("MONTH:O", title="Month"),
            y=alt.Y("rate:Q", title="Share of flights", axis=alt.Axis(format="%")),
            color=alt.Color("metric:N", title=None),
            tooltip=["MONTH", "metric", alt.Tooltip("rate:Q", format=".1%")],
        )
    )
    st.altair_chart(chart, use_container_width=True)

    missing = sorted(set(range(1, 13)) - set(monthly["MONTH"].astype(int)))
    if missing:
        st.caption(f"Months not in the data yet: {', '.join(map(str, missing))}. "
                   "Note: in the real dataset, October uses numeric airport IDs, so most October rows are "
                   "removed during cleaning (see the Data & pipeline page).")


def page_airlines() -> None:
    st.title("Airlines")
    airlines = gold_table("airlines")
    if airlines is None:
        no_data_message()
        return

    st.subheader("Share of flights arriving 15+ minutes late")
    chart = (
        alt.Chart(airlines)
        .mark_bar()
        .encode(
            x=alt.X("delay_rate:Q", title="Delayed flights", axis=alt.Axis(format="%")),
            y=alt.Y("AIRLINE_NAME:N", sort="-x", title=None, axis=alt.Axis(labelLimit=250)),
            tooltip=["AIRLINE_NAME", alt.Tooltip("flights:Q", format=","),
                     alt.Tooltip("delay_rate:Q", format=".1%"), alt.Tooltip("cancel_rate:Q", format=".1%"),
                     alt.Tooltip("avg_arrival_delay_min:Q", format=".1f")],
        )
    )
    st.altair_chart(chart, use_container_width=True)

    causes = gold_table("delay_causes")
    if causes is not None:
        st.subheader("What causes the delays (total minutes by cause)")
        chart = (
            alt.Chart(causes)
            .mark_bar()
            .encode(
                x=alt.X("sum(minutes):Q", title="Delay minutes", stack="normalize", axis=alt.Axis(format="%")),
                y=alt.Y("AIRLINE:N", title="Airline code"),
                color=alt.Color("CAUSE:N", title="Cause"),
                tooltip=["AIRLINE", "CAUSE", alt.Tooltip("minutes:Q", format=",.0f")],
            )
        )
        st.altair_chart(chart, use_container_width=True)

    table = airlines[["AIRLINE_NAME", "flights", "delay_rate", "cancel_rate", "avg_arrival_delay_min"]]
    st.dataframe(
        table.rename(columns={"AIRLINE_NAME": "Airline", "flights": "Flights", "delay_rate": "Delayed",
                              "cancel_rate": "Cancelled", "avg_arrival_delay_min": "Avg arrival delay (min)"}),
        hide_index=True, use_container_width=True,
        column_config={"Delayed": st.column_config.NumberColumn(format="%.3f"),
                       "Cancelled": st.column_config.NumberColumn(format="%.3f"),
                       "Avg arrival delay (min)": st.column_config.NumberColumn(format="%.1f")},
    )


def page_airports() -> None:
    st.title("Airports")
    airports = gold_table("airports")
    if airports is None:
        no_data_message()
        return

    st.caption("Circle size = number of departures. Colour = delay rate (green low, red high). Busiest 100 airports.")
    df = airports.copy()
    lo, hi = df["delay_rate"].min(), df["delay_rate"].max()
    scaled = ((df["delay_rate"] - lo) / (hi - lo)).fillna(0.5) if hi > lo else pd.Series(0.5, index=df.index)
    df["color"] = [[int(255 * s), int(180 * (1 - s)), 64, 200] for s in scaled]
    df["radius"] = 15000 + 60000 * (df["flights"] / df["flights"].max())
    df["delay_pct"] = (df["delay_rate"] * 100).round(1)
    # pydeck with a Carto basemap: no Mapbox token or account needed
    layer = pdk.Layer(
        "ScatterplotLayer", data=df, get_position=["LONGITUDE", "LATITUDE"],
        get_radius="radius", get_fill_color="color", pickable=True,
    )
    st.pydeck_chart(pdk.Deck(
        layers=[layer], map_provider="carto", map_style="light",
        initial_view_state=pdk.ViewState(latitude=38, longitude=-97, zoom=3.2),
        tooltip={"text": "{IATA_CODE} – {CITY}\n{flights} departures\n{delay_pct}% delayed"},
    ))

    st.subheader("Busiest airports")
    st.dataframe(
        df[["IATA_CODE", "AIRPORT", "CITY", "STATE", "flights", "delay_rate", "cancel_rate"]].rename(
            columns={"IATA_CODE": "Code", "AIRPORT": "Airport", "CITY": "City", "STATE": "State",
                     "flights": "Departures", "delay_rate": "Delayed", "cancel_rate": "Cancelled"}),
        hide_index=True, use_container_width=True,
        column_config={"Delayed": st.column_config.NumberColumn(format="%.3f"),
                       "Cancelled": st.column_config.NumberColumn(format="%.3f")},
    )


def page_patterns() -> None:
    st.title("When are delays most likely?")
    hourly, heat, cancels = gold_table("hourly"), gold_table("weekday_month"), gold_table("cancellations")
    if hourly is None:
        no_data_message()
        return

    st.subheader("Delay rate by scheduled departure hour")
    st.altair_chart(
        alt.Chart(hourly).mark_bar().encode(
            x=alt.X("DEP_HOUR:O", title="Scheduled departure hour"),
            y=alt.Y("delay_rate:Q", title="Delayed flights", axis=alt.Axis(format="%")),
            tooltip=["DEP_HOUR", alt.Tooltip("flights:Q", format=","), alt.Tooltip("delay_rate:Q", format=".1%")],
        ),
        use_container_width=True,
    )

    if heat is not None:
        st.subheader("Delay rate by month and day of week")
        st.altair_chart(
            alt.Chart(heat).mark_rect().encode(
                x=alt.X("MONTH:O", title="Month"),
                y=alt.Y("DAY_NAME:N", title=None, sort=list(DAY_NAMES.values())),
                color=alt.Color("delay_rate:Q", title="Delayed", scale=alt.Scale(scheme="orangered"),
                                legend=alt.Legend(format="%")),
                tooltip=["MONTH", "DAY_NAME", alt.Tooltip("delay_rate:Q", format=".1%")],
            ),
            use_container_width=True,
        )

    if cancels is not None and not cancels.empty:
        st.subheader("Why flights were cancelled")
        st.altair_chart(
            alt.Chart(cancels).mark_bar().encode(
                x=alt.X("flights:Q", title="Cancelled flights"),
                y=alt.Y("REASON:N", sort="-x", title=None),
                tooltip=["REASON", alt.Tooltip("flights:Q", format=",")],
            ),
            use_container_width=True,
        )


def page_predict() -> None:
    st.title("Will my flight be late?")
    trained, airlines, airports = delay_model(), reference("airlines"), reference("airports")
    metrics = pipeline_status().get("model", {})
    if trained is None or airlines is None or airports is None:
        st.info("The model is not trained yet. Load at least one month on the **Data & pipeline** page.")
        return

    # A few airports in the real airports.csv have no coordinates: skip them
    airports = airports.dropna(subset=["LATITUDE", "LONGITUDE"])
    airline_names = dict(zip(airlines["IATA_CODE"], airlines["AIRLINE"]))
    airport_labels = {r.IATA_CODE: f"{r.IATA_CODE} – {r.CITY}" for r in airports.itertuples()}
    codes = sorted(airport_labels)

    c1, c2 = st.columns(2)
    airline = c1.selectbox("Airline", sorted(airline_names), format_func=lambda c: airline_names[c])
    month = c2.selectbox("Month", range(1, 13), format_func=lambda m: pd.Timestamp(2015, m, 1).strftime("%B"))
    origin = c1.selectbox("From", codes, index=codes.index("ORD") if "ORD" in codes else 0,
                          format_func=airport_labels.get)
    dest = c2.selectbox("To", codes, index=codes.index("LAX") if "LAX" in codes else 1,
                        format_func=airport_labels.get)
    day = c1.selectbox("Day of week", list(DAY_NAMES), format_func=DAY_NAMES.get, index=4)
    hour = c2.slider("Scheduled departure hour", 0, 23, 18)

    a = airports.set_index("IATA_CODE")
    distance = haversine_miles(a.at[origin, "LATITUDE"], a.at[origin, "LONGITUDE"],
                               a.at[dest, "LATITUDE"], a.at[dest, "LONGITUDE"])
    flight = {"AIRLINE": airline, "ORIGIN_AIRPORT": origin, "DESTINATION_AIRPORT": dest,
              "MONTH": month, "DAY_OF_WEEK": day, "DEP_HOUR": hour, "DISTANCE": round(distance)}
    proba = model.predict_delay_probability(trained, flight)
    base = metrics.get("base_delay_rate", 0)

    st.metric("Probability of arriving 15+ min late", pct(proba),
              delta=f"{(proba - base) * 100:+.1f} pts vs average flight", delta_color="inverse")
    st.caption(f"Distance ≈ {distance:,.0f} miles. Model: gradient boosting trained on "
               f"{metrics.get('rows_train', 0):,} flights, ROC AUC {metrics.get('roc_auc', 'n/a')} "
               f"(0.5 = random guess, 1 = perfect). Uses only information known before departure.")


def page_data() -> None:
    st.title("Data & pipeline")
    if config.ADMIN_PASSWORD:
        typed = st.text_input("Admin password", type="password")
        if not hmac.compare_digest(typed, config.ADMIN_PASSWORD):
            st.caption("This page changes the data, so it is protected. The password is stored in Azure Key Vault.")
            return

    st.write(f"Environment: **{config.ENVIRONMENT}** · pipeline schedule: **{config.PIPELINE_SCHEDULE}**")
    months = loader.month_status(storage())
    if not months:
        st.warning("No monthly file found in the `source` container. Upload the data first (see README, step 6).")
        return

    st.subheader("1. Load months")
    st.dataframe(pd.DataFrame(months), hide_index=True, use_container_width=True)
    choices = [m["file"] for m in months if m["state"] == "not loaded"]
    selected = st.multiselect("Months to load", choices)
    if st.button("Load selected months", type="primary", disabled=not selected):
        loader.load_months(storage(), selected)
        st.success(f"{len(selected)} file(s) copied to `landing`. The pipeline picks them up at its next run "
                   f"({config.PIPELINE_SCHEDULE}). Refresh this page in a few minutes.")
        st.cache_data.clear()

    st.subheader("2. Last pipeline run")
    status = pipeline_status()
    if not status:
        st.write("The pipeline has not run yet.")
        return
    st.write(f"Last run: **{status.get('last_run', '?')}** · months loaded: **{len(status.get('months_loaded', []))}** "
             f"· flights: **{status.get('rows_total', 0):,}**")
    for err in status.get("errors", []):
        st.error(err)
    if status.get("quality"):
        st.write("Data quality per month (rows removed during cleaning):")
        st.dataframe(pd.DataFrame(status["quality"]), hide_index=True, use_container_width=True)
    if status.get("model"):
        st.write("Model:")
        st.json(status["model"])
    if st.button("Refresh"):
        st.cache_data.clear()
        st.rerun()


PAGES = {
    "Overview": page_overview,
    "Airlines": page_airlines,
    "Airports": page_airports,
    "Delay patterns": page_patterns,
    "Will my flight be late?": page_predict,
    "Data & pipeline": page_data,
}

choice = st.sidebar.radio("Page", list(PAGES))
st.sidebar.caption(f"Environment: {config.ENVIRONMENT}")
PAGES[choice]()
