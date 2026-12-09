"""HTTP helpers that keep the views thin: body parsing, dispatch and error mapping.

Views are Django REST Framework ``APIView`` classes so every endpoint is available in the
Browsable API, but they only translate HTTP <-> the JSON-string contracts of the
implementation classes. All business rules stay in ``implementations/``.
"""

import json
import logging
from typing import Any, Callable

from rest_framework import exceptions as drf_exceptions
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.views import exception_handler as drf_default_handler

from implementations.exceptions import PlannerError, ValidationError

logger = logging.getLogger(__name__)


def error_response(message: str, status: int) -> Response:
    return Response({"error": message}, status=status)


def exception_handler(exc, context):
    """Render DRF's own errors (bad JSON, 405...) in the same {"error": ...} shape."""
    response = drf_default_handler(exc, context)
    if response is not None and isinstance(exc, drf_exceptions.APIException):
        response.data = {"error": str(exc.detail)}
    return response


def read_body(request) -> dict[str, Any]:
    """Return the request body as a dict ({} when empty). Malformed JSON -> 400."""
    data = request.data
    if hasattr(data, "dict"):  # form-encoded QueryDict (HTML form in the browsable API)
        data = data.dict()
    if not data:
        return {}
    if not isinstance(data, dict):
        raise ValidationError("Request JSON must represent an object.")
    return dict(data)


def endpoint(
    *, name: str | None = None, description: str | None = None, **handlers: Callable[..., Any]
):
    """Build a DRF view dispatching on HTTP method and mapping PlannerError to JSON.

    Each handler is ``handler(request, **url_kwargs) -> (payload, status)`` where
    ``payload`` is the JSON string returned by an implementation method.
    """

    def make_method(handler):
        def method(self, request, *args, **kwargs):
            try:
                payload, status = handler(request, **kwargs)
                return Response(json.loads(payload), status=status)
            except PlannerError as exc:
                return error_response(exc.message, exc.status_code)
            except drf_exceptions.APIException:
                raise  # e.g. malformed JSON -> exception_handler -> 400
            except Exception:  # pragma: no cover - last-resort safety net
                logger.exception("Unhandled error")
                return error_response("Internal server error.", 500)

        return method

    attrs: dict[str, Any] = {m.lower(): make_method(fn) for m, fn in handlers.items()}
    attrs["__doc__"] = description or ""
    attrs["get_view_name"] = lambda self: name or "Endpoint"
    return type("PlannerEndpoint", (APIView,), attrs).as_view()
