"""Silver -> Gold: the small tables the dashboard reads.

Each function takes the cleaned flights (all loaded months together) and
returns one small DataFrame. Delay rates are computed only on flights that
actually arrived (IS_DELAYED not empty); cancellation rates on all flights.
"""
from __future__ import annotations

import pandas as pd

from flights.clean import CAUSE_COLUMNS

CANCELLATION_REASONS = {
    "A": "Airline / carrier",
    "B": "Weather",
    "C": "National air system",
    "D": "Security",
}

CAUSE_LABELS = {
    "AIR_SYSTEM_DELAY": "Air system",
    "SECURITY_DELAY": "Security",
    "AIRLINE_DELAY": "Airline",
    "LATE_AIRCRAFT_DELAY": "Late aircraft",
    "WEATHER_DELAY": "Weather",
}

DAY_NAMES = {1: "Mon", 2: "Tue", 3: "Wed", 4: "Thu", 5: "Fri", 6: "Sat", 7: "Sun"}


def _rates(grouped) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "flights": grouped.size().astype("int64"),
            "delay_rate": grouped["IS_DELAYED"].mean().astype("float64"),
            "avg_arrival_delay_min": grouped["ARRIVAL_DELAY"].mean().astype("float64"),
            "cancel_rate": grouped["CANCELLED"].mean().astype("float64"),
        }
    )


def monthly(df: pd.DataFrame) -> pd.DataFrame:
    out = _rates(df.groupby("MONTH", observed=True)).reset_index()
    return out.sort_values("MONTH")


def by_airline(df: pd.DataFrame, airlines: pd.DataFrame) -> pd.DataFrame:
    out = _rates(df.groupby("AIRLINE", observed=True)).reset_index()
    names = airlines.rename(columns={"IATA_CODE": "AIRLINE", "AIRLINE": "AIRLINE_NAME"})
    out = out.merge(names, on="AIRLINE", how="left")
    out["AIRLINE_NAME"] = out["AIRLINE_NAME"].fillna(out["AIRLINE"])
    return out.sort_values("delay_rate", ascending=False)


def by_airport(df: pd.DataFrame, airports: pd.DataFrame, top_n: int = 100) -> pd.DataFrame:
    out = _rates(df.groupby("ORIGIN_AIRPORT", observed=True)).reset_index()
    out = out.rename(columns={"ORIGIN_AIRPORT": "IATA_CODE"})
    out = out.merge(airports, on="IATA_CODE", how="left").dropna(subset=["LATITUDE", "LONGITUDE"])
    return out.sort_values("flights", ascending=False).head(top_n)


def by_hour(df: pd.DataFrame) -> pd.DataFrame:
    return _rates(df.groupby("DEP_HOUR", observed=True)).reset_index().sort_values("DEP_HOUR")


def by_weekday_month(df: pd.DataFrame) -> pd.DataFrame:
    out = _rates(df.groupby(["MONTH", "DAY_OF_WEEK"], observed=True)).reset_index()
    out["DAY_NAME"] = out["DAY_OF_WEEK"].map(DAY_NAMES)
    return out


def delay_causes(df: pd.DataFrame) -> pd.DataFrame:
    sums = df.groupby("AIRLINE", observed=True)[CAUSE_COLUMNS].sum().reset_index()
    long = sums.melt(id_vars="AIRLINE", var_name="CAUSE", value_name="minutes")
    long["CAUSE"] = long["CAUSE"].map(CAUSE_LABELS)
    long["AIRLINE"] = long["AIRLINE"].astype(str)
    return long


def cancellations(df: pd.DataFrame) -> pd.DataFrame:
    cancelled = df[df["CANCELLED"] == 1]
    out = cancelled["CANCELLATION_REASON"].astype(str).value_counts().rename_axis("CODE").reset_index(name="flights")
    out["REASON"] = out["CODE"].map(CANCELLATION_REASONS).fillna("Unknown")
    return out


def build_gold(df: pd.DataFrame, airlines: pd.DataFrame, airports: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Return {table_name: DataFrame}. Each table is saved as gold/<name>.parquet."""
    return {
        "monthly": monthly(df),
        "airlines": by_airline(df, airlines),
        "airports": by_airport(df, airports),
        "hourly": by_hour(df),
        "weekday_month": by_weekday_month(df),
        "delay_causes": delay_causes(df),
        "cancellations": cancellations(df),
    }
