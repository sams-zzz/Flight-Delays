"""Generate a small FAKE dataset with exactly the same columns as the Kaggle
"2015 Flight Delays and Cancellations" files.

Used by the tests and to try the whole pipeline locally in seconds, without
downloading the real 5.8 million rows. Never used on real data.

    python -m flights.sample --out ./local_storage/source --rows 20000
"""
from __future__ import annotations

import argparse
import gzip
import io
from pathlib import Path

import numpy as np
import pandas as pd

FLIGHT_COLUMNS = [
    "YEAR", "MONTH", "DAY", "DAY_OF_WEEK", "AIRLINE", "FLIGHT_NUMBER", "TAIL_NUMBER",
    "ORIGIN_AIRPORT", "DESTINATION_AIRPORT", "SCHEDULED_DEPARTURE", "DEPARTURE_TIME",
    "DEPARTURE_DELAY", "TAXI_OUT", "WHEELS_OFF", "SCHEDULED_TIME", "ELAPSED_TIME",
    "AIR_TIME", "DISTANCE", "WHEELS_ON", "TAXI_IN", "SCHEDULED_ARRIVAL", "ARRIVAL_TIME",
    "ARRIVAL_DELAY", "DIVERTED", "CANCELLED", "CANCELLATION_REASON", "AIR_SYSTEM_DELAY",
    "SECURITY_DELAY", "AIRLINE_DELAY", "LATE_AIRCRAFT_DELAY", "WEATHER_DELAY",
]

AIRLINES = pd.DataFrame(
    {
        "IATA_CODE": ["UA", "AA", "US", "F9", "B6", "OO", "AS", "NK", "WN", "DL", "EV", "HA", "MQ", "VX"],
        "AIRLINE": [
            "United Air Lines Inc.", "American Airlines Inc.", "US Airways Inc.", "Frontier Airlines Inc.",
            "JetBlue Airways", "Skywest Airlines Inc.", "Alaska Airlines Inc.", "Spirit Air Lines",
            "Southwest Airlines Co.", "Delta Air Lines Inc.", "Atlantic Southeast Airlines",
            "Hawaiian Airlines Inc.", "American Eagle Airlines Inc.", "Virgin America",
        ],
    }
)

AIRPORTS = pd.DataFrame(
    [
        ("ATL", "Hartsfield-Jackson Atlanta International Airport", "Atlanta", "GA", 33.64, -84.43),
        ("ORD", "Chicago O'Hare International Airport", "Chicago", "IL", 41.98, -87.91),
        ("DFW", "Dallas/Fort Worth International Airport", "Dallas-Fort Worth", "TX", 32.90, -97.04),
        ("DEN", "Denver International Airport", "Denver", "CO", 39.86, -104.67),
        ("LAX", "Los Angeles International Airport", "Los Angeles", "CA", 33.94, -118.41),
        ("SFO", "San Francisco International Airport", "San Francisco", "CA", 37.62, -122.37),
        ("PHX", "Phoenix Sky Harbor International Airport", "Phoenix", "AZ", 33.43, -112.01),
        ("IAH", "George Bush Intercontinental Airport", "Houston", "TX", 29.98, -95.34),
        ("LAS", "McCarran International Airport", "Las Vegas", "NV", 36.08, -115.15),
        ("MSP", "Minneapolis-Saint Paul International Airport", "Minneapolis", "MN", 44.88, -93.22),
        ("SEA", "Seattle-Tacoma International Airport", "Seattle", "WA", 47.45, -122.31),
        ("JFK", "John F. Kennedy International Airport", "New York", "NY", 40.64, -73.78),
        ("BOS", "Boston Logan International Airport", "Boston", "MA", 42.36, -71.01),
        ("MCO", "Orlando International Airport", "Orlando", "FL", 28.43, -81.31),
        ("DTW", "Detroit Metropolitan Airport", "Detroit", "MI", 42.21, -83.35),
    ],
    columns=["IATA_CODE", "AIRPORT", "CITY", "STATE", "LATITUDE", "LONGITUDE"],
)
AIRPORTS.insert(4, "COUNTRY", "USA")


