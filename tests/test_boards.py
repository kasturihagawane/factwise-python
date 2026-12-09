import json
import re

from implementations.exceptions import ConflictError, NotFoundError, ValidationError
from tests.base import PlannerTestCase


class BoardTests(PlannerTestCase):
    def setUp(self):
        super().setUp()
        self.alice = self.make_user("alice", "Alice")
        self.bob = self.make_user("bob", "Bob")
        self.outsider = self.make_user("carol", "Carol")
        self.team = self.make_team(self.alice)
        self.teams.add_users_to_team(json.dumps({"id": self.team, "users": [self.bob]}))

    def set_status(self, task_id, status):
        return self.boards.update_task_status(json.dumps({"id": task_id, "status": status}))

    # boards -----------------------------------------------------------------
    def test_create_board(self):
        bid = self.make_board(self.team)
        self.assertTrue(bid)
        stored = self.storage.read_collection("boards")[bid]
        self.assertEqual(stored["status"], "OPEN")
        self.assertIsNone(stored["end_time"])
        self.assertTrue(stored["creation_time"])

    def test_create_board_respects_supplied_creation_time(self):
        bid = json.loads(self.boards.create_board(json.dumps(
            {"name": "B", "description": "d", "team_id": self.team, "creation_time": "2026-01-02T03:04:05Z"})))["id"]
        self.assertEqual(self.storage.read_collection("boards")[bid]["creation_time"], "2026-01-02T03:04:05Z")

    def test_invalid_creation_time(self):
        with self.assertRaises(ValidationError):
            self.boards.create_board(json.dumps(
                {"name": "B", "description": "d", "team_id": self.team, "creation_time": "yesterday"}))

    def test_board_requires_valid_team(self):
        with self.assertRaises(NotFoundError):
            self.make_board("ghost-team")

    def test_board_name_unique_per_team_only(self):
        self.make_board(self.team, "Sprint")
        with self.assertRaises(ConflictError):
            self.make_board(self.team, "Sprint")
        other_team = self.make_team(self.bob, "other")
        self.make_board(other_team, "Sprint")  # same name, different team: fine

    def test_board_length_limits(self):
        self.make_board(self.team, "n" * 64, "d" * 128)
        with self.assertRaises(ValidationError):
            self.make_board(self.team, "n" * 65)
        with self.assertRaises(ValidationError):
            self.make_board(self.team, "ok", "d" * 129)

    def test_list_boards_only_open(self):
        b1 = self.make_board(self.team, "open one")
        b2 = self.make_board(self.team, "to close")
        self.boards.close_board(json.dumps({"id": b2}))
        listed = json.loads(self.boards.list_boards(json.dumps({"id": self.team})))
        self.assertEqual(listed, [{"id": b1, "name": "open one"}])  # board ids already included
        with self.assertRaises(NotFoundError):
            self.boards.list_boards(json.dumps({"id": "ghost"}))

    # close ------------------------------------------------------------------
    def test_close_board_records_end_time(self):
        bid = self.make_board(self.team)
        res = json.loads(self.boards.close_board(json.dumps({"id": bid})))
        stored = self.storage.read_collection("boards")[bid]
        self.assertEqual(stored["status"], "CLOSED")
        self.assertRegex(stored["end_time"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(res["end_time"], stored["end_time"])

    def test_close_board_with_incomplete_tasks_rejected(self):
        bid = self.make_board(self.team)
        tid = self.make_task(bid, self.alice)
        with self.assertRaises(ConflictError):
            self.boards.close_board(json.dumps({"id": bid}))
        self.set_status(tid, "IN_PROGRESS")
        with self.assertRaises(ConflictError):
            self.boards.close_board(json.dumps({"id": bid}))
        self.assertEqual(self.storage.read_collection("boards")[bid]["status"], "OPEN")
        self.set_status(tid, "COMPLETE")
        self.boards.close_board(json.dumps({"id": bid}))

    def test_closed_board_cannot_be_closed_again_or_changed(self):
        bid = self.make_board(self.team)
        tid = self.make_task(bid, self.alice)
        self.set_status(tid, "COMPLETE")
        self.boards.close_board(json.dumps({"id": bid}))
        end = self.storage.read_collection("boards")[bid]["end_time"]
        with self.assertRaises(ConflictError):
            self.boards.close_board(json.dumps({"id": bid}))
        with self.assertRaises(ConflictError):  # no reopening via task status
            self.set_status(tid, "OPEN")
        board = self.storage.read_collection("boards")[bid]
        self.assertEqual((board["status"], board["end_time"]), ("CLOSED", end))

    def test_close_unknown_board(self):
        with self.assertRaises(NotFoundError):
            self.boards.close_board(json.dumps({"id": "ghost"}))

    def test_close_board_without_tasks(self):
        bid = self.make_board(self.team)
        self.boards.close_board(json.dumps({"id": bid}))

    # tasks ------------------------------------------------------------------
    def test_add_task(self):
        bid = self.make_board(self.team)
        tid = self.make_task(bid, self.bob)
        task = self.storage.read_collection("tasks")[tid]
        self.assertEqual((task["board_id"], task["user_id"], task["status"]), (bid, self.bob, "OPEN"))

    def test_task_title_unique_per_board_only(self):
        b1, b2 = self.make_board(self.team, "b1"), self.make_board(self.team, "b2")
        self.make_task(b1, self.alice, "Same")
        with self.assertRaises(ConflictError):
            self.make_task(b1, self.bob, "Same")
        self.make_task(b2, self.alice, "Same")

    def test_task_length_limits(self):
        bid = self.make_board(self.team)
        self.make_task(bid, self.alice, "t" * 64, "d" * 128)
        with self.assertRaises(ValidationError):
            self.make_task(bid, self.alice, "t" * 65)
        with self.assertRaises(ValidationError):
            self.make_task(bid, self.alice, "ok", "d" * 129)

    def test_task_assignment_validation(self):
        bid = self.make_board(self.team)
        with self.assertRaises(NotFoundError):
            self.make_task(bid, "ghost-user")
        with self.assertRaises(ValidationError):  # real user, not on the team
            self.make_task(bid, self.outsider)
        with self.assertRaises(NotFoundError):
            self.make_task("ghost-board", self.alice)

    def test_removed_member_cannot_receive_tasks(self):
        bid = self.make_board(self.team)
        self.teams.remove_users_from_team(json.dumps({"id": self.team, "users": [self.bob]}))
        with self.assertRaises(ValidationError):
            self.make_task(bid, self.bob)

    def test_cannot_add_task_to_closed_board(self):
        bid = self.make_board(self.team)
        self.boards.close_board(json.dumps({"id": bid}))
        with self.assertRaises(ConflictError):
            self.make_task(bid, self.alice)

    def test_update_task_status(self):
        bid = self.make_board(self.team)
        tid = self.make_task(bid, self.alice)
        for status in ("IN_PROGRESS", "COMPLETE", "OPEN"):
            self.set_status(tid, status)
            self.assertEqual(self.storage.read_collection("tasks")[tid]["status"], status)

    def test_invalid_status_rejected(self):
        bid = self.make_board(self.team)
        tid = self.make_task(bid, self.alice)
        for bad in ("DONE", "open", "In_Progress", "", "COMPLETE "):
            with self.assertRaises(ValidationError, msg=repr(bad)):
                self.set_status(tid, bad)
        self.assertEqual(self.storage.read_collection("tasks")[tid]["status"], "OPEN")
        with self.assertRaises(ValidationError):
            self.boards.update_task_status(json.dumps({"id": tid}))

    def test_update_unknown_task(self):
        with self.assertRaises(NotFoundError):
            self.set_status("ghost", "OPEN")

    # export -----------------------------------------------------------------
    def test_export_board_report(self):
        bid = self.make_board(self.team, "Launch Board", "Ship v1")
        t1 = self.make_task(bid, self.alice, "Design", "Draw screens")
        self.make_task(bid, self.bob, "Build", "Write code")
        self.set_status(t1, "COMPLETE")
        res = json.loads(self.boards.export_board(json.dumps({"id": bid})))
        path = self.out_dir / res["out_file"]
        self.assertTrue(path.is_file())
        self.assertTrue(res["out_file"].endswith(".txt"))
        self.assertEqual(path.parent, self.out_dir)
        text = path.read_text(encoding="utf-8")
        for expected in ("Launch Board", "Ship v1", "team-x", "OPEN", "Design", "Build",
                         "Draw screens", "Alice", "Bob", "50% Complete", "Total: 2"):
            self.assertIn(expected, text)
        self.assertRegex(text, r"\[1\] Design \[COMPLETE\]")
        self.assertRegex(text, r"\[2\] Build \[OPEN\]")

    def test_export_closed_board_shows_end_time(self):
        bid = self.make_board(self.team)
        self.boards.close_board(json.dumps({"id": bid}))
        res = json.loads(self.boards.export_board(json.dumps({"id": bid})))
        text = (self.out_dir / res["out_file"]).read_text(encoding="utf-8")
        self.assertIn("CLOSED", text)
        end = self.storage.read_collection("boards")[bid]["end_time"]
        self.assertIn(end, text)
        self.assertIn("No tasks", text)

    def test_export_filename_is_safe(self):
        bid = self.make_board(self.team, "../../evil name/<>")
        res = json.loads(self.boards.export_board(json.dumps({"id": bid})))
        self.assertTrue(re.fullmatch(r"[A-Za-z0-9_\-]+\.txt", res["out_file"]), res["out_file"])
        self.assertTrue((self.out_dir / res["out_file"]).is_file())

    def test_export_unknown_board(self):
        with self.assertRaises(NotFoundError):
            self.boards.export_board(json.dumps({"id": "ghost"}))
