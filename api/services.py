"""Builds the concrete implementation objects used by the HTTP layer.

Paths come from Django settings on every call (cached per path pair), so tests can
point the app at temporary directories with ``override_settings``.
"""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from django.conf import settings

from implementations import JsonStorage, ProjectBoardImpl, TeamImpl, UserImpl


@dataclass(frozen=True)
class Services:
    users: UserImpl
    teams: TeamImpl
    boards: ProjectBoardImpl


@lru_cache(maxsize=16)
def _build(db_dir: Path, out_dir: Path) -> Services:
    storage = JsonStorage(db_dir)
    return Services(
        users=UserImpl(storage),
        teams=TeamImpl(storage),
        boards=ProjectBoardImpl(storage, out_dir),
    )


def get_services() -> Services:
    return _build(Path(settings.PLANNER_DB_DIR), Path(settings.PLANNER_OUT_DIR))
