import base64
import json
import os
import subprocess
import sys
import tempfile
import time

DIST = r"C:\Users\Amamiya\Tools\wsl-bridge"
BRIDGE = os.path.join(DIST, "wsl-bridge.exe")
BASH = os.path.join(DIST, "bash.exe")
SH = os.path.join(DIST, "sh.exe")

passed = 0
failed = 0

def check(name, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"[PASS] {name}" + (f" ({detail})" if detail else ""))
    else:
        failed += 1
        print(f"[FAIL] {name}" + (f" -> {detail}" if detail else ""))

def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, **kw)

# 1. wsl-bridge status
r = run([BRIDGE, "status"])
try:
    st = json.loads(r.stdout.decode("utf-8"))
except Exception as e:
    st = {"parse_err": str(e), "raw": r.stdout[:200]}
check("status UTF-8 JSON & amamiya + sudo",
      r.returncode == 0 and st.get("ok") is True and st.get("effective_user") == "amamiya" and st.get("sudo_nopasswd") is True,
      f"user={st.get('effective_user')}, uid={st.get('uid')}, sudo={st.get('sudo_nopasswd')}, tools={list((st.get('tools') or {}).keys())}")

# 2. wsl-bridge path
p1 = run([BRIDGE, "path", "--to-linux", r"C:\Users\Amamiya\Dev-ws"]).stdout.decode().strip()
p2 = run([BRIDGE, "path", "--to-linux", "/c/Users/Amamiya"]).stdout.decode().strip()
p3 = run([BRIDGE, "path", "--to-win", "/mnt/c/Users/Amamiya"]).stdout.decode().strip()
p4 = run([BRIDGE, "path", "--to-win", "/c/Users/Amamiya"]).stdout.decode().strip()
p5 = run([BRIDGE, "path", "--mixed", "/mnt/c/Users/Amamiya"]).stdout.decode().strip()
check("path conversions",
      p1 == "/mnt/c/Users/Amamiya/Dev-ws" and p2 == "/mnt/c/Users/Amamiya" and p3 == r"C:\Users\Amamiya" and p4 == r"C:\Users\Amamiya" and p5 == "C:/Users/Amamiya",
      f"{p1} | {p3} | {p5}")

# 3. bash.exe drop-in pass-through
r = run([BASH, "--version"])
check("bash.exe --version", r.returncode == 0 and b"GNU bash" in r.stdout, r.stdout.decode(errors="replace").splitlines()[0] if r.stdout else "")

r = run([BASH, "-c", r'printf "%s|%s|%s" "a \"b\" c" "$1" "$2"', "_", "hello & | ^ % ! world", "中文 路径"])
expected = 'a "b" c|hello & | ^ % ! world|中文 路径'.encode("utf-8")
check("bash.exe special chars, quotes & unicode", r.returncode == 0 and r.stdout == expected, repr(r.stdout.decode("utf-8", errors="replace")))

r = run([BASH, "-c", "exit 42"])
check("bash.exe exit code propagation", r.returncode == 42, f"rc={r.returncode}")

raw_bin = b"\x00\x01\x02hello\nworld\r\n\xff\xfe\x7f"
r = run([BASH, "-c", "cat"], input=raw_bin)
check("bash.exe raw binary stdio (no BOM/CRLF mangling)", r.returncode == 0 and r.stdout == raw_bin, f"len={len(r.stdout)}")

r = run([BASH, "-c", "pwd"], cwd=r"C:\Users\Amamiya\Dev-ws\repos\wsl-bridge")
check("bash.exe CWD inheritance", r.returncode == 0 and r.stdout.decode().strip() == "/mnt/c/Users/Amamiya/Dev-ws/repos/wsl-bridge", r.stdout.decode().strip())

# Windows script path auto-conversion + /c symlink + cygpath
with tempfile.NamedTemporaryFile("wb", suffix=".sh", delete=False) as tf:
    tf.write(b'#!/bin/bash\necho "ARG=$1"\necho "CYG=$(cygpath -u \'C:\\Users\\Amamiya\')"\n[ -d /c/Users/Amamiya ] && echo "SLASH_C_OK"\n')
    win_script = tf.name
try:
    r = run([BASH, win_script, "param_ok"])
    out_s = r.stdout.decode("utf-8", errors="replace")
    check("bash.exe Win script path + cygpath + /c symlink",
          r.returncode == 0 and "ARG=param_ok" in out_s and "CYG=/mnt/c/Users/Amamiya" in out_s and "SLASH_C_OK" in out_s,
          out_s.strip().replace("\n", " | "))
finally:
    os.unlink(win_script)

