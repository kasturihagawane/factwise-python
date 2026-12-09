import json
import threading

from implementations import JsonStorage
from implementations.exceptions import StorageError
from tests.base import PlannerTestCase


class StorageTests(PlannerTestCase):
    def test_files_created_inside_db_dir_only(self):
        names = {p.name for p in self.db_dir.iterdir()}
        self.assertEqual(names, {"users.json", "teams.json", "boards.json", "tasks.json"})

    def test_missing_file_recreated(self):
        (self.db_dir / "users.json").unlink()
        self.build()
        self.assertEqual(json.loads(self.users.list_users()), [])

    def test_no_temp_files_left_behind(self):
        self.make_user()
        self.assertEqual([p for p in self.db_dir.iterdir() if p.suffix == ".tmp"], [])

    def test_corrupted_file_raises_storage_error_and_is_not_overwritten(self):
        (self.db_dir / "users.json").write_text("{ broken", encoding="utf-8")
        with self.assertRaises(StorageError):
            self.users.list_users()
        with self.assertRaises(StorageError):
            self.make_user()
        self.assertEqual((self.db_dir / "users.json").read_text(encoding="utf-8"), "{ broken")

    def test_wrong_top_level_type_raises_storage_error(self):
        (self.db_dir / "teams.json").write_text("[]", encoding="utf-8")
        with self.assertRaises(StorageError):
            self.teams.list_teams()

    def test_empty_file_treated_as_empty(self):
        (self.db_dir / "users.json").write_text("", encoding="utf-8")
        self.assertEqual(json.loads(self.users.list_users()), [])

    def test_unknown_collection(self):
        with self.assertRaises(StorageError):
            self.storage.read_collection("nope")

    def test_concurrent_creates_do_not_lose_or_corrupt_data(self):
        errors = []

        def worker(i):
            try:
                # separate instance on the same dir: shares the per-path lock
                UserImplLocal = type(self.users)(JsonStorage(self.db_dir))
                UserImplLocal.create_user(json.dumps({"name": f"u{i}", "display_name": "x"}))
            except Exception as exc:  # pragma: no cover
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(25)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(json.loads(self.users.list_users())), 25)

    def test_concurrent_duplicate_username_only_one_wins(self):
        results = []

        def worker():
            try:
                self.users.create_user(json.dumps({"name": "same", "display_name": "x"}))
                results.append("ok")
            except Exception:
                results.append("err")

        threads = [threading.Thread(target=worker) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(results.count("ok"), 1)
