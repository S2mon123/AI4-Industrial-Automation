"""Stable error envelopes shared by CLI, MCP, and native workers."""

from typing import Any


class BridgeError(Exception):
    def __init__(
        self, code: str, message: str, *, retryable: bool = False, details: dict | None = None
    ):
        super().__init__(message)
        self.code = code
        self.retryable = retryable
        self.details = details or {}

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": str(self),
            "retryable": self.retryable,
            "details": self.details,
        }


def native_error(exc: Exception) -> BridgeError:
    code = getattr(exc, "code", None)
    if isinstance(code, int) and 3000 <= code < 4000:
        category = "LICENSE_ERROR"
    elif code == 4002:
        category = "DATABASE_BUSY"
    elif code == 7000:
        category = "SESSION_EXPIRED"
    else:
        category = "NATIVE_ERROR"
    return BridgeError(
        category,
        str(exc),
        details={"native_code": code, "exception_type": type(exc).__name__},
    )
