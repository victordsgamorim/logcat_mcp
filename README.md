# mcp-logcat

A local MCP server that exposes Android logcat as tools for LLM clients. Pure Python with zero third-party dependencies.

## Project structure

```
mcp_logcat.py          # Server — tools, MCP handlers, dispatcher, stdio loop
config.json            # Runtime config (device, filter, log_levels)
schemas.json           # Tool definitions (loaded at startup)
utils/
├── __init__.py        # Package marker (no re-exports)
├── config.py          # Config/schema loading, constants
├── adb.py             # log(), run_adb()
├── device.py          # Serial/package/PID resolution, device timestamps
├── filter.py          # Priority and tag line filtering
└── jsonrpc.py         # Error codes, response builders
```

## Requirements

- Python 3.11+
- `adb` installed and available in PATH (or configured via `config.json`)
- An Android device or emulator connected via ADB

## Setup

### 1. Add to your MCP client

**OpenCode** (`.opencode.json` or `~/.config/opencode/config.json`):

```json
{
  "mcp": {
    "logcat": {
      "type": "local",
      "command": [
        "python3",
        "/path/to/mcp-logcat/mcp_logcat.py"
      ],
      "enabled": true
    }
  }
}
```

**Claude Desktop** (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "logcat": {
      "command": "python3",
      "args": ["/path/to/mcp-logcat/mcp_logcat.py"]
    }
  }
}
```

### 2. Verify

```bash
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' | python3 mcp_logcat.py
```

You should get a JSON-RPC response with the server info.

## Tools

### `adb_devices`

Lists all connected ADB devices.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| _(none)_ | | | |

Runs: `adb devices`

---

### `logcat_dump`

Dumps the current logcat buffer with optional filtering.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `serial` | string | no | Target a specific device by serial. Falls back through the device resolution chain (see `device` config). |
| `package` | string | no | Filter logs to a specific app by package name (e.g. `com.example.app`). Resolves the package to its PID(s) and shows only matching log lines. Use `package:mine` to auto-detect the foreground app on the device (via `dumpsys activity activities`). Falls back to `filter.default_package` from config. |
| `since` | integer | no | Only return logs from this many seconds ago (e.g. `60` for last minute, `300` for last 5 minutes). Uses the device clock so host/device drift doesn't matter. Falls back to `filter.since` from config. |
| `tags` | string[] | no | Filter logs to only show lines matching these tags (e.g. `["ActivityManager", "NetworkMonitor"]`). Matching is case-insensitive and partial — a tag filter of `Activity` matches `ActivityManager`. Falls back to `filter.tags` from config. |

Runs: `adb [-s serial] logcat -d [-T timestamp] [--pid PID]`

## Configuration

All configuration lives in `config.json` in the same directory as `mcp_logcat.py`. Every field is optional — the server works with no config file at all.

```json
{
  "device": {
    "target_device": null,
    "emulator_target_device": null,
    "adb_path": null,
    "adb_timeout": 30
  },
  "filter": {
    "since": 60,
    "default_package": "package:mine",
    "tags": []
  },
  "log_levels": {
    "verbose": true,
    "debug": true,
    "info": true,
    "warn": true,
    "error": true,
    "fatal": true
  }
}
```

### `device`

| Key | Type | Default | Description |
|-----|------|---------|-------------|
| `target_device` | string \| null | `null` | USB device serial to target by default (highest priority). When set and the device is connected, all tool calls use this device unless a `serial` argument is passed. When `null` or the device is not connected, falls through to `emulator_target_device`. |
| `emulator_target_device` | string \| null | `null` | Emulator serial to use as a fallback when `target_device` is not connected (e.g. `emulator-5554`). Only used if the emulator is actually connected. When both config devices are absent/disconnected, the server lists all connected devices and asks the user to pick one. |
| `adb_path` | string \| null | `null` | Absolute path to the `adb` binary. When `null`, the server finds `adb` from `PATH`. |
| `adb_timeout` | integer | `30` | Timeout in seconds for adb commands before they are killed. |

### `filter`

| Key | Type | Default | Description |
|-----|------|---------|-------------|
| `since` | integer \| null | `null` | Default time window for `logcat_dump`, in seconds. When set, every dump automatically returns only logs from this many seconds ago (e.g. `60` for last minute, `300` for last 5 minutes). |
| `default_package` | string \| null | `null` | Package name applied automatically to `logcat_dump` (e.g. `com.example.app`). Set to `"package:mine"` to auto-detect the foreground app on the device. |
| `tags` | string[] | `[]` | Default tag filters for `logcat_dump`. Matching is case-insensitive and partial — `"Activity"` matches `ActivityManager`. |

### `log_levels`

Controls which Android log priorities appear in the output. Set any to `false` to suppress that level. All default to `true`.

| Key | Android Level | Letter | Description |
|-----|---------------|--------|-------------|
| `verbose` | VERBOSE | V | Most detailed logging. Typically noisy framework internals. |
| `debug` | DEBUG | D | Debug messages from apps and system services. |
| `info` | INFO | I | Informational messages. Normal operational output. |
| `warn` | WARN | W | Warnings that don't prevent operation but indicate potential issues. |
| `error` | ERROR | E | Error conditions. Something failed. |
| `fatal` | FATAL | F | Fatal errors that usually cause a crash. |

**Example — show only warnings and above:**

```json
{
  "log_levels": {
    "verbose": false,
    "debug": false,
    "info": false,
    "warn": true,
    "error": true,
    "fatal": true
  }
}
```

## How it works

- Communicates via **JSON-RPC 2.0** over **stdin/stdout** (MCP stdio transport)
- Handles MCP methods: `initialize`, `tools/list`, `tools/call`
- Uses `subprocess.run` to call `adb` (never `shell=True`)
- All server debug output goes to **stderr** (stdout is protocol-only)
- Package filtering resolves the package to PID(s) via `adb shell pidof`; `package:mine` auto-detects the foreground app via `dumpsys activity activities`
- Device resolution chain: explicit serial → `target_device` (if connected) → `emulator_target_device` (if connected) → list devices for user selection → no devices error. All config devices are **verified** against `adb devices` before use.
- Time filtering computes the cutoff on the **device clock** to avoid host/device drift
- Log level filtering is applied post-capture using regex on the priority letter
- Tag filtering is applied post-capture with case-insensitive partial matching

## Protocol

The server speaks the [Model Context Protocol](https://modelcontextprotocol.io/) (version `2024-11-05`) over stdio. Any MCP-compatible client can use it.
