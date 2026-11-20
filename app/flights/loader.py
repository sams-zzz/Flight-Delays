"""Used by the dashboard's "Data" page: see which months exist and load them.

"Loading" a month = copying its raw file from the source container into the
landing container. The scheduled pipeline job then picks it up.
"""
from __future__ import annotations

from flights import config
from flights.clean import parse_month_key
from flights.storage import Storage


def month_status(storage: Storage) -> list[dict]:
    """One row per month available in source, with its current state."""
    loaded = {n.removeprefix("flights/").removesuffix(".parquet") for n in storage.list(config.SILVER, "flights/")}
    queued = {parse_month_key(n) for n in storage.list(config.LANDING)}
    rows = []
    for name in storage.list(config.SOURCE, "flights/"):
        file_name = name.removeprefix("flights/")
        month = parse_month_key(file_name)
        if month is None:
            continue
        if month in loaded:
            state = "loaded"
        elif month in queued:
            state = "waiting for the pipeline"
        else:
            state = "not loaded"
        rows.append({"month": month, "file": file_name, "state": state})
    return rows


def load_months(storage: Storage, file_names: list[str]) -> list[str]:
    """Copy the chosen raw files to landing. Returns the names copied."""
    for file_name in file_names:
        storage.copy(config.SOURCE, f"flights/{file_name}", config.LANDING, file_name)
    return file_names
