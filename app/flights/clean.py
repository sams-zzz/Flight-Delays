"""Bronze -> Silver: turn one raw monthly CSV into a clean, typed table.

Rules (each one is counted in the quality report):
1. Keep only the columns the project uses.
2. Drop rows with missing key fields (date, airline, airports, schedule).
3. Drop rows whose airport codes are not in airports.csv. In the real 2015
   dataset, October uses numeric airport IDs instead of 3-letter codes, so
   October is mostly removed by this rule. This is a known data-quality
   issue of the dataset and it is reported on the dashboard.
4. Missing delay-cause minutes mean "no delay of that type" -> 0.
5. IS_DELAYED = arrived 15+ minutes late. It is empty (NA) for cancelled
   or diverted flights, because they never arrived normally.
"""
from __future__ import annotations

import io
import re

import pandas as pd

from flights.config import DELAY_THRESHOLD_MINUTES

RAW_FILE_PATTERN = re.compile(r"^flights_(\d{4})_(\d{2})\.csv\.gz$")

CAUSE_COLUMNS = [
    "AIR_SYSTEM_DELAY",
    "SECURITY_DELAY",
    "AIRLINE_DELAY",
    "LATE_AIRCRAFT_DELAY",
    "WEATHER_DELAY",
]

RAW_COLUMNS = [
    "YEAR", "MONTH", "DAY", "DAY_OF_WEEK", "AIRLINE", "FLIGHT_NUMBER",
    "ORIGIN_AIRPORT", "DESTINATION_AIRPORT", "SCHEDULED_DEPARTURE",
    "DEPARTURE_DELAY", "DISTANCE", "ARRIVAL_DELAY", "DIVERTED", "CANCELLED",
    "CANCELLATION_REASON", *CAUSE_COLUMNS,
]

RAW_DTYPES = {
    "AIRLINE": "string",
    "ORIGIN_AIRPORT": "string",
    "DESTINATION_AIRPORT": "string",
    "CANCELLATION_REASON": "string",
}

KEY_COLUMNS = ["YEAR", "MONTH", "DAY", "AIRLINE", "ORIGIN_AIRPORT", "DESTINATION_AIRPORT", "SCHEDULED_DEPARTURE"]


def parse_month_key(file_name: str) -> str | None:
    """'flights_2015_01.csv.gz' -> '2015-01' (None if the name is not valid)."""
    match = RAW_FILE_PATTERN.match(file_name)
    return f"{match.group(1)}-{match.group(2)}" if match else None


def read_raw_csv(data: bytes) -> pd.DataFrame:
    return pd.read_csv(
        io.BytesIO(data),
        compression="gzip",
        usecols=RAW_COLUMNS,
        dtype=RAW_DTYPES,
        low_memory=False,
    )


def clean_month(raw: pd.DataFrame, airports: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    report = {"rows_in": int(len(raw))}

    df = raw.dropna(subset=KEY_COLUMNS).copy()
    report["dropped_missing_fields"] = report["rows_in"] - int(len(df))

    known = set(airports["IATA_CODE"].astype(str))
    valid_airports = df["ORIGIN_AIRPORT"].isin(known) & df["DESTINATION_AIRPORT"].isin(known)
    report["dropped_unknown_airport"] = int((~valid_airports).sum())
    df = df[valid_airports]

    df[CAUSE_COLUMNS] = df[CAUSE_COLUMNS].fillna(0)
    df["CANCELLED"] = df["CANCELLED"].fillna(0).astype("int8")
    df["DIVERTED"] = df["DIVERTED"].fillna(0).astype("int8")

    arrived = (df["CANCELLED"] == 0) & (df["DIVERTED"] == 0) & df["ARRIVAL_DELAY"].notna()
    df["IS_DELAYED"] = pd.Series(pd.NA, index=df.index, dtype="Int8")
    df.loc[arrived, "IS_DELAYED"] = (df.loc[arrived, "ARRIVAL_DELAY"] >= DELAY_THRESHOLD_MINUTES).astype("int8")

    out = pd.DataFrame(
        {
            "FLIGHT_DATE": pd.to_datetime(
                {"year": df["YEAR"], "month": df["MONTH"], "day": df["DAY"]}
            ),
            "MONTH": df["MONTH"].astype("int8"),
            "DAY_OF_WEEK": df["DAY_OF_WEEK"].astype("int8"),  # 1 = Monday ... 7 = Sunday
            "AIRLINE": df["AIRLINE"].astype("category"),
            "FLIGHT_NUMBER": df["FLIGHT_NUMBER"].astype("int32"),
            "ORIGIN_AIRPORT": df["ORIGIN_AIRPORT"].astype("category"),
            "DESTINATION_AIRPORT": df["DESTINATION_AIRPORT"].astype("category"),
            "DEP_HOUR": (df["SCHEDULED_DEPARTURE"].astype("int32") // 100 % 24).astype("int8"),
            "DISTANCE": df["DISTANCE"].astype("float32"),
            "DEPARTURE_DELAY": df["DEPARTURE_DELAY"].astype("float32"),
            "ARRIVAL_DELAY": df["ARRIVAL_DELAY"].astype("float32"),
            "CANCELLED": df["CANCELLED"],
            "DIVERTED": df["DIVERTED"],
            "CANCELLATION_REASON": df["CANCELLATION_REASON"].astype("category"),
            **{c: df[c].astype("float32") for c in CAUSE_COLUMNS},
            "IS_DELAYED": df["IS_DELAYED"],
        }
    ).reset_index(drop=True)

    report["rows_out"] = int(len(out))
    report["rows_cancelled"] = int(out["CANCELLED"].sum())
    return out, report
