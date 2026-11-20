"""Test scripts/prepare_data.py on a fake 'Kaggle download' (no network)."""
import importlib.util
import sys
import types
from pathlib import Path

import pandas as pd

from flights import clean, config, pipeline
from flights.sample import AIRLINES, AIRPORTS, make_month
from flights.storage import LocalStorage

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "prepare_data.py"


def test_prepare_data_splits_by_month(tmp_path, monkeypatch):
    # A fake Kaggle folder: one big flights.csv with 3 months mixed together
    kaggle_dir = tmp_path / "kaggle"
    kaggle_dir.mkdir()
    flights = pd.concat([make_month(2015, m, 3000) for m in (1, 2, 3)]).sample(frac=1, random_state=0)
    flights.to_csv(kaggle_dir / "flights.csv", index=False)
    AIRLINES.to_csv(kaggle_dir / "airlines.csv", index=False)
    AIRPORTS.to_csv(kaggle_dir / "airports.csv", index=False)

    fake_kagglehub = types.SimpleNamespace(dataset_download=lambda name: str(kaggle_dir))
    monkeypatch.setitem(sys.modules, "kagglehub", fake_kagglehub)

    spec = importlib.util.spec_from_file_location("prepare_data", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "CHUNK_ROWS", 2000)  # force several chunks
    monkeypatch.chdir(tmp_path)
    module.main()

    out = tmp_path / "data" / "source"
    files = sorted(p.name for p in (out / "flights").iterdir())
    assert files == ["flights_2015_01.csv.gz", "flights_2015_02.csv.gz", "flights_2015_03.csv.gz"]
    for name in files:
        df = clean.read_raw_csv((out / "flights" / name).read_bytes())  # header written exactly once
        assert len(df) == 3000
        assert df["MONTH"].nunique() == 1

    # The output is directly usable by the pipeline
    storage = LocalStorage(str(tmp_path / "storage"))
    for p in out.rglob("*"):
        if p.is_file():
            storage.write_bytes(config.SOURCE, p.relative_to(out).as_posix(), p.read_bytes())
    storage.copy(config.SOURCE, "flights/flights_2015_03.csv.gz", config.LANDING, "flights_2015_03.csv.gz")
    assert pipeline.run(storage) == 0
    assert storage.read_json(config.GOLD, "status.json")["months_loaded"] == ["2015-03"]
