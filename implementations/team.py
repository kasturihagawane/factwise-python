"""Concrete implementation of TeamBase for managing teams and memberships."""

import json

from implementations.exceptions import ConflictError, NotFoundError, ValidationError
from implementations.storage import JsonStorage
from implementations.validators import (
    current_timestamp,
    parse_json_request,
    require_non_empty_str,
    require_str_list,
)
from team_base import TeamBase

MAX_TEAM_MEMBER_BATCH = 50


class TeamImpl(TeamBase):
    """File-backed implementation of team and membership operations."""

    def __init__(self, storage: JsonStorage | None = None) -> None:
        self.storage = storage or JsonStorage()

    def create_team(self, request: str) -> str:
        """Create a new team with a unique name and valid admin user."""
        payload = parse_json_request(request)
        name = require_non_empty_str(payload, "name", max_length=64)
        description = require_non_empty_str(payload, "description", max_length=128)
        admin = require_non_empty_str(payload, "admin")

        with self.storage.lock():
            users = self.storage.read_collection("users")
            if admin not in users:
                raise NotFoundError(f"Admin user '{admin}' not found.")

            teams = self.storage.read_collection("teams")
            if any(team["name"] == name for team in teams.values()):
                raise ConflictError(f"Team with name '{name}' already exists.")

            team_id = self.storage.generate_id()
            teams[team_id] = {
                "id": team_id,
                "name": name,
                "description": description,
                "admin": admin,
                "creation_time": current_timestamp(),
                "users": [admin],
            }
            self.storage.write_collection("teams", teams)

        return json.dumps({"id": team_id})

    def list_teams(self) -> str:
        """Return a JSON list of all teams."""
        teams = self.storage.read_collection("teams")
        result = [
            {
                "id": team_id,
                "name": team["name"],
                "description": team["description"],
                "creation_time": team["creation_time"],
                "admin": team["admin"],
            }
            for team_id, team in teams.items()
        ]
        return json.dumps(result)

    def describe_team(self, request: str) -> str:
        """Return detailed metadata for a specific team ID."""
        payload = parse_json_request(request)
        team_id = require_non_empty_str(payload, "id")

        teams = self.storage.read_collection("teams")
        team = teams.get(team_id)
        if team is None:
            raise NotFoundError(f"Team '{team_id}' not found.")

        return json.dumps(
            {
                "id": team_id,
                "name": team["name"],
                "description": team["description"],
                "creation_time": team["creation_time"],
                "admin": team["admin"],
            }
        )

    def update_team(self, request: str) -> str:
        """Update team name, description, and/or administrator."""
        payload = parse_json_request(request)
        team_id = require_non_empty_str(payload, "id")

        if "team" not in payload or not isinstance(payload["team"], dict):
            raise ValidationError("Field 'team' must be a JSON object.")

        updates = payload["team"]
        if not any(field in updates for field in ("name", "description", "admin")):
            raise ValidationError(
                "At least one of 'name', 'description', or 'admin' must be provided."
            )

        new_name = (
            require_non_empty_str(updates, "name", max_length=64)
            if "name" in updates
            else None
        )
        new_description = (
            require_non_empty_str(updates, "description", max_length=128)
            if "description" in updates
            else None
        )
        new_admin = (
            require_non_empty_str(updates, "admin")
            if "admin" in updates
            else None
        )

        with self.storage.lock():
            teams = self.storage.read_collection("teams")
            team = teams.get(team_id)
            if team is None:
                raise NotFoundError(f"Team '{team_id}' not found.")

            if new_name is not None and any(
                tid != team_id and existing["name"] == new_name
                for tid, existing in teams.items()
            ):
                raise ConflictError(f"Team with name '{new_name}' already exists.")

            if new_admin is not None:
                users = self.storage.read_collection("users")
                if new_admin not in users:
                    raise NotFoundError(f"Admin user '{new_admin}' not found.")

            if new_name is not None:
                team["name"] = new_name
            if new_description is not None:
                team["description"] = new_description
            if new_admin is not None:
                team["admin"] = new_admin
                members = team.setdefault("users", [])
                if new_admin not in members:
                    members.append(new_admin)

            self.storage.write_collection("teams", teams)

        return json.dumps({"id": team_id})

    def add_users_to_team(self, request: str) -> str:
        """Add up to 50 valid, non-member users to a team."""
        payload = parse_json_request(request)
        team_id = require_non_empty_str(payload, "id")
        user_ids = require_str_list(
            payload, "users", max_items=MAX_TEAM_MEMBER_BATCH
        )

        with self.storage.lock():
            teams = self.storage.read_collection("teams")
            team = teams.get(team_id)
            if team is None:
                raise NotFoundError(f"Team '{team_id}' not found.")

            users = self.storage.read_collection("users")
            for uid in user_ids:
                if uid not in users:
                    raise NotFoundError(f"User '{uid}' not found.")

            current_members = set(team.get("users", []))
            for uid in user_ids:
                if uid in current_members:
                    raise ConflictError(
                        f"User '{uid}' is already a member of team '{team_id}'."
                    )

            team.setdefault("users", []).extend(user_ids)
            self.storage.write_collection("teams", teams)

        return json.dumps({"id": team_id, "users_added": len(user_ids)})

    def remove_users_from_team(self, request: str) -> str:
        """Remove up to 50 existing non-admin members from a team."""
        payload = parse_json_request(request)
        team_id = require_non_empty_str(payload, "id")
        user_ids = require_str_list(
            payload, "users", max_items=MAX_TEAM_MEMBER_BATCH
        )

        with self.storage.lock():
            teams = self.storage.read_collection("teams")
            team = teams.get(team_id)
            if team is None:
                raise NotFoundError(f"Team '{team_id}' not found.")

            users = self.storage.read_collection("users")
            for uid in user_ids:
                if uid not in users:
                    raise NotFoundError(f"User '{uid}' not found.")

            current_members = team.get("users", [])
            current_member_set = set(current_members)
            for uid in user_ids:
                if uid not in current_member_set:
                    raise ValidationError(
                        f"User '{uid}' is not a member of team '{team_id}'."
                    )
                if uid == team["admin"]:
                    raise ConflictError(
                        "Cannot remove the team administrator from the team. Assign a new administrator first."
                    )

            to_remove = set(user_ids)
            team["users"] = [uid for uid in current_members if uid not in to_remove]
            self.storage.write_collection("teams", teams)

        return json.dumps({"id": team_id, "users_removed": len(user_ids)})

    def list_team_users(self, request: str) -> str:
        """Return all users belonging to the specified team."""
        payload = parse_json_request(request)
        team_id = require_non_empty_str(payload, "id")

        with self.storage.lock():
            teams = self.storage.read_collection("teams")
            team = teams.get(team_id)
            if team is None:
                raise NotFoundError(f"Team '{team_id}' not found.")
            users = self.storage.read_collection("users")

        members = []
        for uid in team.get("users", []):
            user = users.get(uid)
            if user is not None:
                members.append(
                    {
                        "id": user["id"],
                        "name": user["name"],
                        "display_name": user["display_name"],
                    }
                )
        return json.dumps(members)

