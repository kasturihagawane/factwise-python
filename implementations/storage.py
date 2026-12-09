"""Local JSON file persistence layer for the Team Project Planner."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile
import threading
from typing import Any, Iterator
import uuid

from implementations.exceptions import StorageError

DEFAULT_DB_DIR = Path(__file__).resolve().parent.parent / "db"
COLLECTIONS = ("users", "teams", "boards", "tasks")

_LOCK_REGISTRY_GUARD = threading.Lock()
_PATH_LOCKS: dict[Path, threading.RLock] = {}


def _get_lock_for_path(db_path: Path) -> threading.RLock:
    """Return a re-entrant lock shared across all instances using the same db directory."""
    resolved = db_path.resolve()
    with _LOCK_REGISTRY_GUARD:
        lock = _PATH_LOCKS.get(resolved)
        if lock is None:
            lock = threading.RLock()
            _PATH_LOCKS[resolved] = lock
        return lock


class JsonStorage:
    """Thread-safe, atomic local JSON file storage inside a configured db directory."""

    def __init__(self, db_dir: str | Path | None = None) -> None:
        self.db_dir = Path(db_dir) if db_dir is not None else DEFAULT_DB_DIR
        self._lock = _get_lock_for_path(self.db_dir)
        self.ensure_storage()

    def ensure_storage(self) -> None:
        """Create the db directory and any missing collection files."""
        with self._lock:
            try:
                self.db_dir.mkdir(parents=True, exist_ok=True)
                for collection in COLLECTIONS:
                    file_path = self._collection_path(collection)
                    if not file_path.exists():
                        self._atomic_write_json(file_path, {})
            except OSError as exc:
                raise StorageError(f"Failed to initialize storage directory: {exc}") from exc

    def _collection_path(self, collection: str) -> Path:
        if collection not in COLLECTIONS:
            raise StorageError(f"Unknown storage collection: '{collection}'.")
        return self.db_dir / f"{collection}.json"

    @contextmanager
    def lock(self) -> Iterator[None]:
        """Acquire the storage lock for multi-step read-modify-write operations."""
        with self._lock:
            yield

    @staticmethod
    def generate_id() -> str:
        """Generate a unique string identifier."""
        return str(uuid.uuid4())

    def read_collection(self, collection: str) -> dict[str, dict[str, Any]]:
        """Read and return a collection dictionary keyed by record ID."""
        file_path = self._collection_path(collection)
        with self._lock:
            if not file_path.exists():
                self.ensure_storage()
                return {}
            try:
                raw = file_path.read_text(encoding="utf-8")
            except OSError as exc:
                raise StorageError(
                    f"Unable to read storage file '{file_path.name}': {exc}"
                ) from exc

            if not raw.strip():
                return {}

            try:
                data = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise StorageError(
                    f"Storage file '{file_path.name}' contains malformed JSON: {exc.msg}"
                ) from exc

            if not isinstance(data, dict):
                raise StorageError(
                    f"Storage file '{file_path.name}' must contain a JSON object."
                )
            return data

    def write_collection(
        self, collection: str, data: dict[str, dict[str, Any]]
    ) -> None:
        """Atomically persist a collection dictionary to disk."""
        if not isinstance(data, dict):
            raise StorageError(f"Collection '{collection}' data must be a dictionary.")
        file_path = self._collection_path(collection)
        with self._lock:
            self.db_dir.mkdir(parents=True, exist_ok=True)
            self._atomic_write_json(file_path, data)

    def _atomic_write_json(
        self, target_path: Path, data: dict[str, dict[str, Any]]
    ) -> None:
        """Write JSON to a temporary file in the same directory and atomically replace."""
        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=str(target_path.parent),
                prefix=f".{target_path.stem}_",
                suffix=".tmp",
                delete=False,
            ) as tmp_file:
                tmp_path = Path(tmp_file.name)
                json.dump(data, tmp_file, indent=2, ensure_ascii=False)
                tmp_file.write("\n")
                tmp_file.flush()
                os.fsync(tmp_file.fileno())
            os.replace(tmp_path, target_path)
        except OSError as exc:
            if tmp_path is not None and tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            raise StorageError(
                f"Failed to write storage file '{target_path.name}': {exc}"
            ) from exc

