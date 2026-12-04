"""
One error shape for the whole API, so the mobile and web clients only need
a single piece of error-handling code:

    {"error": {"code": "...", "message": "...", "details": {...}}}
"""
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.serializers import as_serializer_error
from rest_framework.views import exception_handler


class ConflictError(exceptions.APIException):
    """A request that is well-formed but not allowed in the current state."""

    status_code = status.HTTP_409_CONFLICT
    default_detail = "The request conflicts with the current state."
    default_code = "conflict"

    def __init__(self, message=None, code=None):
        super().__init__(detail=message or self.default_detail, code=code or self.default_code)


def _first_message(details) -> str:
    """Pull one readable sentence out of DRF's nested validation errors."""
    if isinstance(details, dict):
        for key, value in details.items():
            text = _first_message(value)
            if text:
                return text if key in ("non_field_errors", "detail") else f"{key}: {text}"
    elif isinstance(details, (list, tuple)):
        for value in details:
            text = _first_message(value)
            if text:
                return text
    elif details:
        return str(details)
    return ""


def api_exception_handler(exc, context):
    if isinstance(exc, DjangoValidationError):
        exc = exceptions.ValidationError(detail=as_serializer_error(exc))

    response = exception_handler(exc, context)
    if response is None:
        return None  # unexpected error: Django returns a plain 500

    details = None
    if isinstance(exc, exceptions.ValidationError):
        code = "validation_error"
        details = response.data
        message = _first_message(details) or "Invalid input."
    elif isinstance(exc, Http404):
        code, message = "not_found", "The requested resource was not found."
    elif isinstance(exc, DjangoPermissionDenied):
        code, message = "permission_denied", "You do not have permission to perform this action."
    else:
        data = response.data if isinstance(response.data, dict) else {}
        detail = data.get("detail", getattr(exc, "detail", "Request failed."))
        code = data.get("code") or getattr(detail, "code", None) or getattr(exc, "default_code", "error")
        message = str(detail)

    response.data = {"error": {"code": str(code), "message": message, "details": details}}
    return response
