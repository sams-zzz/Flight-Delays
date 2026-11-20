import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flights import config  # noqa: E402
from flights.sample import write_sample_source  # noqa: E402
from flights.storage import LocalStorage  # noqa: E402


@pytest.fixture
def storage(tmp_path, monkeypatch):
    """A local storage with the fake source data for 3 months (Jan, Feb, Oct)."""
    root = tmp_path / "storage"
    write_sample_source(root / config.SOURCE, rows=4000, months=[1, 2, 10])
    # Like the real airports.csv: one airport without coordinates
    airports_csv = root / config.SOURCE / "reference" / "airports.csv"
    with airports_csv.open("a") as f:
        f.write("ECP,Northwest Florida Beaches International Airport,Panama City,FL,USA,,\n")
    monkeypatch.setattr(config, "STORAGE_MODE", "local")
    monkeypatch.setattr(config, "LOCAL_STORAGE_ROOT", str(root))
    return LocalStorage(str(root))
