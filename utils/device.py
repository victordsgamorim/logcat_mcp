"""
Device resolution utilities for mcp-logcat.

Handles the serial fallback chain, package/PID resolution,
foreground app detection, and device-clock timestamp computation.

Python 3.11+ · no third-party dependencies.
"""

from __future__ import annotations

from utils.adb import log, run_adb
from utils.config import EMULATOR_TARGET_DEVICE, TARGET_DEVICE


# ---------------------------------------------------------------------------
# Device listing
# ---------------------------------------------------------------------------


def list_connected_devices() -> list[dict[str, str]]:
    """Return a list of connected devices as dicts with 'serial' and 'state' keys."""
    output = run_adb(["devices"], timeout=10)
    devices: list[dict[str, str]] = []
    for line in output.strip().splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2:
            devices.append({"serial": parts[0], "state": parts[1]})
    return devices


# ---------------------------------------------------------------------------
# Serial resolution (fallback chain)
# ---------------------------------------------------------------------------


def _is_device_connected(serial: str, ready: list[dict[str, str]]) -> bool:
    """Check if *serial* appears in the list of ready devices."""
    return any(d["serial"] == serial for d in ready)


def resolve_serial(explicit: str | None) -> str:
    """Return the serial to use with the following fallback chain:

    1. Explicit ``serial`` argument passed in the tool call.
    2. ``device.target_device`` from config.json (USB device) — **verified** against
       connected devices before use.
    3. ``device.emulator_target_device`` from config.json — **verified** against
       connected devices before use.
    4. Query ``adb devices`` — if devices found, raise with a device list so
       the LLM client can ask the user to pick one (always includes "None").
    5. No devices at all — raise with a "no connected device" message.
    """
    # 1. Explicit argument — trust it, let ADB fail if wrong.
    if explicit:
        return explicit

    # Fetch connected devices once for steps 2–5.
    devices = list_connected_devices()
    ready = [d for d in devices if d["state"] == "device"]

    # 2. Config target_device (USB) — use only if actually connected.
    if TARGET_DEVICE:
        if _is_device_connected(TARGET_DEVICE, ready):
            log(f"using target_device from config: {TARGET_DEVICE}")
            return TARGET_DEVICE
        log(f"target_device '{TARGET_DEVICE}' not connected, falling through")

    # 3. Config emulator_target_device — use only if actually connected.
    if EMULATOR_TARGET_DEVICE:
        if _is_device_connected(EMULATOR_TARGET_DEVICE, ready):
            log(f"using emulator_target_device from config: {EMULATOR_TARGET_DEVICE}")
            return EMULATOR_TARGET_DEVICE
        log(f"emulator_target_device '{EMULATOR_TARGET_DEVICE}' not connected, falling through")

    # 4. Devices available — list them so the LLM client can ask the user.
    if ready:
        lines = ["Multiple devices connected. Ask the user which device to use:"]
        lines.append("")
        for i, d in enumerate(ready, 1):
            lines.append(f"  {i}. {d['serial']}")
        lines.append(f"  {len(ready) + 1}. None")
        lines.append("")
        lines.append(
            "Present these options to the user. If the user picks 'None', "
            "respond that no device was selected and no logcat can be retrieved."
        )
        raise RuntimeError("\n".join(lines))

    # 5. No devices at all.
    raise RuntimeError("No devices connected.")


# ---------------------------------------------------------------------------
# Package / PID resolution
# ---------------------------------------------------------------------------


def resolve_foreground_package(serial: str | None = None) -> str | None:
    """Return the package name of the foreground (top resumed) activity.

    Queries ``dumpsys activity activities`` and looks for the
    ``topResumedActivity`` line.  Returns ``None`` when no foreground app
    can be determined.
    """
    base: list[str] = []
    if serial:
        base.extend(["-s", serial])

    try:
        output = run_adb(
            [*base, "shell", "dumpsys", "activity", "activities"],
            timeout=10,
        )
    except RuntimeError:
        return None

    for line in output.splitlines():
        line = line.strip()
        if "topResumedActivity=" not in line:
            continue
        # Format: topResumedActivity=ActivityRecord{... u0 com.pkg/com.pkg.Activity t...}
        parts = line.split()
        for part in parts:
            if "/" in part and not part.startswith("{"):
                return part.split("/")[0]
    return None


def resolve_package(package: str | None, serial: str | None = None) -> str | None:
    """Resolve a package value — handles 'package:mine' magic."""
    if package == "package:mine":
        resolved = resolve_foreground_package(serial=serial)
        if resolved:
            log(f"package:mine resolved to '{resolved}'")
        return resolved
    return package


def resolve_pids(package: str, serial: str | None = None) -> list[str]:
    """Return a list of PID strings for *package* on the device.

    Uses ``adb shell pidof`` which may return multiple PIDs separated by
    spaces.  Returns an empty list when the package is not running.
    """
    base: list[str] = []
    if serial:
        base.extend(["-s", serial])

    # pidof returns the PID(s) on stdout, exit-code 1 when not found.
    try:
        output = run_adb([*base, "shell", "pidof", package], timeout=10)
    except RuntimeError:
        # Package not running — not an error, just no PIDs.
        return []

    pids = output.strip().split()
    return [p for p in pids if p.isdigit()]


# ---------------------------------------------------------------------------
# Device timestamp
# ---------------------------------------------------------------------------


def device_timestamp_since(seconds_ago: int, serial: str | None = None) -> str:
    """Return a logcat-compatible timestamp N seconds in the past on the *device* clock.

    The device clock may differ from the host, so we ask the device for its
    current epoch and subtract locally.  Returns format ``MM-DD HH:MM:SS.000``.
    """
    base: list[str] = []
    if serial:
        base.extend(["-s", serial])

    epoch_str = run_adb(
        [*base, "shell", "date", "+%s"], timeout=10
    ).strip()

    try:
        device_epoch = int(epoch_str)
    except ValueError as exc:
        raise RuntimeError(
            f"Could not read device clock (got '{epoch_str}')"
        ) from exc

    target_epoch = device_epoch - seconds_ago

    # Toybox date on Android needs @epoch and format as a single shell string.
    ts = run_adb(
        [*base, "shell", f"date -d @{target_epoch} '+%m-%d %H:%M:%S.000'"],
        timeout=10,
    ).strip()
    return ts
