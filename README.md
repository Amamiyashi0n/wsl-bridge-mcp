# wsl-bridge

Native Windows x64 direct pass-through bridge, high-priority boot daemon, and built-in MCP server for **Debian WSL1** (zero external crate dependencies, single-file Rust binary).

## Features

- **Drop-in POSIX Shell Pass-Through (`bash.exe` / `sh.exe`)**:
  - Direct Win32 `CreateProcessW` pass-through to `wsl.exe -d Debian -u amamiya --exec` (no `cmd.exe` or PowerShell re-quoting).
  - Lossless UTF-8 argv & `--cd` pass-through (automatic pure-ASCII Base64 Perl trampoline for non-ASCII args, bypassing Windows 10 Inbox `wsl.exe` CP936/ANSI mangling).
  - Raw binary `stdin`/`stdout`/`stderr` pass-through (no UTF-8 BOM, no LF/CRLF conversion).
  - Automatic CWD inheritance, Windows drive script path conversion (`C:\...` -> `/mnt/c/...`), `>20KB` `-c` script auto-staging with intact `stdin`, and cached `WSLENV` whitelisted env forwarding.
- **Structured CLI Execution (`wsl-bridge exec`)**:
  - Exact argv pass-through, `--cwd`, `--env K=V`, and `--sudo` (passwordless `sudo -n`).
- **Built-in Zero-Dependency MCP Server (`wsl-bridge mcp`)**:
  - Supports both newline-delimited JSON-RPC 2.0 and `Content-Length` stdio framing.
  - Tools: `wsl_exec`, `wsl_bash`, `wsl_path`, `wsl_status`, `wsl_bg_start`, `wsl_bg_stop`.
  - Per-command Linux PGID isolation (`setsid -w`) with automatic `SIGTERM` -> `SIGKILL` process-tree cleanup on timeout or `notifications/cancelled`.
- **WSL1 Linux MCP Proxy (`wsl-bridge mcp-proxy`)**:
  - Zero-pollution binary stdio pass-through for any MCP server installed inside Debian WSL1 (non-login `--exec`, clean EOF/PGID teardown).
- **High-Priority Boot Supervisor Daemon (`wsl-bridge daemon`)**:
  - Runs at **system boot even with no user logged on** via Task Scheduler (`BootTrigger` + `LogonType=S4U` + `RunLevel=HighestAvailable` + `Priority=1`), plus sets `HIGH_PRIORITY_CLASS` directly on both supervisor and supervised WSL1 keepalive process.
  - Uses Win32 `WaitForSingleObject` event-driven waiting (0% idle CPU, instant wakeup) and auto-restarts with exponential backoff if WSL1 stops.

## Build (Speed-Optimized Native)

```powershell
$env:RUSTFLAGS = "-C target-cpu=native"
cargo build --release
```

Copy `target\release\wsl-bridge.exe` into `C:\Users\Amamiya\Tools\wsl-bridge\` as `wsl-bridge.exe`, `bash.exe`, and `sh.exe`.

## High-Priority Auto-Start at System Boot (No User Logon Required)

```powershell
# Install and start immediately (run elevated as target Windows user)
.\scripts\install-autostart.ps1

# Uninstall
.\scripts\uninstall-autostart.ps1
```

## MCP Configuration

### Built-in Debian WSL1 MCP Server

```json
{
  "mcpServers": {
    "wsl-bridge": {
      "command": "C:\\Users\\Amamiya\\Tools\\wsl-bridge\\wsl-bridge.exe",
      "args": ["mcp"]
    }
  }
}
```

### Proxy an MCP Server Inside Debian WSL1

```json
{
  "mcpServers": {
    "linux-mcp": {
      "command": "C:\\Users\\Amamiya\\Tools\\wsl-bridge\\wsl-bridge.exe",
      "args": ["mcp-proxy", "--cwd", "C:\\Users\\Amamiya\\Dev-ws", "--", "/usr/bin/python3", "/home/amamiya/server.py"]
    }
  }
}
```

## Verification

```powershell
python verify_wsl_bridge.py
python test_encoding.py
```
