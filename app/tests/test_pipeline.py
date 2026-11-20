"""End-to-end test: the whole pipeline on a local folder instead of Azure."""
from flights import config, loader, model, pipeline


def test_full_run(storage):
    # Nothing loaded yet: the job only writes an empty status
    assert pipeline.run(storage) == 0
    assert storage.read_json(config.GOLD, "status.json")["months_loaded"] == []

    # A second run with nothing new stops immediately
    assert pipeline.run(storage) == 0

    # The user loads January + October from the dashboard
    states = {r["month"]: r["state"] for r in loader.month_status(storage)}
    assert states == {"2015-01": "not loaded", "2015-02": "not loaded", "2015-10": "not loaded"}
    loader.load_months(storage, ["flights_2015_01.csv.gz", "flights_2015_10.csv.gz"])
    assert loader.month_status(storage)[0]["state"] == "waiting for the pipeline"

    assert pipeline.run(storage) == 0

    status = storage.read_json(config.GOLD, "status.json")
    assert status["months_loaded"] == ["2015-01", "2015-10"]
    assert status["errors"] == []
    assert status["model"]["status"] == "trained"
    assert 0.5 < status["model"]["roc_auc"] <= 1.0
    assert storage.list(config.LANDING) == []
    assert "flights_2015_01.csv.gz" in storage.list(config.ARCHIVE)

    for table in ["monthly", "airlines", "airports", "hourly", "weekday_month", "delay_causes", "cancellations"]:
        assert not storage.read_parquet(config.GOLD, f"tables/{table}.parquet").empty

    # The saved model can be reloaded and used for one flight
    trained = model.from_bytes(storage.read_bytes(config.GOLD, "model/model.joblib"))
    p = model.predict_delay_probability(
        trained,
        {"AIRLINE": "NK", "ORIGIN_AIRPORT": "ORD", "DESTINATION_AIRPORT": "LAX",
         "MONTH": 1, "DAY_OF_WEEK": 5, "DEP_HOUR": 19, "DISTANCE": 1744},
    )
    assert 0.0 <= p <= 1.0


def test_bad_file_is_rejected_not_fatal(storage):
    storage.write_bytes(config.LANDING, "random.txt", b"hello")
    loader.load_months(storage, ["flights_2015_02.csv.gz"])
    assert pipeline.run(storage) == 1  # the job reports the error...
    status = storage.read_json(config.GOLD, "status.json")
    assert status["months_loaded"] == ["2015-02"]  # ...but the good file is processed
    assert "rejected/random.txt" in storage.list(config.ARCHIVE)


def test_job_waits_for_reference_tables(storage):
    storage.delete(config.SOURCE, "reference/airports.csv")
    assert pipeline.run(storage) == 0
    assert storage.list(config.GOLD) == []


def test_model_can_be_disabled(storage, monkeypatch):
    monkeypatch.setattr(config, "TRAIN_MODEL", False)
    loader.load_months(storage, ["flights_2015_01.csv.gz"])
    pipeline.run(storage)
    assert storage.read_json(config.GOLD, "status.json")["model"]["status"] == "disabled"
    assert not storage.exists(config.GOLD, "model/model.joblib")
