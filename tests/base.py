"""Shared fixtures: every test gets its own temporary db/ and out/ directories."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from implementations import JsonStorage, ProjectBoardImpl, TeamImpl, UserImpl


class PlannerTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="planner_test_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.db_dir = self.tmp / "db"
        self.out_dir = self.tmp / "out"
        self.build()

    def build(self):
        """(Re)create the implementation objects on the same directories."""
        self.storage = JsonStorage(self.db_dir)
        self.users = UserImpl(self.storage)
        self.teams = TeamImpl(self.storage)
        self.boards = ProjectBoardImpl(self.storage, self.out_dir)

    # helpers returning ids ---------------------------------------------------
    def make_user(self, name="alice", display="Alice A"):
        return json.loads(
            self.users.create_user(json.dumps({"name": name, "display_name": display}))
        )["id"]

    def make_team(self, admin, name="team-x", description="Team X"):
        return json.loads(
            self.teams.create_team(
                json.dumps({"name": name, "description": description, "admin": admin})
            )
        )["id"]

    def make_board(self, team_id, name="Sprint 1", description="First sprint"):
        return json.loads(
            self.boards.create_board(
                json.dumps({"name": name, "description": description, "team_id": team_id})
            )
        )["id"]

    def make_task(self, board_id, user_id, title="Task 1", description="Do it"):
        return json.loads(
            self.boards.add_task(
                json.dumps(
                    {
                        "board_id": board_id,
                        "title": title,
                        "description": description,
                        "user_id": user_id,
                    }
                )
            )
        )["id"]