# >32KB long -c script + piped stdin intact
pad = "# " + ("A" * 100 + "\n") * 250  # ~25KB (exceeds 20KB staging threshold, fits Win32 32KB argv)
pad_64k = "# " + ("B" * 100 + "\n") * 650  # ~66KB for MCP JSON-RPC
long_script = pad + 'data=$(cat); printf "LONG_OK:%s" "$data"\n'
r = run([BASH, "-c", long_script], input=b"STDIN_INTACT_123")
check("bash.exe >25KB -c script staged with intact stdin",
      r.returncode == 0 and r.stdout == b"LONG_OK:STDIN_INTACT_123",
      f"script_len={len(long_script)}, out={r.stdout!r}")

# Env passthrough
env = os.environ.copy()
env["GIT_TEST_BRIDGE"] = "git_val_99"
env["CLAUDE_TEST_BRIDGE"] = "claude_val_88"
r = run([BASH, "-c", 'printf "%s|%s" "$GIT_TEST_BRIDGE" "$CLAUDE_TEST_BRIDGE"'], env=env)
check("bash.exe WSLENV passthrough", r.returncode == 0 and r.stdout == b"git_val_99|claude_val_88", r.stdout.decode())

# 4. wsl-bridge exec & passwordless sudo
r = run([BRIDGE, "exec", "--", "/usr/bin/whoami"])
check("exec whoami == amamiya", r.returncode == 0 and r.stdout.decode().strip() == "amamiya", r.stdout.decode().strip())

r = run([BRIDGE, "exec", "--sudo", "--", "/usr/bin/id", "-u"])
check("exec --sudo id -u == 0", r.returncode == 0 and r.stdout.decode().strip() == "0", r.stdout.decode().strip())

r = run([BRIDGE, "exec", "--env", "FOO=plain_val", "--", "/usr/bin/printenv", "FOO"])
check("exec --env passthrough", r.returncode == 0 and r.stdout.decode().strip() == "plain_val", r.stdout.decode().strip())

r = run([BRIDGE, "exec", "--sudo", "--env", "FOO=sudo_val", "--", "/usr/bin/printenv", "FOO"])
check("exec --sudo --env passthrough", r.returncode == 0 and r.stdout.decode().strip() == "sudo_val", r.stdout.decode().strip())

# 5. Built-in MCP server (newline JSON-RPC)
proc = subprocess.Popen([BRIDGE, "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
def mcp_call(msg):
    proc.stdin.write((json.dumps(msg) + "\n").encode("utf-8"))
    proc.stdin.flush()
    if "id" not in msg:
        return None
    line = proc.stdout.readline()
    return json.loads(line.decode("utf-8"))

resp_init = mcp_call({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}})
check("mcp initialize", resp_init["result"]["serverInfo"]["name"] == "wsl-bridge", resp_init["result"]["protocolVersion"])
mcp_call({"jsonrpc": "2.0", "method": "notifications/initialized"})

resp_ping = mcp_call({"jsonrpc": "2.0", "id": 2, "method": "ping"})
check("mcp ping", resp_ping["result"] == {})

resp_tools = mcp_call({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
tnames = [t["name"] for t in resp_tools["result"]["tools"]]
check("mcp tools/list", set(tnames) == {"wsl_exec", "wsl_bash", "wsl_path", "wsl_status", "wsl_bg_start", "wsl_bg_stop"}, str(tnames))

resp_st = mcp_call({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "wsl_status", "arguments": {}}})
st_payload = json.loads(resp_st["result"]["content"][0]["text"])
check("mcp wsl_status", st_payload["ok"] and st_payload["effective_user"] == "amamiya" and st_payload["sudo_nopasswd"])

# wsl_exec lossless binary roundtrip
b64_in = base64.b64encode(raw_bin).decode("ascii")
resp_ex = mcp_call({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {
    "name": "wsl_exec",
    "arguments": {"program": "/bin/cat", "stdin_base64": b64_in, "include_base64": True}
}})
ex_payload = json.loads(resp_ex["result"]["content"][0]["text"])
check("mcp wsl_exec lossless binary base64", ex_payload["exit_code"] == 0 and base64.b64decode(ex_payload["stdout_base64"]) == raw_bin)

# wsl_bash sudo + >40KB script
resp_sh = mcp_call({"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {
    "name": "wsl_bash",
    "arguments": {"script": pad_64k + 'printf "SUDO_UID=%s ARG1=%s" "$(id -u)" "$1"', "args": ["中文参数_ok"], "sudo": True}
}})
sh_payload = json.loads(resp_sh["result"]["content"][0]["text"])
check("mcp wsl_bash >65KB + sudo + unicode args", sh_payload["exit_code"] == 0 and sh_payload["stdout"] == "SUDO_UID=0 ARG1=中文参数_ok", sh_payload["stdout"])

# wsl_bash timeout + PGID tree cleanup
marker = "WSLB_TIMEOUT_TEST_MARKER_918273"
resp_to = mcp_call({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {
    "name": "wsl_bash",
    "arguments": {"script": f'bash -c "exec -a {marker} sleep 60" & sleep 60', "timeout_sec": 1}
}})
to_payload = json.loads(resp_to["result"]["content"][0]["text"])
time.sleep(0.4)
r_ps = run([BASH, "-c", f'pgrep -f "[{marker[0]}]{marker[1:]}" || true'])
check("mcp wsl_bash timeout + zero orphan Linux processes",
      to_payload["timed_out"] is True and r_ps.stdout.strip() == b"",
      f"timed_out={to_payload['timed_out']}, orphans={r_ps.stdout.decode().strip()!r}")

# wsl_bg_start + wsl_bg_stop
bg_marker = "WSLB_BG_TEST_MARKER_445566"
resp_bgs = mcp_call({"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {
    "name": "wsl_bg_start",
    "arguments": {"program": "/usr/bin/python3", "args": ["-c", f"import time; time.sleep(120) # {bg_marker}"]}
}})
bgs_payload = json.loads(resp_bgs["result"]["content"][0]["text"])
pgid = bgs_payload.get("pgid")
time.sleep(0.3)
alive_before = run([BASH, "-c", f'kill -0 {pgid} 2>/dev/null && echo ALIVE || echo DEAD']).stdout.decode().strip()
resp_bgk = mcp_call({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {
    "name": "wsl_bg_stop",
    "arguments": {"pgid": pgid}
}})
bgk_payload = json.loads(resp_bgk["result"]["content"][0]["text"])
alive_after = run([BASH, "-c", f'kill -0 {pgid} 2>/dev/null && echo ALIVE || echo DEAD']).stdout.decode().strip()
check("mcp wsl_bg_start & wsl_bg_stop",
      bgs_payload.get("detached") is True and alive_before == "ALIVE" and bgk_payload.get("stopped") is True and alive_after == "DEAD",
      f"pgid={pgid}, before={alive_before}, after={alive_after}")