def make_month(year: int, month: int, rows: int, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed + month)
    days_in_month = pd.Period(f"{year}-{month:02d}").days_in_month
    day = rng.integers(1, days_in_month + 1, rows)
    dates = pd.to_datetime({"year": year, "month": month, "day": day})
    airline = rng.choice(AIRLINES["IATA_CODE"], rows)
    origin = rng.choice(AIRPORTS["IATA_CODE"], rows)
    dest = rng.choice(AIRPORTS["IATA_CODE"], rows)
    hour = rng.integers(5, 24, rows)
    sched_dep = hour * 100 + rng.integers(0, 60, rows)
    distance = rng.integers(150, 2600, rows).astype(float)

    # Delay risk grows in the evening, in winter/summer and for some airlines,
    # so the model has a real (fake) pattern to learn.
    risk = 0.08 + 0.012 * (hour - 5) + np.isin(month, [1, 6, 7, 12]) * 0.05
    risk += np.isin(airline, ["NK", "F9", "B6"]) * 0.10
    delayed = rng.random(rows) < risk
    arrival_delay = np.where(delayed, rng.gamma(2.0, 25.0, rows) + 15, rng.normal(-5, 8, rows)).round()
    departure_delay = (arrival_delay + rng.normal(3, 5, rows)).round()

    cancelled = (rng.random(rows) < 0.015).astype(int)
    diverted = ((rng.random(rows) < 0.003) & (cancelled == 0)).astype(int)
    reason = np.where(cancelled == 1, rng.choice(["A", "B", "C", "D"], rows, p=[0.3, 0.5, 0.18, 0.02]), None)
    arrival_delay = np.where((cancelled == 1) | (diverted == 1), np.nan, arrival_delay)

    causes = {}
    for col in ["AIR_SYSTEM_DELAY", "SECURITY_DELAY", "AIRLINE_DELAY", "LATE_AIRCRAFT_DELAY", "WEATHER_DELAY"]:
        causes[col] = np.where(arrival_delay >= 15, (arrival_delay * rng.dirichlet(np.ones(5), rows)[:, 0]).round(), np.nan)

    df = pd.DataFrame(
        {
            "YEAR": year, "MONTH": month, "DAY": day, "DAY_OF_WEEK": dates.dt.dayofweek + 1,
            "AIRLINE": airline, "FLIGHT_NUMBER": rng.integers(1, 7000, rows),
            "TAIL_NUMBER": [f"N{n}" for n in rng.integers(100, 999, rows)],
            "ORIGIN_AIRPORT": origin, "DESTINATION_AIRPORT": dest,
            "SCHEDULED_DEPARTURE": sched_dep, "DEPARTURE_TIME": np.nan,
            "DEPARTURE_DELAY": np.where(cancelled == 1, np.nan, departure_delay),
            "TAXI_OUT": np.nan, "WHEELS_OFF": np.nan, "SCHEDULED_TIME": (distance / 8).round(),
            "ELAPSED_TIME": np.nan, "AIR_TIME": np.nan, "DISTANCE": distance, "WHEELS_ON": np.nan,
            "TAXI_IN": np.nan, "SCHEDULED_ARRIVAL": np.nan, "ARRIVAL_TIME": np.nan,
            "ARRIVAL_DELAY": arrival_delay, "DIVERTED": diverted, "CANCELLED": cancelled,
            "CANCELLATION_REASON": reason, **causes,
        }
    )
    if month == 10:  # mimic the real dataset: October uses numeric airport IDs for part of the rows
        mask = rng.random(rows) < 0.8
        df.loc[mask, "ORIGIN_AIRPORT"] = rng.integers(10000, 15000, mask.sum()).astype(str)
    return df[FLIGHT_COLUMNS]


def to_csv_gz(df: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb") as gz:
        gz.write(df.to_csv(index=False).encode())
    return buf.getvalue()


def write_sample_source(out_dir: str | Path, rows: int = 20000, months: range = range(1, 13)) -> None:
    """Write source/flights/flights_2015_MM.csv.gz and source/reference/*.csv."""
    out = Path(out_dir)
    (out / "flights").mkdir(parents=True, exist_ok=True)
    (out / "reference").mkdir(parents=True, exist_ok=True)
    AIRLINES.to_csv(out / "reference" / "airlines.csv", index=False)
    AIRPORTS.to_csv(out / "reference" / "airports.csv", index=False)
    for m in months:
        (out / "flights" / f"flights_2015_{m:02d}.csv.gz").write_bytes(to_csv_gz(make_month(2015, m, rows)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default="./local_storage/source")
    parser.add_argument("--rows", type=int, default=20000, help="flights per month")
    args = parser.parse_args()
    write_sample_source(args.out, args.rows)
    print(f"Fake sample written to {args.out} (12 months x {args.rows} flights)")
