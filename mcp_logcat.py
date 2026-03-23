#!/usr/bin/env python3
"""
MCP server for Android logcat.

Exposes adb logcat operations as MCP tools over stdio transport.
Communicates via JSON-RPC 2.0 on stdin/stdout.
All debug output goes to stderr.

Python 3.11+ · no third-party dependencies.
"""

from __future__ import annotations

import json
import sys
from typing import Any

from utils.adb import log, run_adb
from utils.config import (
    DEFAULT_PACKAGE,
    DEFAULT_SINCE,
    DEFAULT_TAGS,
    PROTOCOL_VERSION,
    SERVER_NAME,
    SERVER_VERSION,
    TOOLS,
)
from utils.device import (
    device_timestamp_since,
    resolve_package,
    resolve_pids,
    resolve_serial,
)
from utils.filter import filter_by_priority, filter_by_tags
from utils.jsonrpc import (
    INTERNAL_ERROR,
    INVALID_PARAMS,
    INVALID_REQUEST,
    METHOD_NOT_FOUND,
    PARSE_ERROR,
    jsonrpc_error,
    jsonrpc_ok,
)


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------


def _tool_adb_devices() -> str:
    output = run_adb(["devices"])
    return output.strip()


def _tool_logcat_dump(
    serial: str | None = None,
    package: str | None = None,
    since: int | None = None,
    tags: list[str] | None = None,
) -> str:
    args: list[str] = []
    if serial:
        args.extend(["-s", serial])
    args.extend(["logcat", "-d"])

    # Time-based filter — compute device-side cutoff timestamp.
    if since and since > 0:
        ts = device_timestamp_since(since, serial=serial)
        args.extend(["-T", ts])

    # Filter by package — resolve to PID(s) and pass --pid for each.
    if package:
        pids = resolve_pids(package, serial=serial)
        if not pids:
            return f"No running process found for package '{package}'."
        for pid in pids:
            args.extend(["--pid", pid])

    output = run_adb(args, timeout=60)

    lines = output.splitlines()
    lines = filter_by_priority(lines)
    lines = filter_by_tags(lines, tags or [])

    result = "\n".join(lines)
    return result


# ---------------------------------------------------------------------------
# Tool dispatcher
# ---------------------------------------------------------------------------


def _dispatch_tool(name: str, arguments: dict[str, Any]) -> str:
    """Call a tool by name and return plain-text output."""
    if name == "adb_devices":
        return _tool_adb_devices()

    if name == "logcat_dump":
        serial = resolve_serial(arguments.get("serial"))
        package_raw = arguments.get("package") or DEFAULT_PACKAGE
        package = resolve_package(package_raw, serial=serial)
        since_raw = arguments.get("since")
        since: int | None = int(since_raw) if since_raw is not None else DEFAULT_SINCE
        tags = arguments.get("tags") or DEFAULT_TAGS
        return _tool_logcat_dump(
            serial=serial, package=package, since=since,
            tags=tags,
        )

    raise ValueError(f"Unknown tool: {name}")


# ---------------------------------------------------------------------------
# MCP method handlers
# ---------------------------------------------------------------------------

_SERVER_INSTRUCTIONS = (
    "You have access to Android logcat and device tools. "
    "When the user asks about logs, crashes, errors, or app behavior on their device, "
    "use logcat_dump to fetch recent logs. Use the 'package' parameter to scope to "
    "a specific app, or omit it to use the configured default (which may be 'package:mine' "
    "to auto-detect the foreground app). "
    "If the output is too noisy, try adding 'since', 'tags', or a specific 'package' to reduce noise. "
    "When investigating memory issues, look for tags like 'ActivityManager', 'LowMemoryKiller', "
    "'am_proc_died', 'am_low_memory', and GC-related tags ('art', 'GC'). "
    "Lines with priority E (error) or F (fatal) are the most critical — start there when diagnosing problems. "
    "DEVICE RESOLUTION: The server auto-resolves devices in this priority: "
    "1) explicit 'serial' argument, 2) USB target_device from config (if connected), "
    "3) emulator_target_device from config (if connected), 4) list available devices for user to pick. "
    "If the tool returns an error listing available devices, present those devices as choices to the "
    "user (always include 'None' as the last option). If the user picks a device, retry the tool call "
    "with that serial. If they pick 'None', tell them no device was selected. "
    "If the error says 'No devices connected', inform the user that no Android devices are available."
)


