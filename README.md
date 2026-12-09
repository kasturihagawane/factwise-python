# Team Project Planner

A small Django backend for managing **users**, **teams**, and **project boards with tasks**.
It implements all 18 methods of the three base classes from the assignment
(`UserBase`, `TeamBase`, `ProjectBoardBase`), exposes them over a JSON HTTP API, and
persists everything to local JSON files in `db/`.

## Features

- Users: create, list, describe, update display name, list a user's teams
- Teams: create, list, describe, update, add/remove users (max 50 per call), list members
- Boards: create, close, list open boards of a team, export a board to a readable `.txt` report
- Tasks: add to a board, update status (`OPEN` → `IN_PROGRESS` → `COMPLETE`)
- Constraint checks everywhere (uniqueness, length limits, existence, state rules) with
  clear JSON errors and proper HTTP status codes

## Technology stack

Python 3.10+ (developed on 3.13), Django (`Django>=5.2,<7`) and Django REST Framework (`djangorestframework`), used only for request/response handling and the Browsable API. Nothing else: storage uses the
standard library (`json`, `os`, `threading`, `tempfile`), tests use `unittest`/Django's runner.

## Architecture

```
HTTP request ──► api/ (Django views: JSON in/out, status codes)
                   │  calls
                   ▼
              implementations/  UserImpl · TeamImpl · ProjectBoardImpl   (business rules)
                   │  uses
                   ▼
              implementations/storage.py (JsonStorage)  ──►  db/*.json
              implementations/validators.py, exceptions.py
                   ▲  extends
              user_base.py · team_base.py · project_board_base.py   (original, unchanged)
```

Layers and what each owns:

| Layer | Files | Responsibility |
|---|---|---|
| Base interfaces | `user_base.py`, `team_base.py`, `project_board_base.py` | The assignment's contracts (untouched) |
| Business logic | `implementations/user.py`, `team.py`, `project_board.py` | Rules, constraints, JSON-string in/out |
| Storage + validation | `implementations/storage.py`, `validators.py`, `exceptions.py` | Atomic file persistence, input parsing, domain errors |
| HTTP | `config/`, `api/` (DRF `APIView`s) | Routing, body parsing, mapping exceptions → status codes. **No business logic.** |
| Tests | `tests/` | Unit, API and integration tests |

### Folder structure

```
manage.py
requirements.txt
README.md
ProblemStatement.md
user_base.py  team_base.py  project_board_base.py   # original base classes
implementations/        # concrete classes, storage, validators, exceptions
api/                    # Django app: urls.py, views.py, http.py, services.py
config/                 # Django project: settings.py, urls.py, wsgi.py, asgi.py
tests/                  # test_users, test_teams, test_boards, test_storage,
                        # test_contracts, test_integration, test_api
db/                     # JSON persistence files (created at runtime, git-ignored)
out/                    # exported board reports (created at runtime)
```

## Local JSON storage

`db/` holds four files: `users.json`, `teams.json`, `boards.json`, `tasks.json`. Each is a JSON object
keyed by record id. They are created automatically on first use.

- **Atomic writes**: data is written to a temp file in `db/`, fsynced, then `os.replace`d over the
  target, so a crash never leaves a half-written file.
- **Thread safety**: a re-entrant lock per `db/` directory wraps every read-modify-write, so
  concurrent requests cannot lose updates or create duplicate names.
- **Corruption**: a malformed file raises a `StorageError` (HTTP 500, generic message) and is never
  silently overwritten.
- **Encapsulation**: clients only use the API. Error messages never contain file paths, and
  `export_board` returns just the report's file name.
- IDs are UUID4 strings. Relationships are by id (a team stores its member ids; tasks store `board_id`
  and `user_id`).

## Design decisions

- **Base classes untouched; concrete classes extend them** and keep the JSON-string contracts. Views
  just build the JSON string, call the method, and return its JSON.
- **Plain Python storage instead of Django ORM**, as the assignment requires file persistence.
  `DATABASES = {}`; no migrations, auth or sessions.
- **Exceptions carry their HTTP status** (`ValidationError` 400, `NotFoundError` 404,
  `ConflictError` 409, `StorageError` 500), so the view layer has one generic handler.
- **Validation before mutation**: batch operations (add/remove users) validate everything first, so a
  failed request changes nothing.
- **Paths are Django settings** (`PLANNER_DB_DIR`, `PLANNER_OUT_DIR`), which lets tests run against
  temporary directories and never touch real data.

## API

All requests and responses are JSON. Errors look like `{"error": "<message>"}`.
`<id>` values are the ids returned by the create calls.

