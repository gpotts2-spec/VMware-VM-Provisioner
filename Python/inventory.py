"""Local JSON inventory of VM metadata. Does not modify VMware configuration."""

import json
import os
import tempfile
from pathlib import Path


class Inventory:
    """CRUD records keyed by hostname. Reloads the file for each operation."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def list(self) -> list[dict[str, str]]:
        if not self.path.exists():
            return []
        records = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(records, list):
            raise ValueError("Inventory must be a JSON array")
        for record in records:
            self._validate(record)
        return records

    def read(self, hostname: str) -> dict[str, str]:
        for record in self.list():
            if record["hostname"].casefold() == hostname.casefold():
                return record
        raise KeyError(hostname)

    def create(self, record: dict[str, str]) -> None:
        records = self.list()
        self._validate(record)
        if any(r["hostname"].casefold() == record["hostname"].casefold() for r in records):
            raise ValueError("Hostname already exists")
        records.append(record)
        self._save(records)

    def update(self, hostname: str, record: dict[str, str]) -> None:
        self._validate(record)
        records = self.list()
        index = self._index(records, hostname)
        if any(i != index and r["hostname"].casefold() == record["hostname"].casefold()
               for i, r in enumerate(records)):
            raise ValueError("Hostname already exists")
        records[index] = record
        self._save(records)

    def delete(self, hostname: str) -> None:
        records = self.list()
        del records[self._index(records, hostname)]
        self._save(records)

    @staticmethod
    def _index(records: list[dict[str, str]], hostname: str) -> int:
        for i, record in enumerate(records):
            if record["hostname"].casefold() == hostname.casefold():
                return i
        raise KeyError(hostname)

    @staticmethod
    def _validate(record: dict[str, str]) -> None:
        if not isinstance(record, dict) or set(record) != {"hostname", "ip", "mac"}:
            raise ValueError("Record must contain hostname, ip and mac")
        if any(not isinstance(value, str) or not value.strip() for value in record.values()):
            raise ValueError("Record fields must be nonempty strings")

    def _save(self, records: list[dict[str, str]]) -> None:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent,
                                         delete=False) as temporary:
            name = temporary.name
            try:
                json.dump(records, temporary, indent=2)
                temporary.write("\n")
            except BaseException:
                temporary.close()
                os.unlink(name)
                raise
        try:
            os.replace(name, self.path)
        finally:
            if os.path.exists(name):
                os.unlink(name)
