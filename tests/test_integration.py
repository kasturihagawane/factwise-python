"""End-to-end workflow at the implementation level, including a simulated restart."""

import json

from tests.base import PlannerTestCase


class WorkflowTests(PlannerTestCase):
    def test_full_workflow_and_persistence_after_restart(self):
        # 1-2. two users, team with an admin
        alice = self.make_user("alice", "Alice")
        bob = self.make_user("bob", "Bob")
        team = self.make_team(alice, "Apollo", "Moon project")
        # 3-4. add second user, list members
        self.teams.add_users_to_team(json.dumps({"id": team, "users": [bob]}))
        members = json.loads(self.teams.list_team_users(json.dumps({"id": team})))
        self.assertEqual({m["name"] for m in members}, {"alice", "bob"})
        # 5-6. board + tasks for valid members
        board = self.make_board(self.team_name_free(team), "Sprint 1", "First sprint")
        t1 = self.make_task(board, alice, "Design", "Design it")
        t2 = self.make_task(board, bob, "Build", "Build it")
        # 7-8. progress and complete everything
        for tid in (t1, t2):
            self.boards.update_task_status(json.dumps({"id": tid, "status": "IN_PROGRESS"}))
            self.boards.update_task_status(json.dumps({"id": tid, "status": "COMPLETE"}))
        # 9. close
        self.boards.close_board(json.dumps({"id": board}))
        # 10. export
        out = json.loads(self.boards.export_board(json.dumps({"id": board})))["out_file"]
        report = (self.out_dir / out).read_text(encoding="utf-8")
        self.assertIn("CLOSED", report)
        self.assertIn("100% Complete", report)

        # 11. "restart": brand new storage + implementation objects on the same dirs
        self.build()
        # 12. everything is still there
        self.assertEqual(len(json.loads(self.users.list_users())), 2)
        self.assertEqual(json.loads(self.teams.list_teams())[0]["name"], "Apollo")
        self.assertEqual(
            {m["name"] for m in json.loads(self.teams.list_team_users(json.dumps({"id": team})))},
            {"alice", "bob"},
        )
        self.assertEqual(json.loads(self.boards.list_boards(json.dumps({"id": team}))), [])  # closed
        self.assertEqual(self.storage.read_collection("boards")[board]["status"], "CLOSED")
        tasks = [t for t in self.storage.read_collection("tasks").values() if t["board_id"] == board]
        self.assertEqual({t["status"] for t in tasks}, {"COMPLETE"})
        self.assertEqual(len(json.loads(self.users.get_user_teams(json.dumps({"id": bob})))), 1)
        self.assertTrue((self.out_dir / out).is_file())

    @staticmethod
    def team_name_free(team_id):
        return team_id