proc.stdin.close()
proc.wait(timeout=5)
check("mcp server clean exit on EOF", proc.returncode == 0, f"rc={proc.returncode}")

# 6. Content-Length framing test on wsl-bridge mcp
proc2 = subprocess.Popen([BRIDGE, "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
body = json.dumps({"jsonrpc": "2.0", "id": 99, "method": "ping"}).encode("utf-8")
proc2.stdin.write(f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body)
proc2.stdin.flush()
hdr = proc2.stdout.readline().decode("ascii").strip()
blank = proc2.stdout.readline()
cl = int(hdr.split(":")[1].strip())
reply = json.loads(proc2.stdout.read(cl).decode("utf-8"))
proc2.stdin.close()
proc2.wait(timeout=5)
check("mcp Content-Length framing", hdr.startswith("Content-Length:") and reply["id"] == 99 and reply["result"] == {})

# 7. wsl-bridge mcp-proxy raw stdio pass-through
linux_echo_mcp = 'import sys, json\nfor line in sys.stdin:\n  d = json.loads(line)\n  sys.stdout.write(json.dumps({"jsonrpc":"2.0","id":d["id"],"result":{"echo":d["method"],"user":__import__("getpass").getuser()}}) + "\\n")\n  sys.stdout.flush()\n'
proxy = subprocess.Popen([BRIDGE, "mcp-proxy", "--", "/usr/bin/python3", "-u", "-c", linux_echo_mcp],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
proxy.stdin.write(b'{"jsonrpc":"2.0","id":7,"method":"hello_proxy"}\n')
proxy.stdin.flush()
pline = proxy.stdout.readline()
proxy.stdin.close()
proxy.wait(timeout=5)
try:
    pjson = json.loads(pline.decode("utf-8"))
except Exception as e:
    pjson = {"err": str(e), "raw": pline}
check("mcp-proxy raw JSON-RPC stdio pass-through",
      not pline.startswith(b"\xef\xbb\xbf") and b"\r\n" not in pline and pjson.get("result", {}).get("echo") == "hello_proxy" and pjson.get("result", {}).get("user") == "amamiya" and proxy.returncode == 0,
      f"reply={pjson}, rc={proxy.returncode}")

# 8. Keepalive + warm latency check
ka1 = json.loads(run([BRIDGE, "keepalive", "start"]).stdout.decode("utf-8"))
time.sleep(0.3)
t0 = time.perf_counter()
r_warm = run([BASH, "-c", "echo warm"])
warm_ms = int((time.perf_counter() - t0) * 1000)
ka2 = json.loads(run([BRIDGE, "keepalive", "stop"]).stdout.decode("utf-8"))
check("keepalive start/stop & warm latency",
      ka1.get("running") is True and r_warm.stdout.decode().strip() == "warm" and ka2.get("stopped") is True,
      f"pid={ka1.get('pid')}, warm_cmd={warm_ms}ms")

print(f"\nSUMMARY: passed={passed}, failed={failed}")
sys.exit(0 if failed == 0 else 1)
