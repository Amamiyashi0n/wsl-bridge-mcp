# wsl-bridge

Native Windows x64 direct pass-through bridge and built-in MCP server for **Debian WSL1** (zero external crate dependencies, single-file Rust binary).

## Features

- **Drop-in POSIX Shell Pass-Through (`bash.exe` / `sh.exe`)**:
  - Direct Win32 `CreateProcessW` pass-through to `wsl.exe -d Debian -u amamiya --exec` (no `cmd.exe` or PowerShell re-quoting).
  - Lossless UTF-8 argv pass-through (automatic pure-ASCII Base64 Perl trampoline when non-ASCII args are present, bypassing Windows 10 Inbox `wsl.exe` CP936/ANSI argv mangling).
  - Raw binary `stdin`/`stdout`/`stderr` pass-through (no UTF-8 BOM, no LF/CRLF conversion).
  - Automatic CWD inheritance, Windows drive script path conversion (`C:\...` -> `/mnt/c/...`), `>20KB` `-c` script auto-staging with intact `stdin`, and safe `WSLENV` whitelisted env forwarding.
- **Structured CLI Execution (`wsl-bridge exec`)**:
  - Exact argv pass-through, `--cwd`, `--env K=V`, and `--sudo` (passwordless `sudo -n`).
- **Built-in Zero-Dependency MCP Server (`wsl-bridge mcp`)**:
  - Supports both newline-delimited JSON-RPC 2.0 and `Content-Length` stdio framing.
  - Tools: `wsl_exec`, `wsl_bash`, `wsl_path`, `wsl_status`, `wsl_bg_start`, `wsl_bg_stop`.
  - Per-command Linux PGID isolation (`setsid -w`) with automatic `SIGTERM` -> `SIGKILL` process-tree cleanup on timeout or `notifications/cancelled`.
- **WSL1 Linux MCP Proxy (`wsl-bridge mcp-proxy`)**:
  - Zero-pollution binary stdio pass-through for any MCP server installed inside Debian WSL1 (non-login `--exec`, clean EOF/PGID teardown).
- **Lightweight Keepalive (`wsl-bridge keepalive`)**:
  - Detached keepalive (`CreateProcessW` with `bInheritHandles=FALSE`) to keep Debian WSL1 warm without leaking caller stdio pipes.

## Build & Deploy

```powershell
cargo build --release
```

Copy `target\release\wsl-bridge.exe` into your tools directory (e.g. `C:\Users\Amamiya\Tools\wsl-bridge\`) as:
- `wsl-bridge.exe`
- `bash.exe`
- `sh.exe`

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

## Environment Variables

- `WSL_BRIDGE_DISTRO`: Target WSL distro name (default: `Debian`)
- `WSL_BRIDGE_USER`: Target Linux user (default: `amamiya`)
- `WSL_BRIDGE_ENV_PASSTHROUGH`: Additional comma/semicolon/colon-separated env var names to forward via `WSLENV`

## Verification

```powershell
python verify_wsl_bridge.py
```