def _handle_initialize(id: int | str | None, _params: dict) -> dict:
    return jsonrpc_ok(
        id,
        {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {
                "tools": {},
            },
            "serverInfo": {
                "name": SERVER_NAME,
                "version": SERVER_VERSION,
            },
            "instructions": _SERVER_INSTRUCTIONS,
        },
    )


def _handle_tools_list(id: int | str | None, _params: dict) -> dict:
    return jsonrpc_ok(id, {"tools": TOOLS})


def _handle_tools_call(id: int | str | None, params: dict) -> dict:
    name = params.get("name")
    if not name or not isinstance(name, str):
        return jsonrpc_error(id, INVALID_PARAMS, "Missing or invalid tool name.")

    arguments = params.get("arguments", {})
    if not isinstance(arguments, dict):
        return jsonrpc_error(id, INVALID_PARAMS, "arguments must be an object.")

    try:
        text = _dispatch_tool(name, arguments)
        return jsonrpc_ok(
            id,
            {
                "content": [{"type": "text", "text": text}],
            },
        )
    except ValueError as exc:
        return jsonrpc_error(id, METHOD_NOT_FOUND, str(exc))
    except RuntimeError as exc:
        return jsonrpc_ok(
            id,
            {
                "content": [{"type": "text", "text": f"Error: {exc}"}],
                "isError": True,
            },
        )


_HANDLERS: dict[str, Any] = {
    "initialize": _handle_initialize,
    "tools/list": _handle_tools_list,
    "tools/call": _handle_tools_call,
}


# ---------------------------------------------------------------------------
# Message processing
# ---------------------------------------------------------------------------


def _process_message(raw: str) -> dict | None:
    """Parse one JSON-RPC message and return a response (or None for notifications)."""
    try:
        msg = json.loads(raw)
    except json.JSONDecodeError as exc:
        return jsonrpc_error(None, PARSE_ERROR, f"JSON parse error: {exc}")

    if not isinstance(msg, dict):
        return jsonrpc_error(None, INVALID_REQUEST, "Request must be a JSON object.")

    # Notifications have no id – we must not reply.
    msg_id = msg.get("id")
    method = msg.get("method", "")

    # The initialized notification and notifications/cancelled are fire-and-forget.
    if msg_id is None:
        log(f"notification: {method}")
        return None

    if method not in _HANDLERS:
        return jsonrpc_error(msg_id, METHOD_NOT_FOUND, f"Unknown method: {method}")

    params = msg.get("params", {})
    if not isinstance(params, dict):
        params = {}

    try:
        return _HANDLERS[method](msg_id, params)
    except Exception as exc:
        log(f"internal error handling {method}: {exc}")
        return jsonrpc_error(msg_id, INTERNAL_ERROR, str(exc))


# ---------------------------------------------------------------------------
# Stdio transport
# ---------------------------------------------------------------------------


def _write(response: dict) -> None:
    """Write a JSON-RPC response to stdout."""
    data = json.dumps(response)
    sys.stdout.write(data + "\n")
    sys.stdout.flush()


def _main_loop() -> None:
    """Read JSON-RPC messages from stdin, one per line, and respond on stdout."""
    log("server started – waiting for messages on stdin")

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue

        log(f"<-- {line[:200]}")
        response = _process_message(line)
        if response is not None:
            out = json.dumps(response)
            log(f"--> {out[:200]}")
            _write(response)

    log("stdin closed – shutting down")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    try:
        _main_loop()
    except KeyboardInterrupt:
        log("interrupted")
        sys.exit(0)
    except BrokenPipeError:
        log("broken pipe")
        sys.exit(0)
