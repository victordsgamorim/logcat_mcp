"""
JSON-RPC 2.0 response builders for mcp-logcat.

Standard error codes and helper functions for constructing
success and error responses.

Python 3.11+ · no third-party dependencies.
"""

from __future__ import annotations

from typing import Any

# ---------------------------------------------------------------------------
# Standard JSON-RPC error codes
# ---------------------------------------------------------------------------

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

# ---------------------------------------------------------------------------
# Response builders
# ---------------------------------------------------------------------------


def jsonrpc_ok(id: int | str | None, result: Any) -> dict:
    """Build a JSON-RPC success response."""
    return {"jsonrpc": "2.0", "id": id, "result": result}


def jsonrpc_error(id: int | str | None, code: int, message: str, data: Any = None) -> dict:
    """Build a JSON-RPC error response."""
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": id, "error": err}
