"""Concrete implementation of ProjectBoardBase for boards and tasks."""

import json
from pathlib import Path
import re
from typing import Any

from implementations.exceptions import (
    ConflictError,
    NotFoundError,
    StorageError,
    ValidationError,
)
from implementations.storage import JsonStorage
from implementations.validators import (
    current_timestamp,
    optional_timestamp,
    parse_json_request,
    require_non_empty_str,
)
from project_board_base import ProjectBoardBase

DEFAULT_OUT_DIR = Path(__file__).resolve().parent.parent / "out"
BOARD_STATUS_OPEN = "OPEN"
BOARD_STATUS_CLOSED = "CLOSED"
VALID_TASK_STATUSES = ("OPEN", "IN_PROGRESS", "COMPLETE")


class ProjectBoardImpl(ProjectBoardBase):
    """File-backed implementation of project board and task operations."""

    def __init__(
        self,
        storage: JsonStorage | None = None,
        out_dir: str | Path | None = None,
    ) -> None:
        self.storage = storage or JsonStorage()
        self.out_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUT_DIR

    def create_board(self, request: str) -> str:
        """Create a new OPEN project board for an existing team."""
        payload = parse_json_request(request)
        name = require_non_empty_str(payload, "name", max_length=64)
        description = require_non_empty_str(payload, "description", max_length=128)
        team_id = require_non_empty_str(payload, "team_id")
        creation_time = optional_timestamp(payload)

        with self.storage.lock():
            teams = self.storage.read_collection("teams")
            if team_id not in teams:
                raise NotFoundError(f"Team '{team_id}' not found.")

            boards = self.storage.read_collection("boards")
            if any(
                board["team_id"] == team_id and board["name"] == name
                for board in boards.values()
            ):
                raise ConflictError(
                    f"Board with name '{name}' already exists for team '{team_id}'."
                )

            board_id = self.storage.generate_id()
            boards[board_id] = {
                "id": board_id,
                "name": name,
                "description": description,
                "team_id": team_id,
                "creation_time": creation_time,
                "end_time": None,
                "status": BOARD_STATUS_OPEN,
            }
            self.storage.write_collection("boards", boards)

        return json.dumps({"id": board_id})

    def close_board(self, request: str) -> str:
        """Close an OPEN board once all of its tasks are COMPLETE."""
        payload = parse_json_request(request)
        board_id = require_non_empty_str(payload, "id")

        with self.storage.lock():
            boards = self.storage.read_collection("boards")
            board = boards.get(board_id)
            if board is None:
                raise NotFoundError(f"Board '{board_id}' not found.")

            if board["status"] == BOARD_STATUS_CLOSED:
                raise ConflictError(f"Board '{board_id}' is already closed.")

            tasks = self.storage.read_collection("tasks")
            incomplete_tasks = [
                task["title"]
                for task in tasks.values()
                if task["board_id"] == board_id and task["status"] != "COMPLETE"
            ]
            if incomplete_tasks:
                raise ConflictError(
                    f"Cannot close board '{board_id}': {len(incomplete_tasks)} task(s) are not COMPLETE."
                )

            end_time = current_timestamp()
            board["status"] = BOARD_STATUS_CLOSED
            board["end_time"] = end_time
            self.storage.write_collection("boards", boards)

        return json.dumps(
            {"id": board_id, "status": BOARD_STATUS_CLOSED, "end_time": end_time}
        )

    def add_task(self, request: str) -> str:
        """Add a task to an OPEN board and assign it to a member of that board's team."""
        payload = parse_json_request(request)
        board_id = require_non_empty_str(payload, "board_id")
        title = require_non_empty_str(payload, "title", max_length=64)
        description = require_non_empty_str(payload, "description", max_length=128)
        user_id = require_non_empty_str(payload, "user_id")
        creation_time = optional_timestamp(payload)

        with self.storage.lock():
            boards = self.storage.read_collection("boards")
            board = boards.get(board_id)
            if board is None:
                raise NotFoundError(f"Board '{board_id}' not found.")

            if board["status"] != BOARD_STATUS_OPEN:
                raise ConflictError(
                    f"Cannot add task to board '{board_id}' because it is {board['status']}."
                )

            users = self.storage.read_collection("users")
            if user_id not in users:
                raise NotFoundError(f"User '{user_id}' not found.")

            teams = self.storage.read_collection("teams")
            team = teams.get(board["team_id"])
            if team is None:
                raise NotFoundError(
                    f"Team '{board['team_id']}' associated with board '{board_id}' not found."
                )
            if user_id not in team.get("users", []):
                raise ValidationError(
                    f"User '{user_id}' is not a member of team '{board['team_id']}'."
                )

            tasks = self.storage.read_collection("tasks")
            if any(
                task["board_id"] == board_id and task["title"] == title
                for task in tasks.values()
            ):
                raise ConflictError(
                    f"Task with title '{title}' already exists on board '{board_id}'."
                )

            task_id = self.storage.generate_id()
            tasks[task_id] = {
                "id": task_id,
                "board_id": board_id,
                "title": title,
                "description": description,
                "user_id": user_id,
                "creation_time": creation_time,
                "status": "OPEN",
            }
            self.storage.write_collection("tasks", tasks)

        return json.dumps({"id": task_id})

    def update_task_status(self, request: str) -> str:
        """Update the status of a task to OPEN, IN_PROGRESS, or COMPLETE."""
        payload = parse_json_request(request)
        task_id = require_non_empty_str(payload, "id")
        status = payload.get("status")

        # Exact match on purpose: no trimming or case folding of the status value.
        if not isinstance(status, str) or status not in VALID_TASK_STATUSES:
            raise ValidationError(
                f"Invalid task status '{status}'. Allowed values: {', '.join(VALID_TASK_STATUSES)}."
            )

        with self.storage.lock():
            tasks = self.storage.read_collection("tasks")
            task = tasks.get(task_id)
            if task is None:
                raise NotFoundError(f"Task '{task_id}' not found.")

            boards = self.storage.read_collection("boards")
            board = boards.get(task["board_id"])
            if board is not None and board["status"] == BOARD_STATUS_CLOSED:
                raise ConflictError(
                    f"Cannot update status of task '{task_id}' because board '{board['id']}' is CLOSED."
                )

            task["status"] = status
            self.storage.write_collection("tasks", tasks)

        return json.dumps({"id": task_id, "status": status})

    def list_boards(self, request: str) -> str:
        """Return all OPEN boards for the specified team."""
        payload = parse_json_request(request)
        team_id = require_non_empty_str(payload, "id")

        with self.storage.lock():
            teams = self.storage.read_collection("teams")
            if team_id not in teams:
                raise NotFoundError(f"Team '{team_id}' not found.")
            boards = self.storage.read_collection("boards")

        open_boards = [
            {"id": board["id"], "name": board["name"]}
            for board in boards.values()
            if board["team_id"] == team_id and board["status"] == BOARD_STATUS_OPEN
        ]
        return json.dumps(open_boards)

    def export_board(self, request: str) -> str:
        """Export a formatted text summary of a board and its tasks into the out directory."""
        payload = parse_json_request(request)
        board_id = require_non_empty_str(payload, "id")

        with self.storage.lock():
            boards = self.storage.read_collection("boards")
            board = boards.get(board_id)
            if board is None:
                raise NotFoundError(f"Board '{board_id}' not found.")

            teams = self.storage.read_collection("teams")
            team = teams.get(board["team_id"])
            users = self.storage.read_collection("users")
            tasks = self.storage.read_collection("tasks")
            board_tasks = [
                task for task in tasks.values() if task["board_id"] == board_id
            ]

        slug = re.sub(r"[^A-Za-z0-9_-]+", "_", board["name"]).strip("_") or "board"
        filename = f"board_{slug}_{board_id[:8]}.txt"
        report_content = self._render_board_report(board, team, board_tasks, users)

        try:
            self.out_dir.mkdir(parents=True, exist_ok=True)
            output_path = self.out_dir / filename
            output_path.write_text(report_content, encoding="utf-8")
        except OSError as exc:
            raise StorageError(f"Failed to export board '{board_id}': {exc}") from exc

        return json.dumps({"out_file": filename})

    @staticmethod
    def _render_board_report(
        board: dict[str, Any],
        team: dict[str, Any] | None,
        tasks: list[dict[str, Any]],
        users: dict[str, dict[str, Any]],
    ) -> str:
        """Render a clean, human-readable text report for a project board."""
        counts = {status: 0 for status in VALID_TASK_STATUSES}
        for task in tasks:
            status = task.get("status", "OPEN")
            counts[status] = counts.get(status, 0) + 1

        total = len(tasks)
        completion_pct = int((counts["COMPLETE"] / total) * 100) if total else 0
        team_label = (
            f"{team['name']} ({team['id']})"
            if team is not None
            else f"Unknown Team ({board['team_id']})"
        )

        lines = [
            "=" * 78,
            f"PROJECT BOARD REPORT: {board['name']}",
            "=" * 78,
            f"Board ID     : {board['id']}",
            f"Team         : {team_label}",
            f"Status       : {board['status']}",
            f"Created At   : {board['creation_time']}",
            f"Closed At    : {board['end_time'] or 'N/A (Board Open)'}",
            f"Description  : {board['description']}",
            "",
            "-" * 78,
            "TASK SUMMARY",
            "-" * 78,
            (
                f"Total: {total} | OPEN: {counts['OPEN']} | "
                f"IN_PROGRESS: {counts['IN_PROGRESS']} | COMPLETE: {counts['COMPLETE']} "
                f"({completion_pct}% Complete)"
            ),
            "",
            "-" * 78,
            "TASKS",
            "-" * 78,
        ]

        if not tasks:
            lines.append("No tasks have been added to this board.")
        else:
            for idx, task in enumerate(tasks, start=1):
                assignee = users.get(task["user_id"])
                assignee_label = (
                    f"{assignee['display_name']} (@{assignee['name']}, {assignee['id']})"
                    if assignee is not None
                    else task["user_id"]
                )
                lines.extend(
                    [
                        f"[{idx}] {task['title']} [{task['status']}]",
                        f"    Task ID    : {task['id']}",
                        f"    Assignee   : {assignee_label}",
                        f"    Created At : {task['creation_time']}",
                        f"    Description: {task['description']}",
                        "",
                    ]
                )

        lines.append("=" * 78)
        return "\n".join(lines) + "\n"

