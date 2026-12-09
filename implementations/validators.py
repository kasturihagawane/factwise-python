"""Input parsing and validation helpers for the Team Project Planner."""

from datetime import datetime, timezone
import json
from typing import Any

from implementations.exceptions import InvalidJSONError, ValidationError


def current_timestamp() -> str:
    """Return the current UTC timestamp formatted as ISO-8601."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_json_request(request: str) -> dict[str, Any]:
    """Parse a JSON string and ensure the top-level value is a JSON object."""
    if not isinstance(request, str) or not request.strip():
        raise InvalidJSONError("Request payload must be a non-empty JSON string.")
    try:
        payload = json.loads(request)
    except json.JSONDecodeError as exc:
        raise InvalidJSONError(f"Malformed JSON payload: {exc.msg}.") from exc

    if not isinstance(payload, dict):
        raise ValidationError("Request JSON must represent an object.")
    return payload


def require_non_empty_str(
    data: dict[str, Any],
    field: str,
    max_length: int | None = None,
) -> str:
    """Validate that a required field is a non-empty string within length limits."""
    if field not in data:
        raise ValidationError(f"Missing required field: '{field}'.")
    value = data[field]
    if not isinstance(value, str):
        raise ValidationError(f"Field '{field}' must be a string.")
    stripped = value.strip()
    if not stripped:
        raise ValidationError(f"Field '{field}' cannot be empty.")
    if max_length is not None and len(stripped) > max_length:
        raise ValidationError(
            f"Field '{field}' exceeds maximum length of {max_length} characters."
        )
    return stripped


def optional_timestamp(data: dict[str, Any], field: str = "creation_time") -> str:
    """Return a client-supplied ISO-8601 timestamp, or the current time when absent."""
    if field not in data or data[field] is None:
        return current_timestamp()
    value = require_non_empty_str(data, field)
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationError(
            f"Field '{field}' must be an ISO-8601 date:time (e.g. 2026-01-31T10:00:00Z)."
        ) from exc
    return value


def require_str_list(
    data: dict[str, Any],
    field: str,
    max_items: int | None = None,
) -> list[str]:
    """Validate that a required field is a non-empty list of unique non-empty strings."""
    if field not in data:
        raise ValidationError(f"Missing required field: '{field}'.")
    items = data[field]
    if not isinstance(items, list) or len(items) == 0:
        raise ValidationError(f"Field '{field}' must be a non-empty list.")
    if max_items is not None and len(items) > max_items:
        raise ValidationError(
            f"Field '{field}' cannot contain more than {max_items} items in one operation."
        )

    cleaned: list[str] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, str) or not item.strip():
            raise ValidationError(
                f"Each entry in '{field}' must be a non-empty string (invalid item at index {index})."
            )
        normalized = item.strip()
        if normalized in seen:
            raise ValidationError(
                f"Duplicate entry '{normalized}' found in '{field}'."
            )
        seen.add(normalized)
        cleaned.append(normalized)
    return cleaned

