"""Download the Kaggle dataset and split it into one file per month.

Run once, on your laptop, from the repository root:

    pip install -r app/requirements-dev.txt
    python scripts/prepare_data.py

Output (in ./data/source/, ignored by Git):
    flights/flights_2015_01.csv.gz ... flights_2015_12.csv.gz   (raw rows, all 31 columns)
    reference/airlines.csv, reference/airports.csv

The big CSV is read in chunks of 500,000 rows, so this works on a normal
laptop. Then upload the folder to Azure with scripts/upload_source.sh.
"""
from __future__ import annotations

import gzip
import shutil
from pathlib import Path

import pandas as pd

OUT = Path("data/source")
CHUNK_ROWS = 500_000


def main() -> None:
    import kagglehub

    print("Downloading usdot/flight-delays from Kaggle (about 200 MB zipped, cached after the first time)...")
    path = Path(kagglehub.dataset_download("usdot/flight-delays"))
    print(f"Dataset files in: {path}")

    (OUT / "flights").mkdir(parents=True, exist_ok=True)
    (OUT / "reference").mkdir(parents=True, exist_ok=True)
    shutil.copy(path / "airlines.csv", OUT / "reference" / "airlines.csv")
    shutil.copy(path / "airports.csv", OUT / "reference" / "airports.csv")

    handles: dict[int, gzip.GzipFile] = {}
    counts: dict[int, int] = {}
    try:
        # Airport columns are read as text: October uses numeric codes.
        reader = pd.read_csv(
            path / "flights.csv",
            chunksize=CHUNK_ROWS,
            dtype={"ORIGIN_AIRPORT": str, "DESTINATION_AIRPORT": str, "TAIL_NUMBER": str},
            low_memory=False,
        )
        for i, chunk in enumerate(reader, start=1):
            for month, part in chunk.groupby("MONTH"):
                month = int(month)
                if month not in handles:
                    target = OUT / "flights" / f"flights_2015_{month:02d}.csv.gz"
                    handles[month] = gzip.open(target, "wt", newline="")
                    part.to_csv(handles[month], index=False)
                else:
                    part.to_csv(handles[month], index=False, header=False)
                counts[month] = counts.get(month, 0) + len(part)
            print(f"  chunk {i}: {i * CHUNK_ROWS:,} rows read")
    finally:
        for handle in handles.values():
            handle.close()

    print("\nRows per month:")
    for month in sorted(counts):
        print(f"  2015-{month:02d}: {counts[month]:,}")
    print(f"Total: {sum(counts.values()):,} flights -> {OUT.resolve()}")


if __name__ == "__main__":
    main()
