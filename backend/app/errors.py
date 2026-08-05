"""Domain error taxonomy — the single source for the API error format (API_SPEC §3).

Service and repository code raises these; a global handler (main.py) turns them into the
one response shape {code, message, details, request_id}. Keeping the mapping here means no
route ever hand-builds an error body, so the format stays consistent everywhere.
"""

from typing import Any


class AppError(Exception):
    """Base for every expected, client-facing error. `code` and `status_code` drive the
    HTTP response; the message is safe to show a user (never a stack trace or prompt)."""

    code: str = "INTERNAL_ERROR"
    status_code: int = 500
    default_message: str = "Something went wrong."

    def __init__(self, message: str | None = None, *, details: Any = None) -> None:
        self.message = message or self.default_message
        self.details = details
        super().__init__(self.message)


class UnauthorizedError(AppError):
    code = "UNAUTHORIZED"
    status_code = 401
    default_message = "Authentication required."


class ForbiddenError(AppError):
    code = "FORBIDDEN"
    status_code = 403
    default_message = "You do not have access to this resource."


class ValidationError(AppError):
    code = "VALIDATION_ERROR"
    status_code = 422
    default_message = "The request is invalid."


class NotFoundError(AppError):
    code = "RESOURCE_NOT_FOUND"
    status_code = 404
    default_message = "Resource not found."


class ConversationNotFoundError(NotFoundError):
    # A non-owner lookup returns this same error as a genuinely missing row, so ownership
    # never leaks the existence of another user's conversation (design doc §5, ADR-0010).
    code = "CONVERSATION_NOT_FOUND"
    default_message = "Conversation not found."
