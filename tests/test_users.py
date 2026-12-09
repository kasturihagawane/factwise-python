import json

from implementations.exceptions import ConflictError, InvalidJSONError, NotFoundError, ValidationError
from tests.base import PlannerTestCase


class UserTests(PlannerTestCase):
    def test_create_user_returns_id(self):
        uid = self.make_user()
        self.assertTrue(uid)

    def test_ids_are_unique(self):
        self.assertNotEqual(self.make_user("a"), self.make_user("b"))

    def test_duplicate_username_rejected(self):
        self.make_user("alice")
        with self.assertRaises(ConflictError):
            self.make_user("alice", "Other")

    def test_username_length_limit(self):
        self.make_user("a" * 64)
        with self.assertRaises(ValidationError):
            self.make_user("a" * 65)

    def test_display_name_length_limit_on_create(self):
        self.make_user("ok", "d" * 64)
        with self.assertRaises(ValidationError):
            self.make_user("bad", "d" * 65)

    def test_missing_and_invalid_fields(self):
        for payload in ({"name": "x"}, {"display_name": "x"}, {"name": 5, "display_name": "x"},
                        {"name": "  ", "display_name": "x"}):
            with self.assertRaises(ValidationError):
                self.users.create_user(json.dumps(payload))
        with self.assertRaises(InvalidJSONError):
            self.users.create_user("not json")
        with self.assertRaises(ValidationError):
            self.users.create_user("[1, 2]")

    def test_list_users(self):
        self.assertEqual(json.loads(self.users.list_users()), [])
        self.make_user("a", "A")
        self.make_user("b", "B")
        result = json.loads(self.users.list_users())
        self.assertEqual({u["name"] for u in result}, {"a", "b"})
        self.assertEqual(set(result[0]), {"id", "name", "display_name", "creation_time"})

    def test_describe_user_uses_description_field(self):
        uid = self.make_user("alice", "Alice Display")
        data = json.loads(self.users.describe_user(json.dumps({"id": uid})))
        self.assertEqual(set(data), {"id", "name", "description", "creation_time"})
        self.assertEqual(data["name"], "alice")
        self.assertEqual(data["description"], "Alice Display")

    def test_describe_unknown_user(self):
        with self.assertRaises(NotFoundError):
            self.users.describe_user(json.dumps({"id": "nope"}))

    def test_update_display_name(self):
        uid = self.make_user("alice", "Old")
        self.users.update_user(json.dumps({"id": uid, "user": {"display_name": "New" * 40}}))
        data = json.loads(self.users.describe_user(json.dumps({"id": uid})))
        self.assertEqual(data["description"], "New" * 40)  # 120 chars: > 64 allowed on update

    def test_update_display_name_limit_128(self):
        uid = self.make_user()
        self.users.update_user(json.dumps({"id": uid, "user": {"display_name": "d" * 128}}))
        with self.assertRaises(ValidationError):
            self.users.update_user(json.dumps({"id": uid, "user": {"display_name": "d" * 129}}))

    def test_username_cannot_be_updated(self):
        uid = self.make_user("alice")
        with self.assertRaises(ValidationError):
            self.users.update_user(
                json.dumps({"id": uid, "user": {"name": "bob", "display_name": "X"}})
            )
        # unchanged name echoed back is tolerated
        self.users.update_user(
            json.dumps({"id": uid, "user": {"name": "alice", "display_name": "X"}})
        )
        self.assertEqual(json.loads(self.users.describe_user(json.dumps({"id": uid})))["name"], "alice")

    def test_update_unknown_user_and_bad_shape(self):
        with self.assertRaises(NotFoundError):
            self.users.update_user(json.dumps({"id": "nope", "user": {"display_name": "x"}}))
        uid = self.make_user()
        with self.assertRaises(ValidationError):
            self.users.update_user(json.dumps({"id": uid, "user": "x"}))

    def test_update_does_not_touch_other_users(self):
        a, b = self.make_user("a", "A"), self.make_user("b", "B")
        self.users.update_user(json.dumps({"id": a, "user": {"display_name": "A2"}}))
        self.assertEqual(json.loads(self.users.describe_user(json.dumps({"id": b})))["description"], "B")

    def test_get_user_teams(self):
        a, b = self.make_user("a"), self.make_user("b")
        t1 = self.make_team(a, "t1")
        self.make_team(b, "t2")
        self.teams.add_users_to_team(json.dumps({"id": t1, "users": [b]}))
        teams_a = json.loads(self.users.get_user_teams(json.dumps({"id": a})))
        teams_b = json.loads(self.users.get_user_teams(json.dumps({"id": b})))
        self.assertEqual([t["name"] for t in teams_a], ["t1"])
        self.assertEqual({t["name"] for t in teams_b}, {"t1", "t2"})
        self.assertEqual(set(teams_a[0]), {"id", "name", "description", "creation_time"})

    def test_get_user_teams_unknown_user(self):
        with self.assertRaises(NotFoundError):
            self.users.get_user_teams(json.dumps({"id": "nope"}))

    def test_ids_returned_are_the_real_stored_ids(self):
        a, b = self.make_user("a", "A"), self.make_user("b", "B")
        listed = {u["name"]: u["id"] for u in json.loads(self.users.list_users())}
        self.assertEqual(listed, {"a": a, "b": b})
        # the id from the list can be used directly with describe_user
        for name, uid in listed.items():
            d = json.loads(self.users.describe_user(json.dumps({"id": uid})))
            self.assertEqual((d["id"], d["name"]), (uid, name))
        # listing never changes stored data / ids
        before = self.storage.read_collection("users")
        self.users.list_users()
        self.assertEqual(self.storage.read_collection("users"), before)

    def test_listed_ids_come_from_storage_key_for_existing_records(self):
        # A record written by an earlier version (id stored as key) keeps its id
        legacy = "11111111-2222-3333-4444-555555555555"
        self.storage.write_collection("users", {legacy: {
            "id": legacy, "name": "old", "display_name": "Old", "creation_time": "2026-01-01T00:00:00Z"}})
        self.assertEqual(json.loads(self.users.list_users())[0]["id"], legacy)
        self.assertEqual(json.loads(self.users.describe_user(json.dumps({"id": legacy})))["id"], legacy)
