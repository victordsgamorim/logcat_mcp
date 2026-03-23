"""
Configuration and constants for mcp-logcat.

Loads config.json and schemas.json from the project root directory
(one level above this file). All server-wide constants are derived
from the config and exposed here.

Python 3.11+ · no third-party dependencies.
"""

from __future__ import annotations

import json
import pathlib
import sys
from typing import Any

# ---------------------------------------------------------------------------
# File loaders
# ---------------------------------------------------------------------------

# Project root is one level above this file (utils/config.py → project root).
_BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
_CONFIG_PATH = _BASE_DIR / "config.json"
_SCHEMAS_PATH = _BASE_DIR / "schemas.json"


def _load_config() -> dict[str, Any]:
    """Load config.json and return it as a dict. Returns {} if missing."""
    if not _CONFIG_PATH.is_file():
        return {}
    try:
        with _CONFIG_PATH.open() as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except (json.JSONDecodeError, OSError) as exc:
        print(f"[mcp-logcat] warning: failed to load {_CONFIG_PATH}: {exc}",
              file=sys.stderr, flush=True)
    return {}


def _load_schemas() -> list[dict[str, Any]]:
    """Load tool schemas from schemas.json. Falls back to empty list."""
    if not _SCHEMAS_PATH.is_file():
        print(f"[mcp-logcat] warning: {_SCHEMAS_PATH} not found — no tools will be registered",
              file=sys.stderr, flush=True)
        return []
    try:
        with _SCHEMAS_PATH.open() as f:
            data = json.load(f)
        if isinstance(data, list):
            return data
    except (json.JSONDecodeError, OSError) as exc:
        print(f"[mcp-logcat] warning: failed to load {_SCHEMAS_PATH}: {exc}",
              file=sys.stderr, flush=True)
    return []


CONFIG = _load_config()
TOOLS = _load_schemas()

# ---------------------------------------------------------------------------
# Server identity
# ---------------------------------------------------------------------------

SERVER_NAME = "mcp-logcat"
SERVER_VERSION = "0.1.0"
PROTOCOL_VERSION = "2024-11-05"

# ---------------------------------------------------------------------------
# Device settings
# ---------------------------------------------------------------------------

_device = CONFIG.get("device", {})
TARGET_DEVICE: str | None = _device.get("target_device")
EMULATOR_TARGET_DEVICE: str | None = _device.get("emulator_target_device")
ADB_PATH_OVERRIDE: str | None = _device.get("adb_path")
ADB_TIMEOUT: int = _device.get("adb_timeout", 30)

# ---------------------------------------------------------------------------
# Filter settings
# ---------------------------------------------------------------------------

_filter = CONFIG.get("filter", {})
DEFAULT_SINCE: int | None = _filter.get("since")
DEFAULT_PACKAGE: str | None = _filter.get("default_package")
DEFAULT_TAGS: list[str] = _filter.get("tags", [])

# ---------------------------------------------------------------------------
# Log level settings
# ---------------------------------------------------------------------------

# Maps Android log priorities to their logcat single-letter codes.
PRIORITY_MAP: dict[str, str] = {
    "verbose": "V",
    "debug": "D",
    "info": "I",
    "warn": "W",
    "error": "E",
    "fatal": "F",
}

_log_levels = CONFIG.get("log_levels", {})
ENABLED_PRIORITIES: list[str] = [
    code
    for key, code in PRIORITY_MAP.items()
    if _log_levels.get(key, True)
]

