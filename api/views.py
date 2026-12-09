"""HTTP layer. Views only translate HTTP <-> the JSON-string contracts of the
implementation classes; all business rules live in ``implementations/``."""

import json
from typing import Any

from django.http import HttpRequest, JsonResponse
from rest_framework.response import Response
from rest_framework.views import APIView

from api.http import endpoint, read_body
from api.services import get_services

CREATED, OK = 201, 200


def _call(method, payload: dict[str, Any]) -> str:
    return method(json.dumps(payload))


def _with_id(request: HttpRequest, pk: str, **extra: Any) -> dict[str, Any]:
    """Merge the JSON body with the id taken from the URL (URL wins)."""
    body = read_body(request)
    body.update(extra)
    body["id"] = pk
    return body


# ----------------------------------------------------------------------- users
def _create_user(request):
    return get_services().users.create_user(json.dumps(read_body(request))), CREATED


def _list_users(request):
    return get_services().users.list_users(), OK


def _describe_user(request, pk):
    return _call(get_services().users.describe_user, {"id": pk}), OK


def _update_user(request, pk):
    return _call(get_services().users.update_user, _with_id(request, pk)), OK


def _user_teams(request, pk):
    return _call(get_services().users.get_user_teams, {"id": pk}), OK


users = endpoint(
    name="Users",
    description="""GET: list all users.
POST: create a user. Body: {"name": "alice", "display_name": "Alice A"}  (name <= 64, display_name <= 64).
Returns {"id": ...} - keep this id, other endpoints need it.""",
    POST=_create_user, GET=_list_users)
user_detail = endpoint(
    name="User detail",
    description="""GET: describe a user (the display name is returned as "description").
PUT: update a user. Body: {"user": {"display_name": "New name"}}  (display_name <= 128; username cannot change).""",
    GET=_describe_user, PUT=_update_user)
user_teams = endpoint(name="User teams", description="GET: list the teams this user belongs to.",
                      GET=_user_teams)


# ----------------------------------------------------------------------- teams
def _create_team(request):
    return get_services().teams.create_team(json.dumps(read_body(request))), CREATED


def _list_teams(request):
    return get_services().teams.list_teams(), OK


def _describe_team(request, pk):
    return _call(get_services().teams.describe_team, {"id": pk}), OK


def _update_team(request, pk):
    return _call(get_services().teams.update_team, _with_id(request, pk)), OK


def _add_users(request, pk):
    return _call(get_services().teams.add_users_to_team, _with_id(request, pk)), OK


def _remove_users(request, pk):
    body = _with_id(request, pk)
    # Browsers cannot send a body with DELETE, so ?users=id1,id2 is accepted as well.
    if "users" not in body and request.query_params.get("users"):
        body["users"] = [u.strip() for u in request.query_params["users"].split(",") if u.strip()]
    return _call(get_services().teams.remove_users_from_team, body), OK


def _list_team_users(request, pk):
    return _call(get_services().teams.list_team_users, {"id": pk}), OK


def _team_boards(request, pk):
    return _call(get_services().boards.list_boards, {"id": pk}), OK


teams = endpoint(
    name="Teams",
    description="""GET: list all teams.
POST: create a team. Body: {"name": "Apollo", "description": "Moon project", "admin": "<user id>"}.""",
    POST=_create_team, GET=_list_teams)
team_detail = endpoint(
    name="Team detail",
    description="""GET: describe a team.
PUT: update a team. Body: {"team": {"name": "...", "description": "...", "admin": "<user id>"}} (any subset).""",
    GET=_describe_team, PUT=_update_team)
team_users = endpoint(
    name="Team members",
    description="""GET: list team members.
POST: add users (max 50). Body: {"users": ["<user id>", "<user id>"]}.
DELETE: remove users (max 50). Body: {"users": [...]}  or, in a browser, append ?users=<id1>,<id2> to the URL.""",
    POST=_add_users, DELETE=_remove_users, GET=_list_team_users)
