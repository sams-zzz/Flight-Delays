"""The batch job. On Azure it runs on a schedule (Container Apps Job).

What one run does:
1. Look at the "landing" container.
2. For every new monthly file: clean it, save it to silver as Parquet,
   then move the raw file to "archive".
3. If anything new arrived (or gold is empty): rebuild the gold tables,
   retrain the model and write a status file for the dashboard.

If nothing new arrived, the run stops after a few seconds (cheap).
Run it with:  python -m flights.pipeline
"""
from __future__ import annotations

import io
import sys
import time
from datetime import datetime, timezone

import pandas as pd

from flights import aggregate, clean, config, model
from flights.storage import Storage, get_storage

STATUS_FILE = "status.json"


def log(message: str) -> None:
    print(f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S} | {message}", flush=True)


REFERENCE_FILES = ["reference/airlines.csv", "reference/airports.csv"]


def reference_available(storage: Storage) -> bool:
    return all(storage.exists(config.SOURCE, f) for f in REFERENCE_FILES)


def load_reference(storage: Storage) -> tuple[pd.DataFrame, pd.DataFrame]:
    airlines = pd.read_csv(io.BytesIO(storage.read_bytes(config.SOURCE, "reference/airlines.csv")))
    airports = pd.read_csv(io.BytesIO(storage.read_bytes(config.SOURCE, "reference/airports.csv")))
    return airlines, airports


def process_landing_file(storage: Storage, name: str, airports: pd.DataFrame) -> dict:
    month_key = clean.parse_month_key(name)
    if month_key is None:
        storage.move(config.LANDING, name, config.ARCHIVE, f"rejected/{name}")
        raise ValueError(f"unexpected file name '{name}' (expected flights_YYYY_MM.csv.gz) -> archive/rejected/")

    started = time.time()
    raw = clean.read_raw_csv(storage.read_bytes(config.LANDING, name))
    silver, report = clean.clean_month(raw, airports)
    report.update({"month": month_key, "source_file": name, "seconds": round(time.time() - started, 1)})

    storage.write_parquet(config.SILVER, f"flights/{month_key}.parquet", silver)
    storage.write_json(config.SILVER, f"quality/{month_key}.json", report)
    storage.move(config.LANDING, name, config.ARCHIVE, name)
    return report


def load_silver(storage: Storage) -> tuple[pd.DataFrame, list[str]]:
    files = [n for n in storage.list(config.SILVER, "flights/") if n.endswith(".parquet")]
    months = [n.removeprefix("flights/").removesuffix(".parquet") for n in files]
    if not files:
        return pd.DataFrame(), []
    df = pd.concat([storage.read_parquet(config.SILVER, f) for f in files], ignore_index=True)
    for col in ["AIRLINE", "ORIGIN_AIRPORT", "DESTINATION_AIRPORT", "CANCELLATION_REASON"]:
        df[col] = df[col].astype("category")
    return df, months


def rebuild_gold(storage: Storage, airlines: pd.DataFrame, airports: pd.DataFrame) -> dict:
    df, months = load_silver(storage)
    status: dict = {"months_loaded": months, "rows_total": int(len(df))}
    if df.empty:
        log("silver is empty: nothing to aggregate yet")
        return status

    status["overall"] = {
        "delay_rate": round(float(df["IS_DELAYED"].mean()), 4),
        "cancel_rate": round(float(df["CANCELLED"].mean()), 4),
        "avg_arrival_delay_min": round(float(df["ARRIVAL_DELAY"].mean()), 2),
    }

    for table_name, table in aggregate.build_gold(df, airlines, airports).items():
        storage.write_parquet(config.GOLD, f"tables/{table_name}.parquet", table)
    storage.write_parquet(config.GOLD, "reference/airlines.parquet", airlines)
    storage.write_parquet(config.GOLD, "reference/airports.parquet", airports)
    log(f"gold tables rebuilt from {len(months)} month(s), {len(df):,} flights")

    if config.TRAIN_MODEL:
        trained, metrics = model.train(df, max_rows=config.MAX_TRAIN_ROWS)
        if trained is not None:
            storage.write_bytes(config.GOLD, "model/model.joblib", model.to_bytes(trained))
            log(f"model trained: ROC AUC = {metrics['roc_auc']}")
        else:
            log(f"model not trained: {metrics['reason']}")
        storage.write_json(config.GOLD, "model/metrics.json", metrics)
        status["model"] = metrics
    else:
        status["model"] = {"status": "disabled", "reason": "TRAIN_MODEL=false"}

    status["quality"] = [
        storage.read_json(config.SILVER, q) for q in storage.list(config.SILVER, "quality/") if q.endswith(".json")
    ]
    return status


def run(storage: Storage | None = None) -> int:
    storage = storage or get_storage()
    landing_files = storage.list(config.LANDING)
    gold_exists = storage.exists(config.GOLD, STATUS_FILE)

    if not landing_files and gold_exists:
        log("no new file in landing: nothing to do")
        return 0

    if not reference_available(storage):
        log("reference tables not uploaded yet (source/reference/*.csv): nothing to do")
        return 0

    log(f"{len(landing_files)} file(s) in landing: {landing_files}")
    airlines, airports = load_reference(storage)

    processed, errors = [], []
    for name in landing_files:
        try:
            report = process_landing_file(storage, name, airports)
            processed.append(report)
            log(
                f"{name}: {report['rows_in']:,} rows in -> {report['rows_out']:,} rows out "
                f"({report['dropped_unknown_airport']:,} with unknown airport codes)"
            )
        except Exception as exc:  # keep going with the other files
            errors.append(f"{name}: {exc}")
            log(f"ERROR {name}: {exc}")
            if storage.exists(config.LANDING, name):
                storage.move(config.LANDING, name, config.ARCHIVE, f"failed/{name}")

    status = rebuild_gold(storage, airlines, airports)
    status.update(
        {
            "last_run": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "environment": config.ENVIRONMENT,
            "processed_this_run": [p["month"] for p in processed],
            "errors": errors,
        }
    )
    storage.write_json(config.GOLD, STATUS_FILE, status)
    log("run finished" + (f" with {len(errors)} error(s)" if errors else ""))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(run())
