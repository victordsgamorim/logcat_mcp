"""
Logcat line filtering utilities for mcp-logcat.

Post-capture filters for log priority levels and tag matching.

Python 3.11+ · no third-party dependencies.
"""

from __future__ import annotations

import re

from utils.config import ENABLED_PRIORITIES, PRIORITY_MAP

# ---------------------------------------------------------------------------
# Priority filtering
# ---------------------------------------------------------------------------

# Regex to extract the log priority letter from a standard logcat line.
# Format: "MM-DD HH:MM:SS.mmm  PID  TID P Tag: message"
_PRIORITY_RE = re.compile(
    r"^\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}\.\d+\s+\d+\s+\d+\s+([VDIWEF])\s"
)
_ALL_PRIORITIES = set(PRIORITY_MAP.values())


def filter_by_priority(lines: list[str]) -> list[str]:
    """Remove log lines whose priority is disabled in config.log_levels."""
    enabled = set(ENABLED_PRIORITIES)
    if enabled == _ALL_PRIORITIES:
        return lines  # nothing to filter
    result: list[str] = []
    for line in lines:
        m = _PRIORITY_RE.match(line)
        if m is None:
            # Keep non-logcat lines (headers like "--- beginning of main").
            result.append(line)
            continue
        if m.group(1) in enabled:
            result.append(line)
    return result


# ---------------------------------------------------------------------------
# Tag filtering
# ---------------------------------------------------------------------------

# Regex to extract the tag from a standard logcat line.
# Format: "MM-DD HH:MM:SS.mmm  PID  TID P Tag: message"
_TAG_RE = re.compile(
    r"^\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}\.\d+\s+\d+\s+\d+\s+[VDIWEF]\s+(.+?):\s"
)


def filter_by_tags(lines: list[str], tags: list[str]) -> list[str]:
    """Keep only log lines whose tag matches one of *tags*.

    Tag matching is case-insensitive and partial.  Non-logcat lines
    (headers) are kept.  An empty *tags* list means no filtering.
    """
    if not tags:
        return lines
    tags_lower = [t.lower() for t in tags]
    result: list[str] = []
    for line in lines:
        m = _TAG_RE.match(line)
        if m is None:
            result.append(line)
            continue
        tag = m.group(1).strip().lower()
        if any(t in tag for t in tags_lower):
            result.append(line)
    return result