team_boards = endpoint(name="Team boards", description="GET: list the OPEN boards of this team.",
                       GET=_team_boards)


# ---------------------------------------------------------------------- boards
def _create_board(request):
    return get_services().boards.create_board(json.dumps(read_body(request))), CREATED


def _close_board(request, pk):
    return _call(get_services().boards.close_board, {"id": pk}), OK


def _add_task(request, pk):
    # The base-class add_task payload has no board reference; the board id from
    # the URL is injected as "board_id" (see README, Assumptions).
    body = read_body(request)
    body["board_id"] = pk
    return _call(get_services().boards.add_task, body), CREATED


def _update_task_status(request, pk):
    return _call(get_services().boards.update_task_status, _with_id(request, pk)), OK


def _export_board(request, pk):
    return _call(get_services().boards.export_board, {"id": pk}), OK


boards = endpoint(
    name="Boards",
    description="""POST: create a board. Body: {"name": "Sprint 1", "description": "First sprint", "team_id": "<team id>"}.
Optional "creation_time" (ISO-8601). Use /api/teams/<team id>/boards/ to list a team's open boards.""",
    POST=_create_board)
board_close = endpoint(
    name="Close board",
    description="POST (empty body): close the board. Only allowed when every task is COMPLETE.",
    POST=_close_board)
board_tasks = endpoint(
    name="Board tasks",
    description="""POST: add a task to this (OPEN) board. Body: {"title": "Build login", "description": "...", "user_id": "<team member id>"}.""",
    POST=_add_task)
task_status = endpoint(
    name="Task status",
    description="""PATCH: set the task status. Body: {"status": "OPEN" | "IN_PROGRESS" | "COMPLETE"}.""",
    PATCH=_update_task_status, PUT=_update_task_status)
board_export = endpoint(
    name="Export board",
    description="GET: write a readable .txt report of the board to the out/ folder; returns its file name.",
    GET=_export_board, POST=_export_board)


# ------------------------------------------------------------------- homepage
class ApiRoot(APIView):
    """Team Project Planner API. Click a link below, or use the forms on each page
    (switch to "Raw data" and paste the example JSON) to try every endpoint."""

    def get_view_name(self):
        return "Team Project Planner API"

    def get(self, request):
        def link(name):
            return request.build_absolute_uri(f"/api/{name}/")

        return Response(
            {
                "sections": {
                    "users": link("users"),
                    "teams": link("teams"),
                    "boards": link("boards"),
                },
                "how_to_test": [
                    "1. POST to /api/users/ to create users; copy the returned ids.",
                    "2. POST to /api/teams/ with one user id as admin.",
                    "3. Open /api/teams/<team id>/users/ to add members (POST) or remove them (DELETE).",
                    "4. POST to /api/boards/, then POST to /api/boards/<board id>/tasks/.",
                    "5. PATCH /api/tasks/<task id>/status/, then POST /api/boards/<id>/close/.",
                    "6. GET /api/boards/<board id>/export/ writes the report into the out/ folder.",
                ],
                "endpoints": {
                    "users": ["POST,GET /api/users/", "GET,PUT /api/users/<id>/", "GET /api/users/<id>/teams/"],
                    "teams": [
                        "POST,GET /api/teams/",
                        "GET,PUT /api/teams/<id>/",
                        "POST,DELETE,GET /api/teams/<id>/users/",
                        "GET /api/teams/<id>/boards/",
                    ],
                    "boards_and_tasks": [
                        "POST /api/boards/",
                        "POST /api/boards/<id>/close/",
                        "POST /api/boards/<id>/tasks/",
                        "GET /api/boards/<id>/export/",
                        "PATCH /api/tasks/<id>/status/",
                    ],
                },
            }
        )


api_root = ApiRoot.as_view()


# ------------------------------------------------------------- error handlers
def not_found(request, exception=None) -> JsonResponse:
    return JsonResponse({"error": "Resource not found."}, status=404)


def server_error(request) -> JsonResponse:
    return JsonResponse({"error": "Internal server error."}, status=500)
