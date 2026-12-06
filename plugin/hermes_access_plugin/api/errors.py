"""``ApiError``: an HTTP error the routes render as ``{"error": {"code", "message"}}``."""

from __future__ import annotations

from hermes_access_client.domain.access_api import ErrorBody, ErrorCode, ErrorDetail


class ApiError(Exception):
    """An API failure with its HTTP ``status``, machine ``code`` and a safe human ``message``."""

    def __init__(self, status: int, code: ErrorCode, message: str) -> None:
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code: ErrorCode = code
        self.message = message

    def body(self) -> ErrorBody:
        """The response body of this error."""
        return ErrorBody(error=ErrorDetail(code=self.code, message=self.message))
