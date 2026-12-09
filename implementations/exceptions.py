"""Custom domain exceptions for the Team Project Planner."""


class PlannerError(Exception):
    """Base exception for all Team Project Planner business and storage errors."""

    status_code: int = 400

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code


class InvalidJSONError(PlannerError):
    """Raised when an input payload is not valid JSON."""

    status_code = 400


class ValidationError(PlannerError):
    """Raised when input data violates field, type, length, or business constraints."""

    status_code = 400


class NotFoundError(PlannerError):
    """Raised when a referenced entity (user, team, board, task) does not exist."""

    status_code = 404


class ConflictError(PlannerError):
    """Raised when an operation conflicts with existing state (e.g., duplicate name)."""

    status_code = 409


class StorageError(PlannerError):
    """Raised when reading from or writing to local storage fails."""

    status_code = 500