| # | Method | Endpoint | Implementation method | Success |
|---|---|---|---|---|
| 1 | POST | `/api/users/` | `create_user` | 201 |
| 2 | GET | `/api/users/` | `list_users` | 200 |
| 3 | GET | `/api/users/<id>/` | `describe_user` | 200 |
| 4 | PUT | `/api/users/<id>/` | `update_user` | 200 |
| 5 | GET | `/api/users/<id>/teams/` | `get_user_teams` | 200 |
| 6 | POST | `/api/teams/` | `create_team` | 201 |
| 7 | GET | `/api/teams/` | `list_teams` | 200 |
| 8 | GET | `/api/teams/<id>/` | `describe_team` | 200 |
| 9 | PUT | `/api/teams/<id>/` | `update_team` | 200 |
| 10 | POST | `/api/teams/<id>/users/` | `add_users_to_team` | 200 |
| 11 | DELETE | `/api/teams/<id>/users/` | `remove_users_from_team` | 200 |
| 12 | GET | `/api/teams/<id>/users/` | `list_team_users` | 200 |
| 13 | POST | `/api/boards/` | `create_board` | 201 |
| 14 | POST | `/api/boards/<id>/close/` | `close_board` | 200 |
| 15 | POST | `/api/boards/<id>/tasks/` | `add_task` | 201 |
| 16 | PATCH | `/api/tasks/<id>/status/` | `update_task_status` | 200 |
| 17 | GET | `/api/teams/<id>/boards/` | `list_boards` (open boards only) | 200 |
| 18 | GET | `/api/boards/<id>/export/` | `export_board` | 200 |

The `<id>` in the URL is merged into the body the base-class method expects (`"id"`; for tasks
`"board_id"`). If the body also contains an id, the URL wins.

Status codes: `400` invalid input · `404` unknown id/route · `405` wrong HTTP method ·
`409` conflict (duplicate name, closed board, incomplete tasks, removing the admin) · `500` storage failure.

### Examples

```http
POST /api/users/
{"name": "alice", "display_name": "Alice Anderson"}
→ 201 {"id": "7c1e…"}

GET /api/users/
→ 200 [{"id": "7c1e…", "name": "alice", "display_name": "Alice Anderson", "creation_time": "2026-12-09T09:51:11Z"}]

GET /api/users/7c1e…/
→ 200 {"id": "7c1e…", "name": "alice", "description": "Alice Anderson", "creation_time": "2026-12-09T09:51:11Z"}

PUT /api/users/7c1e…/
{"user": {"display_name": "Alice A."}}          # "name" may be sent only if unchanged
→ 200 {"id": "7c1e…"}

POST /api/teams/
{"name": "Apollo", "description": "Moon project", "admin": "7c1e…"}
→ 201 {"id": "44a0…"}

POST /api/teams/44a0…/users/
{"users": ["8b09…"]}
→ 200 {"id": "44a0…", "users_added": 1}

POST /api/boards/
{"name": "Sprint 1", "description": "First sprint", "team_id": "44a0…"}
→ 201 {"id": "2ce1…"}

POST /api/boards/2ce1…/tasks/
{"title": "Build login", "description": "OAuth login", "user_id": "8b09…"}
→ 201 {"id": "6386…"}

PATCH /api/tasks/6386…/status/
{"status": "COMPLETE"}
→ 200 {"id": "6386…", "status": "COMPLETE"}

POST /api/boards/2ce1…/close/
→ 200 {"id": "2ce1…", "status": "CLOSED", "end_time": "2026-12-09T09:51:11Z"}
→ 409 {"error": "Cannot close board '2ce1…': 1 task(s) are not COMPLETE."}   # if tasks remain

GET /api/boards/2ce1…/export/
→ 200 {"out_file": "board_Sprint_1_2ce16c86.txt"}      # written to out/
```

Exported report (`out/board_Sprint_1_2ce16c86.txt`): header with board, team, status, created/closed
time, a task summary line (counts per status and % complete), then every task with its status,
assignee (display name, username, id), creation time and description.

## Testing in the browser (Browsable API)

Start the server, then open **http://127.0.0.1:8000/**. The homepage links to the `users`, `teams`
and `boards` sections, and every endpoint page has buttons/forms for its methods.

How to use a page: pick **Media type: application/json**, paste a JSON body into **Content**
(each page shows an example at the top) and press the method button (POST, PUT, PATCH).

Suggested walkthrough (copy ids from each response into the next URL):

