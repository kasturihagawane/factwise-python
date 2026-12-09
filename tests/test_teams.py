import json

from implementations.exceptions import ConflictError, NotFoundError, ValidationError
from tests.base import PlannerTestCase


class TeamTests(PlannerTestCase):
    def setUp(self):
        super().setUp()
        self.admin = self.make_user("admin", "Admin")
        self.u1 = self.make_user("u1", "U1")
        self.u2 = self.make_user("u2", "U2")

    def members(self, team_id):
        return json.loads(self.teams.list_team_users(json.dumps({"id": team_id})))

    def test_create_team(self):
        tid = self.make_team(self.admin)
        self.assertTrue(tid)
        # admin is a member automatically
        self.assertEqual([m["id"] for m in self.members(tid)], [self.admin])

    def test_duplicate_team_name(self):
        self.make_team(self.admin, "dup")
        with self.assertRaises(ConflictError):
            self.make_team(self.u1, "dup")

    def test_length_limits(self):
        self.make_team(self.admin, "n" * 64, "d" * 128)
        with self.assertRaises(ValidationError):
            self.make_team(self.admin, "n" * 65)
        with self.assertRaises(ValidationError):
            self.make_team(self.admin, "other", "d" * 129)

    def test_invalid_admin(self):
        with self.assertRaises(NotFoundError):
            self.make_team("missing-user")
        with self.assertRaises(ValidationError):
            self.teams.create_team(json.dumps({"name": "x", "description": "y"}))

    def test_list_and_describe(self):
        tid = self.make_team(self.admin, "t", "desc")
        listed = json.loads(self.teams.list_teams())
        self.assertEqual(len(listed), 1)
        self.assertEqual(set(listed[0]), {"id", "name", "description", "creation_time", "admin"})
        d = json.loads(self.teams.describe_team(json.dumps({"id": tid})))
        self.assertEqual((d["name"], d["description"], d["admin"]), ("t", "desc", self.admin))
        with self.assertRaises(NotFoundError):
            self.teams.describe_team(json.dumps({"id": "nope"}))

    def test_update_team(self):
        tid = self.make_team(self.admin, "t")
        self.teams.update_team(json.dumps({"id": tid, "team": {"name": "t2", "description": "new", "admin": self.u1}}))
        d = json.loads(self.teams.describe_team(json.dumps({"id": tid})))
        self.assertEqual((d["name"], d["description"], d["admin"]), ("t2", "new", self.u1))
        # new admin automatically becomes a member
        self.assertIn(self.u1, [m["id"] for m in self.members(tid)])

    def test_update_team_partial_and_rules(self):
        t1 = self.make_team(self.admin, "t1", "d1")
        t2 = self.make_team(self.u1, "t2")
        self.teams.update_team(json.dumps({"id": t1, "team": {"description": "only desc"}}))
        d = json.loads(self.teams.describe_team(json.dumps({"id": t1})))
        self.assertEqual((d["name"], d["description"]), ("t1", "only desc"))
        # renaming to its own current name is fine, to another team's is not
        self.teams.update_team(json.dumps({"id": t1, "team": {"name": "t1"}}))
        with self.assertRaises(ConflictError):
            self.teams.update_team(json.dumps({"id": t1, "team": {"name": "t2"}}))
        with self.assertRaises(NotFoundError):
            self.teams.update_team(json.dumps({"id": t1, "team": {"admin": "ghost"}}))
        with self.assertRaises(ValidationError):
            self.teams.update_team(json.dumps({"id": t1, "team": {"name": "n" * 65}}))
        with self.assertRaises(ValidationError):
            self.teams.update_team(json.dumps({"id": t1, "team": {}}))
        with self.assertRaises(NotFoundError):
            self.teams.update_team(json.dumps({"id": "nope", "team": {"name": "z"}}))
        self.assertTrue(t2)

    def test_add_and_list_users(self):
        tid = self.make_team(self.admin)
        self.teams.add_users_to_team(json.dumps({"id": tid, "users": [self.u1, self.u2]}))
        ms = self.members(tid)
        self.assertEqual({m["id"] for m in ms}, {self.admin, self.u1, self.u2})
        self.assertEqual(set(ms[0]), {"id", "name", "display_name"})

    def test_add_rejections(self):
        tid = self.make_team(self.admin)
        with self.assertRaises(NotFoundError):
            self.teams.add_users_to_team(json.dumps({"id": tid, "users": ["ghost"]}))
        with self.assertRaises(NotFoundError):
            self.teams.add_users_to_team(json.dumps({"id": "nope", "users": [self.u1]}))
        self.teams.add_users_to_team(json.dumps({"id": tid, "users": [self.u1]}))
        with self.assertRaises(ConflictError):  # already a member
            self.teams.add_users_to_team(json.dumps({"id": tid, "users": [self.u1]}))
        with self.assertRaises(ValidationError):  # duplicate inside request
            self.teams.add_users_to_team(json.dumps({"id": tid, "users": [self.u2, self.u2]}))
        with self.assertRaises(ValidationError):
            self.teams.add_users_to_team(json.dumps({"id": tid, "users": []}))

    def test_failed_add_is_atomic(self):
        tid = self.make_team(self.admin)
        with self.assertRaises(NotFoundError):
            self.teams.add_users_to_team(json.dumps({"id": tid, "users": [self.u1, "ghost"]}))
        self.assertEqual([m["id"] for m in self.members(tid)], [self.admin])

    def test_max_50_users_per_operation(self):
        tid = self.make_team(self.admin)
        ids = [self.make_user(f"bulk{i}") for i in range(51)]
        with self.assertRaises(ValidationError):
            self.teams.add_users_to_team(json.dumps({"id": tid, "users": ids}))
        self.teams.add_users_to_team(json.dumps({"id": tid, "users": ids[:50]}))
        self.assertEqual(len(self.members(tid)), 51)
        with self.assertRaises(ValidationError):
            self.teams.remove_users_from_team(json.dumps({"id": tid, "users": ids}))
        self.teams.remove_users_from_team(json.dumps({"id": tid, "users": ids[:50]}))
        self.assertEqual(len(self.members(tid)), 1)

    def test_remove_users(self):
        tid = self.make_team(self.admin)
        self.teams.add_users_to_team(json.dumps({"id": tid, "users": [self.u1, self.u2]}))
        self.teams.remove_users_from_team(json.dumps({"id": tid, "users": [self.u1]}))
        self.assertEqual({m["id"] for m in self.members(tid)}, {self.admin, self.u2})
        # removed user no longer sees the team
        self.assertEqual(json.loads(self.users.get_user_teams(json.dumps({"id": self.u1}))), [])

    def test_remove_rejections(self):
        tid = self.make_team(self.admin)
        with self.assertRaises(ValidationError):  # not a member
            self.teams.remove_users_from_team(json.dumps({"id": tid, "users": [self.u1]}))
        with self.assertRaises(ConflictError):  # admin
            self.teams.remove_users_from_team(json.dumps({"id": tid, "users": [self.admin]}))
        with self.assertRaises(NotFoundError):
            self.teams.remove_users_from_team(json.dumps({"id": tid, "users": ["ghost"]}))
        with self.assertRaises(NotFoundError):
            self.teams.remove_users_from_team(json.dumps({"id": "nope", "users": [self.u1]}))

    def test_list_team_users_unknown_team(self):
        with self.assertRaises(NotFoundError):
            self.teams.list_team_users(json.dumps({"id": "nope"}))

    def test_admin_change_then_old_admin_removable(self):
        tid = self.make_team(self.admin)
        self.teams.update_team(json.dumps({"id": tid, "team": {"admin": self.u1}}))
        self.teams.remove_users_from_team(json.dumps({"id": tid, "users": [self.admin]}))
        self.assertEqual([m["id"] for m in self.members(tid)], [self.u1])

    def test_team_ids_in_list_describe_and_user_teams(self):
        t1, t2 = self.make_team(self.admin, "t1"), self.make_team(self.u1, "t2")
        listed = {t["name"]: t["id"] for t in json.loads(self.teams.list_teams())}
        self.assertEqual(listed, {"t1": t1, "t2": t2})
        self.assertEqual(json.loads(self.teams.describe_team(json.dumps({"id": t2})))["id"], t2)
        self.assertEqual([t["id"] for t in json.loads(self.users.get_user_teams(json.dumps({"id": self.admin})))], [t1])
