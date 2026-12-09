"""Concrete implementation of UserBase for managing users."""

import json

from implementations.exceptions import ConflictError, NotFoundError, ValidationError
from implementations.storage import JsonStorage
from implementations.validators import (
    current_timestamp,
    parse_json_request,
    require_non_empty_str,
)
from user_base import UserBase


class UserImpl(UserBase):
    """File-backed implementation of user management operations."""

    def __init__(self, storage: JsonStorage | None = None) -> None:
        self.storage = storage or JsonStorage()

    def create_user(self, request: str) -> str:
        """Create a new user with a unique username and return its generated ID."""
        payload = parse_json_request(request)
        name = require_non_empty_str(payload, "name", max_length=64)
        display_name = require_non_empty_str(payload, "display_name", max_length=64)

        with self.storage.lock():
            users = self.storage.read_collection("users")
            if any(user["name"] == name for user in users.values()):
                raise ConflictError(f"User with name '{name}' already exists.")

            user_id = self.storage.generate_id()
            users[user_id] = {
                "id": user_id,
                "name": name,
                "display_name": display_name,
                "creation_time": current_timestamp(),
            }
            self.storage.write_collection("users", users)

        return json.dumps({"id": user_id})

    def list_users(self) -> str:
        """Return a JSON list of all registered users."""
        users = self.storage.read_collection("users")
        result = [
            {
                "id": user_id,
                "name": user["name"],
                "display_name": user["display_name"],
                "creation_time": user["creation_time"],
            }
            for user_id, user in users.items()
        ]
        return json.dumps(result)

    def describe_user(self, request: str) -> str:
        """Return detailed information for a specific user ID."""
        payload = parse_json_request(request)
        user_id = require_non_empty_str(payload, "id")

        users = self.storage.read_collection("users")
        user = users.get(user_id)
        if user is None:
            raise NotFoundError(f"User '{user_id}' not found.")

        return json.dumps(
            {
                "id": user_id,
                "name": user["name"],
                "description": user["display_name"],
                "creation_time": user["creation_time"],
            }
        )

    def update_user(self, request: str) -> str:
        """Update a user's display_name while enforcing that username cannot change."""
        payload = parse_json_request(request)
        user_id = require_non_empty_str(payload, "id")

        if "user" not in payload or not isinstance(payload["user"], dict):
            raise ValidationError("Field 'user' must be a JSON object.")

        user_updates = payload["user"]
        display_name = require_non_empty_str(
            user_updates, "display_name", max_length=128
        )

        with self.storage.lock():
            users = self.storage.read_collection("users")
            existing = users.get(user_id)
            if existing is None:
                raise NotFoundError(f"User '{user_id}' not found.")

            if "name" in user_updates:
                provided_name = require_non_empty_str(
                    user_updates, "name", max_length=64
                )
                if provided_name != existing["name"]:
                    raise ValidationError("Username cannot be updated.")

            existing["display_name"] = display_name
            self.storage.write_collection("users", users)

        return json.dumps({"id": user_id})

    def get_user_teams(self, request: str) -> str:
        """Return all teams that the specified user belongs to."""
        payload = parse_json_request(request)
        user_id = require_non_empty_str(payload, "id")

        with self.storage.lock():
            users = self.storage.read_collection("users")
            if user_id not in users:
                raise NotFoundError(f"User '{user_id}' not found.")
            teams = self.storage.read_collection("teams")

        user_teams = [
            {
                "id": team_id,
                "name": team["name"],
                "description": team["description"],
                "creation_time": team["creation_time"],
            }
            for team_id, team in teams.items()
            if user_id in team.get("users", []) or team.get("admin") == user_id
        ]
        return json.dumps(user_teams)

