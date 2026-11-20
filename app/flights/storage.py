"""A tiny storage layer with two interchangeable backends.

* LocalStorage: a folder on disk (one sub-folder per container). Used for
  local development and for the tests.
* BlobStorage: Azure Blob Storage. Used on Azure.

The rest of the code only calls the methods below, so it runs unchanged
on a laptop and in the cloud.
"""
from __future__ import annotations

import io
import json
from pathlib import Path

import pandas as pd

from flights import config


class Storage:
    def list(self, container: str, prefix: str = "") -> list[str]:
        raise NotImplementedError

    def read_bytes(self, container: str, name: str) -> bytes:
        raise NotImplementedError

    def write_bytes(self, container: str, name: str, data: bytes) -> None:
        raise NotImplementedError

    def delete(self, container: str, name: str) -> None:
        raise NotImplementedError

    def exists(self, container: str, name: str) -> bool:
        return name in self.list(container, name)

    # ---- helpers built on the primitives above -------------------------
    def copy(self, src_container: str, src_name: str, dst_container: str, dst_name: str) -> None:
        self.write_bytes(dst_container, dst_name, self.read_bytes(src_container, src_name))

    def move(self, src_container: str, src_name: str, dst_container: str, dst_name: str) -> None:
        self.copy(src_container, src_name, dst_container, dst_name)
        self.delete(src_container, src_name)

    def read_parquet(self, container: str, name: str, columns: list[str] | None = None) -> pd.DataFrame:
        return pd.read_parquet(io.BytesIO(self.read_bytes(container, name)), columns=columns)

    def write_parquet(self, container: str, name: str, df: pd.DataFrame) -> None:
        buf = io.BytesIO()
        df.to_parquet(buf, index=False)
        self.write_bytes(container, name, buf.getvalue())

    def read_json(self, container: str, name: str) -> dict:
        return json.loads(self.read_bytes(container, name))

    def write_json(self, container: str, name: str, obj: dict) -> None:
        self.write_bytes(container, name, json.dumps(obj, indent=2, default=str).encode())


class LocalStorage(Storage):
    def __init__(self, root: str):
        self.root = Path(root)

    def _path(self, container: str, name: str) -> Path:
        return self.root / container / name

    def list(self, container: str, prefix: str = "") -> list[str]:
        base = self.root / container
        if not base.exists():
            return []
        names = [p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file()]
        return sorted(n for n in names if n.startswith(prefix))

    def read_bytes(self, container: str, name: str) -> bytes:
        return self._path(container, name).read_bytes()

    def write_bytes(self, container: str, name: str, data: bytes) -> None:
        path = self._path(container, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def delete(self, container: str, name: str) -> None:
        self._path(container, name).unlink(missing_ok=True)

    def exists(self, container: str, name: str) -> bool:
        return self._path(container, name).is_file()


class BlobStorage(Storage):
    def __init__(self, connection_string: str):
        from azure.storage.blob import BlobServiceClient

        if not connection_string:
            raise RuntimeError("AZURE_STORAGE_CONNECTION_STRING is empty")
        self.client = BlobServiceClient.from_connection_string(connection_string)

    def list(self, container: str, prefix: str = "") -> list[str]:
        cc = self.client.get_container_client(container)
        return sorted(b.name for b in cc.list_blobs(name_starts_with=prefix or None))

    def read_bytes(self, container: str, name: str) -> bytes:
        return self.client.get_blob_client(container, name).download_blob().readall()

    def write_bytes(self, container: str, name: str, data: bytes) -> None:
        self.client.get_blob_client(container, name).upload_blob(data, overwrite=True)

    def delete(self, container: str, name: str) -> None:
        self.client.get_blob_client(container, name).delete_blob()

    def exists(self, container: str, name: str) -> bool:
        return self.client.get_blob_client(container, name).exists()


def get_storage() -> Storage:
    if config.STORAGE_MODE == "azure":
        return BlobStorage(config.AZURE_STORAGE_CONNECTION_STRING)
    return LocalStorage(config.LOCAL_STORAGE_ROOT)
