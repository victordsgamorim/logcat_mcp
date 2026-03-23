"""
ADB command execution utilities for mcp-logcat.

Provides the stderr logger and a safe ``run_adb`` wrapper around
``subprocess.run`` (never ``shell=True``).

Python 3.11+ · no third-party dependencies.
"""

from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys

from utils.config import ADB_PATH_OVERRIDE, ADB_TIMEOUT, SERVER_NAME


def log(msg: str) -> None:
    """Log a message to stderr (stdout is reserved for the protocol)."""
    print(f"[{SERVER_NAME}] {msg}", file=sys.stderr, flush=True)


def _adb_path() -> str:
    """Resolve the path to the ``adb`` binary."""
    if ADB_PATH_OVERRIDE:
        if pathlib.Path(ADB_PATH_OVERRIDE).is_file():
            return ADB_PATH_OVERRIDE
        raise RuntimeError(
            f"Configured adb_path not found: {ADB_PATH_OVERRIDE}"
        )
    path = shutil.which("adb")
    if path is None:
        raise RuntimeError(
            "adb not found in PATH. Install Android platform-tools and ensure "
            "adb is accessible, or set adb_path in config.json."
        )
    return path


def run_adb(args: list[str], timeout: int | None = None) -> str:
    """Run an adb command and return its stdout.

    Raises ``RuntimeError`` with a descriptive message on failure.
    """
    if timeout is None:
        timeout = ADB_TIMEOUT
    adb = _adb_path()
    cmd = [adb, *args]
    log(f"exec: {' '.join(cmd)}")
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"adb command timed out after {timeout}s: {' '.join(cmd)}"
        ) from exc
    except OSError as exc:
        raise RuntimeError(f"Failed to execute adb: {exc}") from exc

    if result.returncode != 0:
        stderr = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(
            f"adb exited with code {result.returncode}: {stderr or '(no output)'}"
        )
    return result.stdout.decode("utf-8", errors="replace")
