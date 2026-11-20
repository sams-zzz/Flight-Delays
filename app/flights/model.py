"""Delay prediction: will a flight arrive 15+ minutes late?

Only information known BEFORE departure is used as input (airline, airports,
month, day of week, scheduled hour, distance). Actual departure delay is
deliberately excluded: it would "leak" the answer, because a flight that
leaves late almost always arrives late.
"""
from __future__ import annotations

import io
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder

CATEGORICAL = ["AIRLINE", "ORIGIN_AIRPORT", "DESTINATION_AIRPORT"]
NUMERIC = ["MONTH", "DAY_OF_WEEK", "DEP_HOUR", "DISTANCE"]
FEATURES = CATEGORICAL + NUMERIC
MIN_TRAINING_ROWS = 1000


def _build_pipeline() -> Pipeline:
    encoder = OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1)
    pre = ColumnTransformer([("cat", encoder, CATEGORICAL), ("num", "passthrough", NUMERIC)])
    clf = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.1, random_state=42)
    return Pipeline([("pre", pre), ("clf", clf)])


def prepare_features(df: pd.DataFrame) -> pd.DataFrame:
    x = df[FEATURES].copy()
    for col in CATEGORICAL:
        x[col] = x[col].astype(str)
    for col in NUMERIC:
        x[col] = x[col].astype("float64")
    return x


def train(df: pd.DataFrame, max_rows: int = 300_000) -> tuple[Pipeline | None, dict]:
    data = df[df["IS_DELAYED"].notna()]
    if len(data) > max_rows:
        data = data.sample(max_rows, random_state=42)
    y = data["IS_DELAYED"].astype(int).to_numpy()

    if len(data) < MIN_TRAINING_ROWS or len(np.unique(y)) < 2:
        return None, {"status": "skipped", "reason": f"not enough data ({len(data)} rows)"}

    x = prepare_features(data)
    x_train, x_test, y_train, y_test = train_test_split(x, y, test_size=0.2, random_state=42, stratify=y)
    model = _build_pipeline().fit(x_train, y_train)
    proba = model.predict_proba(x_test)[:, 1]

    metrics = {
        "status": "trained",
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rows_train": int(len(x_train)),
        "rows_test": int(len(x_test)),
        "base_delay_rate": round(float(y.mean()), 4),
        "roc_auc": round(float(roc_auc_score(y_test, proba)), 4),
        "accuracy": round(float(accuracy_score(y_test, proba >= 0.5)), 4),
        "features": FEATURES,
    }
    return model, metrics


def to_bytes(model: Pipeline) -> bytes:
    buf = io.BytesIO()
    joblib.dump(model, buf)
    return buf.getvalue()


def from_bytes(data: bytes) -> Pipeline:
    return joblib.load(io.BytesIO(data))


def predict_delay_probability(model: Pipeline, flight: dict) -> float:
    x = prepare_features(pd.DataFrame([flight]))
    return float(model.predict_proba(x)[0, 1])