1. `/api/users/` → POST `{"name":"alice","display_name":"Alice"}`, then again for `bob`. Note both ids.
2. `/api/teams/` → POST `{"name":"Apollo","description":"Moon","admin":"<alice id>"}`.
3. `/api/teams/<team id>/users/` → POST `{"users":["<bob id>"]}`; GET lists members.
4. `/api/boards/` → POST `{"name":"Sprint 1","description":"First","team_id":"<team id>"}`.
5. `/api/boards/<board id>/tasks/` → POST `{"title":"Build","description":"d","user_id":"<bob id>"}`.
6. `/api/tasks/<task id>/status/` → PATCH `{"status":"COMPLETE"}`.
7. `/api/boards/<board id>/close/` → POST with empty content.
8. `/api/boards/<board id>/export/` → GET; the report appears in `out/`.
9. DELETE: open `/api/teams/<team id>/users/?users=<bob id>` and press **DELETE**
   (browsers cannot send a DELETE body, so `?users=id1,id2` is accepted as an alternative to the JSON body).
10. Detail pages `/api/users/<id>/` and `/api/teams/<id>/` offer GET and PUT
    (`{"user":{"display_name":"New"}}` / `{"team":{"description":"New"}}`).

Clients such as curl/Postman still receive plain JSON; only requests that ask for HTML (browsers)
get the browsable page. Errors keep the `{"error": ...}` shape.

## Installation and running

### Windows (PowerShell or Command Prompt, VS Code terminal)

```bat
cd path\to\factwise-python
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python manage.py check
python manage.py runserver
```

If PowerShell blocks activation, run once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`,
or use Command Prompt. In VS Code: *Ctrl+Shift+P → Python: Select Interpreter → `.venv`*.

The API is then at `http://127.0.0.1:8000/api/`. Example (PowerShell):

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/users/ -ContentType "application/json" -Body '{"name":"alice","display_name":"Alice"}'
```

### macOS / Linux

```bash
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py runserver
```

### Run the tests

```bat
python manage.py test
```

95 tests (unit tests for all 18 methods, storage behaviour, HTTP endpoints, and a full
create → assign → complete → close → export → restart workflow). Tests use temporary
directories, so `db/` and `out/` are never modified.

## Assumptions

1. **`add_task` needs a board.** The base-class docstring has no board reference, yet a task must
   belong to a board. The implementation reads `"board_id"` from the request; the HTTP endpoint
   takes it from the URL (`/api/boards/<id>/tasks/`). The base-class signature is unchanged.
2. **`describe_user` returns `description`** (as the base class specifies); it holds the user's
   `display_name`. Other responses use `display_name`.
3. **Team admin is a member.** The admin is added to the member list on creation and when assigned
   by `update_team`. The admin cannot be removed until another admin is set.
4. **Adding an existing member is a conflict (409)**, and removing a non-member is an error (400),
   rather than being silently ignored. Batches cannot contain duplicate ids.
5. **Task assignees must be members of the board's team**; removing a member later does not
   reassign existing tasks.
6. **Task statuses are matched exactly** (`OPEN`, `IN_PROGRESS`, `COMPLETE`), in any order of
   transition. Tasks of a CLOSED board cannot change, so a closed board never effectively reopens.
7. A board with no tasks can be closed. Closing an already closed board is a 409.
8. `list_boards` returns only OPEN boards, per its docstring.
9. `creation_time` is generated by the server (UTC ISO-8601) unless the client supplies a valid
   ISO-8601 value for boards/tasks, as the base-class request shows that field.
10. `update_user`/`update_team` accept the nested `"user"` / `"team"` object from the contracts.
    Team updates may contain any subset of `name`, `description`, `admin`.
11. Leading/trailing whitespace in text fields is trimmed; length limits apply to the trimmed value.
12. **Ids in read responses.** The base-class docstrings omit `id` from the user/team list, describe
    and `get_user_teams` responses. Since every other endpoint needs an id, these responses also
    include the record's real stored `id` (an additive field; all documented fields are unchanged).
13. Update and mutation endpoints return the affected `id` (plus a small status detail) since the
    base-class docs leave `:return:` empty.

## Known limitations

- Locking is per process. Run a single server process (the default `runserver`); multiple worker
  processes writing the same `db/` could lose updates. A database would be the fix for scale.
- Every call reads whole JSON files, which is fine for planner-sized data but not for huge datasets.
- No authentication or authorisation (out of scope); `DEBUG=True` and a development `SECRET_KEY`
  are set in `config/settings.py` and must change for any real deployment.
- No pagination on list endpoints.
