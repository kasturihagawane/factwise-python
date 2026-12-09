"""HTTP-level tests through Django's test client against isolated temp storage."""

import json
import shutil
import tempfile
from pathlib import Path

from django.test import SimpleTestCase, override_settings


class ApiTestCase(SimpleTestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="planner_api_test_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        override = override_settings(PLANNER_DB_DIR=self.tmp / "db", PLANNER_OUT_DIR=self.tmp / "out")
        override.enable()
        self.addCleanup(override.disable)

    # tiny helpers
    def call(self, method, url, body=None):
        kwargs = {}
        if body is not None:
            kwargs = {"data": json.dumps(body) if not isinstance(body, str) else body,
                      "content_type": "application/json"}
        return getattr(self.client, method)(url, **kwargs)

    def post(self, url, body=None):
        return self.call("post", url, body)

    def new_user(self, name="alice", display="Alice"):
        r = self.post("/api/users/", {"name": name, "display_name": display})
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()["id"]

    def new_team(self, admin, name="Apollo"):
        r = self.post("/api/teams/", {"name": name, "description": "d", "admin": admin})
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()["id"]

    def new_board(self, team, name="Sprint 1"):
        r = self.post("/api/boards/", {"name": name, "description": "d", "team_id": team})
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()["id"]

    def new_task(self, board, user, title="T1"):
        r = self.post(f"/api/boards/{board}/tasks/", {"title": title, "description": "d", "user_id": user})
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()["id"]


class UserApiTests(ApiTestCase):
    def test_create_list_describe_update(self):
        uid = self.new_user("alice", "Alice")
        listed = self.client.get("/api/users/")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json()[0]["name"], "alice")
        self.assertEqual(listed.json()[0]["id"], uid)  # list returns the real id
        d = self.client.get(f"/api/users/{uid}/")
        self.assertEqual(d.status_code, 200)
        self.assertEqual(d.json()["description"], "Alice")
        self.assertEqual(d.json()["id"], uid)
        r = self.call("put", f"/api/users/{uid}/", {"user": {"display_name": "Alice B"}})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get(f"/api/users/{uid}/").json()["description"], "Alice B")

    def test_errors(self):
        self.new_user("alice")
        self.assertEqual(self.post("/api/users/", {"name": "alice", "display_name": "x"}).status_code, 409)
        self.assertEqual(self.post("/api/users/", {"name": "n" * 65, "display_name": "x"}).status_code, 400)
        self.assertEqual(self.post("/api/users/", {"name": "x"}).status_code, 400)
        self.assertEqual(self.post("/api/users/", "{bad json").status_code, 400)
        self.assertEqual(self.post("/api/users/", "[1]").status_code, 400)
        self.assertEqual(self.client.get("/api/users/ghost/").status_code, 404)
        self.assertEqual(self.client.get("/api/users/ghost/teams/").status_code, 404)
        r = self.call("put", "/api/users/ghost/", {"user": {"display_name": "x"}})
        self.assertEqual(r.status_code, 404)
        self.assertIn("error", r.json())

    def test_username_update_rejected(self):
        uid = self.new_user("alice")
        r = self.call("put", f"/api/users/{uid}/", {"user": {"name": "bob", "display_name": "x"}})
        self.assertEqual(r.status_code, 400)

    def test_user_teams(self):
        uid = self.new_user()
        self.new_team(uid, "T")
        r = self.client.get(f"/api/users/{uid}/teams/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual([t["name"] for t in r.json()], ["T"])

    def test_method_not_allowed_is_json(self):
        r = self.client.delete("/api/users/")
        self.assertEqual(r.status_code, 405)
        self.assertIn("error", r.json())
        self.assertIn("GET", r["Allow"])

    def test_unknown_route_is_404(self):
        self.assertEqual(self.client.get("/api/nothing/").status_code, 404)


class TeamApiTests(ApiTestCase):
    def test_team_lifecycle(self):
        a, b = self.new_user("a"), self.new_user("b")
        tid = self.new_team(a)
        self.assertEqual(self.client.get("/api/teams/").json()[0]["admin"], a)
        self.assertEqual(self.client.get("/api/teams/").json()[0]["id"], tid)
        self.assertEqual(self.client.get(f"/api/teams/{tid}/").json()["id"], tid)
        self.assertEqual(self.client.get(f"/api/teams/{tid}/").json()["name"], "Apollo")
        r = self.call("put", f"/api/teams/{tid}/", {"team": {"description": "new desc"}})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get(f"/api/teams/{tid}/").json()["description"], "new desc")
        self.assertEqual(self.post(f"/api/teams/{tid}/users/", {"users": [b]}).status_code, 200)
        ids = {m["id"] for m in self.client.get(f"/api/teams/{tid}/users/").json()}
        self.assertEqual(ids, {a, b})
        r = self.call("delete", f"/api/teams/{tid}/users/", {"users": [b]})
        self.assertEqual(r.status_code, 200)
        ids = {m["id"] for m in self.client.get(f"/api/teams/{tid}/users/").json()}
        self.assertEqual(ids, {a})

    def test_errors(self):
        a, b = self.new_user("a"), self.new_user("b")
        tid = self.new_team(a)
        self.assertEqual(self.post("/api/teams/", {"name": "Apollo", "description": "d", "admin": a}).status_code, 409)
        self.assertEqual(self.post("/api/teams/", {"name": "N", "description": "d", "admin": "ghost"}).status_code, 404)
        self.assertEqual(self.post("/api/teams/", {"name": "N", "description": "d" * 129, "admin": a}).status_code, 400)
        self.assertEqual(self.client.get("/api/teams/ghost/").status_code, 404)
        self.assertEqual(self.post(f"/api/teams/{tid}/users/", {"users": ["ghost"]}).status_code, 404)
        self.assertEqual(self.post(f"/api/teams/{tid}/users/", {"users": [f"u{i}" for i in range(51)]}).status_code, 400)
        self.assertEqual(self.call("delete", f"/api/teams/{tid}/users/", {"users": [a]}).status_code, 409)
        self.assertEqual(self.call("delete", f"/api/teams/{tid}/users/", {"users": [b]}).status_code, 400)
        self.assertEqual(self.client.get("/api/teams/ghost/users/").status_code, 404)


class BoardApiTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.alice, self.bob = self.new_user("alice", "Alice"), self.new_user("bob", "Bob")
        self.team = self.new_team(self.alice)
        self.post(f"/api/teams/{self.team}/users/", {"users": [self.bob]})

    def test_board_task_flow(self):
        board = self.new_board(self.team)
        listed = self.client.get(f"/api/teams/{self.team}/boards/").json()
        self.assertEqual(listed, [{"id": board, "name": "Sprint 1"}])
        task = self.new_task(board, self.bob)
        r = self.call("patch", f"/api/tasks/{task}/status/", {"status": "IN_PROGRESS"})
        self.assertEqual((r.status_code, r.json()["status"]), (200, "IN_PROGRESS"))
        # cannot close yet
        self.assertEqual(self.post(f"/api/boards/{board}/close/").status_code, 409)
        self.call("patch", f"/api/tasks/{task}/status/", {"status": "COMPLETE"})
        r = self.post(f"/api/boards/{board}/close/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "CLOSED")
        self.assertTrue(r.json()["end_time"])
        self.assertEqual(self.client.get(f"/api/teams/{self.team}/boards/").json(), [])
        # closed board rejects tasks
        r = self.post(f"/api/boards/{board}/tasks/", {"title": "late", "description": "d", "user_id": self.alice})
        self.assertEqual(r.status_code, 409)

    def test_export(self):
        board = self.new_board(self.team, "Export me")
        self.new_task(board, self.alice, "Write docs")
        r = self.client.get(f"/api/boards/{board}/export/")
        self.assertEqual(r.status_code, 200)
        name = r.json()["out_file"]
        self.assertNotIn("/", name)
        self.assertNotIn("\\", name)
        text = (self.tmp / "out" / name).read_text(encoding="utf-8")
        self.assertIn("Export me", text)
        self.assertIn("Write docs", text)
        self.assertEqual(self.client.get("/api/boards/ghost/export/").status_code, 404)

    def test_errors(self):
        board = self.new_board(self.team)
        self.new_task(board, self.alice, "T1")
        self.assertEqual(self.post("/api/boards/", {"name": "Sprint 1", "description": "d", "team_id": self.team}).status_code, 409)
        self.assertEqual(self.post("/api/boards/", {"name": "x", "description": "d", "team_id": "ghost"}).status_code, 404)
        self.assertEqual(self.post("/api/boards/", {"name": "n" * 65, "description": "d", "team_id": self.team}).status_code, 400)
        dup = self.post(f"/api/boards/{board}/tasks/", {"title": "T1", "description": "d", "user_id": self.bob})
        self.assertEqual(dup.status_code, 409)
        outsider = self.new_user("carol")
        r = self.post(f"/api/boards/{board}/tasks/", {"title": "T2", "description": "d", "user_id": outsider})
        self.assertEqual(r.status_code, 400)
        r = self.post(f"/api/boards/{board}/tasks/", {"title": "T2", "description": "d", "user_id": "ghost"})
        self.assertEqual(r.status_code, 404)
        self.assertEqual(self.post("/api/boards/ghost/tasks/", {"title": "T", "description": "d", "user_id": self.alice}).status_code, 404)
        task = self.new_task(board, self.alice, "T3")
        self.assertEqual(self.call("patch", f"/api/tasks/{task}/status/", {"status": "DONE"}).status_code, 400)
        self.assertEqual(self.call("patch", "/api/tasks/ghost/status/", {"status": "OPEN"}).status_code, 404)
        self.assertEqual(self.post("/api/boards/ghost/close/").status_code, 404)

    def test_board_id_in_body_cannot_override_url(self):
        b1, b2 = self.new_board(self.team, "b1"), self.new_board(self.team, "b2")
        r = self.post(f"/api/boards/{b1}/tasks/", {"board_id": b2, "title": "T", "description": "d", "user_id": self.alice})
        self.assertEqual(r.status_code, 201)
        # task landed on b1 (URL wins): closing b2 works, closing b1 does not
        self.assertEqual(self.post(f"/api/boards/{b2}/close/").status_code, 200)
        self.assertEqual(self.post(f"/api/boards/{b1}/close/").status_code, 409)

    def test_no_internal_paths_leak_in_errors(self):
        (self.tmp / "db" / "users.json").write_text("{ broken", encoding="utf-8")
        r = self.client.get("/api/users/")
        self.assertEqual(r.status_code, 500)
        body = r.content.decode()
        self.assertNotIn(str(self.tmp), body)


class ApiWorkflowTests(ApiTestCase):
    def test_full_http_workflow_and_persistence(self):
        from api import services

        alice, bob = self.new_user("alice", "Alice"), self.new_user("bob", "Bob")
        team = self.new_team(alice)
        self.post(f"/api/teams/{team}/users/", {"users": [bob]})
        self.assertEqual(len(self.client.get(f"/api/teams/{team}/users/").json()), 2)
        board = self.new_board(team)
        tasks = [self.new_task(board, alice, "A"), self.new_task(board, bob, "B")]
        for t in tasks:
            self.call("patch", f"/api/tasks/{t}/status/", {"status": "COMPLETE"})
        self.assertEqual(self.post(f"/api/boards/{board}/close/").status_code, 200)
        name = self.client.get(f"/api/boards/{board}/export/").json()["out_file"]

        services._build.cache_clear()  # simulate a server restart: all in-memory state dropped
        self.assertEqual(len(self.client.get("/api/users/").json()), 2)
        self.assertEqual(self.client.get(f"/api/teams/{team}/").json()["name"], "Apollo")
        self.assertEqual(len(self.client.get(f"/api/teams/{team}/users/").json()), 2)
        self.assertEqual(self.client.get(f"/api/teams/{team}/boards/").json(), [])  # closed
        self.assertTrue((self.tmp / "out" / name).is_file())
