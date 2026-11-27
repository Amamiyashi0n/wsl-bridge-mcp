# wsl-bridge

Native Windows x64 direct pass-through bridge, high-priority boot daemon/broker, and built-in MCP server for **Debian WSL1** (zero external crate dependencies, single-file Rust binary).

## Features

- **Ultra-Low-Latency Loopback Broker (`v0.3.0`)**:
  - Exploits WSL1's shared `127.0.0.1` network stack (256-bit random Token auth + `TCP_NODELAY` + 5-byte binary streaming frames).
  - Eliminates per-call `wsl.exe` COM activation overhead: **~1.1ms** MCP `wsl_status`, **~4.4ms** MCP `wsl_exec`, **~10ms** MCP `wsl_bash`, **~22ms** CLI `bash.exe`.
  - Automatically falls back to direct `wsl.exe --exec` for interactive console TTYs or when `WSL_BRIDGE_NO_BROKER=1`.
- **Drop-in POSIX Shell Pass-Through (`bash.exe` / `sh.exe`)**:
  - Lossless UTF-8 argv, `--cd`, and env pass-through (CJK, Emoji, 4-byte UTF-8).
  - Raw binary `stdin`/`stdout`/`stderr` (all 256 byte values, no UTF-8 BOM, no LF/CRLF mangling).
- **Built-in Zero-Dependency MCP Server (`wsl-bridge mcp`)** & **Linux MCP Proxy (`wsl-bridge mcp-proxy`)**:
  - Supports newline JSON-RPC 2.0 and `Content-Length` framing.
  - Tools: `wsl_exec`, `wsl_bash`, `wsl_path`, `wsl_status`, `wsl_bg_start`, `wsl_bg_stop`.
  - Per-command Linux PGID isolation with automatic `SIGTERM` -> `SIGKILL` cleanup on timeout or cancellation.
- **High-Priority Boot Auto-Start (`WslBridgeDaemon`)**:
  - Starts automatically at Windows boot (`BootTrigger` + `LogonType=S4U` + `RunLevel=HighestAvailable` + `Priority=1`), **even when no user is logged on**, with `HIGH_PRIORITY_CLASS` on both supervisor and supervised WSL1 broker.

## System-Wide Integration (Machine Layer)

- **Binaries**: `C:\Program Files\wsl-bridge\` (`wsl-bridge.exe`, `bash.exe`, `sh.exe`)
- **System `PATH` (`HKLM`)**: `C:\Program Files\wsl-bridge` placed ahead of `C:\Windows\System32` so both `NT AUTHORITY\SYSTEM` services (e.g., DropbearWin SSH) and all interactive users resolve `bash` / `sh` / `wsl-bridge` to Debian WSL1.
- **System Env (`HKLM`)**: `CLAUDE_CODE_GIT_BASH_PATH=C:\Program Files\wsl-bridge\bash.exe`.
- **Shared Broker Metadata**: `C:\ProgramData\wsl-bridge\broker.json` (strict NTFS ACL: `SYSTEM`, `Administrators`, and the target WSL user only), enabling instant ~1-2ms broker access from both `SYSTEM` and user sessions.

## Cross-Compilation in Debian WSL1 (Primary Build Flow)

Install toolchain once inside Debian WSL1:

```bash
sudo apt-get install -y mingw-w64 gcc-mingw-w64-x86-64 gcc-mingw-w64-i686 binutils-mingw-w64-x86-64 rustup
rustup toolchain install stable && rustup target add x86_64-pc-windows-gnu
```

Build directly inside Debian WSL1 (verifies PE imports contain only standard Windows system DLLs):

```bash
bash scripts/build-cross.sh
```

Or build + stop daemon + deploy + restart daemon from Windows PowerShell:

```powershell
.\scripts\build-via-wsl.ps1 -Deploy
```

## High-Priority Boot Auto-Start (No User Logon Required)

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
      "command": "C:\\Program Files\\wsl-bridge\\wsl-bridge.exe",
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
      "command": "C:\\Program Files\\wsl-bridge\\wsl-bridge.exe",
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
