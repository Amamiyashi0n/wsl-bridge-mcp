import base64, json, os, shutil, subprocess, sys, tempfile

DIST = r"C:\Users\Amamiya\Tools\wsl-bridge"
BRIDGE = os.path.join(DIST, "wsl-bridge.exe")
BASH = os.path.join(DIST, "bash.exe")
WSL = r"C:\Windows\System32\wsl.exe"

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

passed = 0
failed = 0

def report(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"[PASS] {name}" + (f" | {detail}" if detail else ""))
    else:
        failed += 1
        print(f"[FAIL] {name}" + (f" | {detail}" if detail else ""))

SAMPLE = "简体中文|繁體中文|日本語テスト|한국어|café|привет|🚀🔥𠀀"
SAMPLE_BYTES = SAMPLE.encode("utf-8")

# 0. Control comparison: raw wsl.exe vs wsl-bridge on Chinese Windows 10
r_raw = subprocess.run([WSL, "-d", "Debian", "-u", "amamiya", "--exec", "/usr/bin/printf", "%s", SAMPLE], capture_output=True)
r_br = subprocess.run([BRIDGE, "exec", "--", "/usr/bin/printf", "%s", SAMPLE], capture_output=True)
print(f"[INFO] raw wsl.exe UTF-8 exact? {r_raw.stdout == SAMPLE_BYTES} (raw_len={len(r_raw.stdout)} vs utf8_len={len(SAMPLE_BYTES)})")
report("1. wsl-bridge exec UTF-8 CJK/Emoji/4-byte argv", r_br.returncode == 0 and r_br.stdout == SAMPLE_BYTES, f"exact_bytes={len(r_br.stdout)}")

# 2. bash.exe -c with inline CJK/Emoji script & CJK/Emoji positional args
r = subprocess.run([BASH, "-c", f'printf "%s::%s" "{SAMPLE}" "$1"', "_", SAMPLE], capture_output=True)
exp = SAMPLE_BYTES + b"::" + SAMPLE_BYTES
report("2. bash.exe -c inline UTF-8 script + UTF-8 arg", r.returncode == 0 and r.stdout == exp, f"len={len(r.stdout)}")

# 3. Chinese/Emoji CWD & script file path
tmp_root = tempfile.mkdtemp(prefix="wslb_enc_")
zh_dir = os.path.join(tmp_root, "测试目录_日本語_🚀")
os.makedirs(zh_dir, exist_ok=True)
zh_script = os.path.join(zh_dir, "脚本_테스트.sh")
zh_file = os.path.join(zh_dir, "数据_café.txt")
with open(zh_file, "wb") as f:
    f.write(SAMPLE_BYTES + b"\nLINE2\r\n")
with open(zh_script, "wb") as f:
    f.write(b'#!/bin/bash\nprintf "PWD=%s\\n" "$(pwd)"\ncat "$1"\n')

try:
    r = subprocess.run([BASH, zh_script, os.path.basename(zh_file)], cwd=zh_dir, capture_output=True)
    out = r.stdout
    expected_tail = SAMPLE_BYTES + b"\nLINE2\r\n"
    pwd_line = out.split(b"\n", 1)[0].decode("utf-8", "replace")
    body = out.split(b"\n", 1)[1] if b"\n" in out else b""
    report("3a. bash.exe Chinese/Emoji CWD + Chinese script path",
           r.returncode == 0 and pwd_line.endswith("/测试目录_日本語_🚀") and body == expected_tail,
           f"rc={r.returncode}, pwd_ok={pwd_line.endswith('/测试目录_日本語_🚀')}, body_ok={body == expected_tail}, err={r.stderr.decode('utf-8','replace')!r}")

    r = subprocess.run([BRIDGE, "exec", "--cwd", zh_dir, "--", "/bin/pwd"], capture_output=True)
    got_pwd = r.stdout.decode("utf-8", "replace").strip()
    report("3b. exec --cwd Chinese/Emoji path",
           r.returncode == 0 and got_pwd.endswith("/测试目录_日本語_🚀"),
           f"rc={r.returncode}, got={got_pwd!r}, err={r.stderr.decode('utf-8','replace')!r}")

    # 4. Locale inside Debian WSL1
    r = subprocess.run([BASH, "-c", 'printf "LANG=%s|LC_ALL=%s|PY=%s" "$LANG" "$LC_ALL" "$(python3 -c \'import locale,sys; print(sys.getfilesystemencoding(), locale.getpreferredencoding(False))\')"'], capture_output=True)
    loc_str = r.stdout.decode("utf-8", "replace")
    report("4. Debian WSL1 locale & Python UTF-8 fs encoding",
           r.returncode == 0 and "utf-8" in loc_str.lower(),
           loc_str)

    # 5. Env UTF-8 passthrough
    env = os.environ.copy()
    env["CLAUDE_ZH_TEST"] = SAMPLE
    r5a = subprocess.run([BASH, "-c", 'printf "%s" "$CLAUDE_ZH_TEST"'], env=env, capture_output=True)
    report("5a. bash.exe WSLENV UTF-8 value", r5a.returncode == 0 and r5a.stdout == SAMPLE_BYTES,
           f"match={r5a.stdout == SAMPLE_BYTES}, got_len={len(r5a.stdout)} exp_len={len(SAMPLE_BYTES)}")

    r5b = subprocess.run([BRIDGE, "exec", "--env", f"MY_ZH={SAMPLE}", "--", "/usr/bin/printenv", "MY_ZH"], capture_output=True)
    report("5b. exec --env UTF-8 value", r5b.returncode == 0 and r5b.stdout.rstrip(b"\n") == SAMPLE_BYTES,
           f"match={r5b.stdout.rstrip(b'\n') == SAMPLE_BYTES}, got_len={len(r5b.stdout.rstrip(b'\n'))}")

    r5c = subprocess.run([BRIDGE, "exec", "--sudo", "--env", f"MY_ZH={SAMPLE}", "--", "/usr/bin/printenv", "MY_ZH"], capture_output=True)
    report("5c. exec --sudo --env UTF-8 value", r5c.returncode == 0 and r5c.stdout.rstrip(b"\n") == SAMPLE_BYTES,
           f"match={r5c.stdout.rstrip(b'\n') == SAMPLE_BYTES}")

    # 6. All 256 bytes + LF/CRLF/BOM bit-exact preservation
    all256 = bytes(range(256))
    r6a = subprocess.run([BASH, "-c", "cat"], input=all256, capture_output=True)
    report("6a. bash.exe all 256 raw byte values (0x00..0xFF)", r6a.returncode == 0 and r6a.stdout == all256, f"len={len(r6a.stdout)}")

    crlf_mix = b"a\nb\r\nc\rd\xef\xbb\xbfno_strip\n"
    r6b = subprocess.run([BRIDGE, "exec", "--", "/bin/cat"], input=crlf_mix, capture_output=True)
    report("6b. exec LF/CRLF/BOM bit-exact preservation", r6b.returncode == 0 and r6b.stdout == crlf_mix, f"len={len(r6b.stdout)}")

    # 7. MCP encoding tests
    proc = subprocess.Popen([BRIDGE, "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    def mcall(msg):
        proc.stdin.write((json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8"))
        proc.stdin.flush()
        if "id" not in msg:
            return None
        return json.loads(proc.stdout.readline().decode("utf-8"))

    mcall({"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"enc","version":"1"}}})
    mcall({"jsonrpc":"2.0","method":"notifications/initialized"})

    r7a = mcall({"jsonrpc":"2.0","id":2,"method":"tools/call","params":{
        "name":"wsl_exec",
        "arguments":{
            "program":"/usr/bin/python3",
            "args":["-c", "import os,sys; d=sys.stdin.buffer.read(); sys.stdout.buffer.write(os.getcwd().encode()+b'||'+os.environ.get('MCP_ZH','').encode()+b'||'+sys.argv[1].encode()+b'||'+d)", SAMPLE],
            "cwd": zh_dir,
            "env": {"MCP_ZH": SAMPLE},
            "stdin_base64": base64.b64encode(all256).decode("ascii"),
            "include_base64": True
        }
    }})
    p7a = json.loads(r7a["result"]["content"][0]["text"])
    raw7a = base64.b64decode(p7a.get("stdout_base64", ""))
    parts = raw7a.split(b"||", 3)
    ok7a = (
        p7a.get("exit_code") == 0
        and len(parts) == 4
        and parts[0].decode("utf-8", "replace").endswith("/测试目录_日本語_🚀")
        and parts[1] == SAMPLE_BYTES
        and parts[2] == SAMPLE_BYTES
        and parts[3] == all256
    )
    report("7a. MCP wsl_exec Chinese cwd + UTF-8 env + UTF-8 arg + 256B binary", ok7a,
           f"rc={p7a.get('exit_code')}, cwd_ok={len(parts)>=1 and parts[0].decode('utf-8','replace').endswith('/测试目录_日本語_🚀')}, env_ok={len(parts)>=2 and parts[1]==SAMPLE_BYTES}, arg_ok={len(parts)>=3 and parts[2]==SAMPLE_BYTES}, bin_ok={len(parts)==4 and parts[3]==all256}, got_cwd={parts[0].decode('utf-8','replace') if parts else ''!r}")

    r7b = mcall({"jsonrpc":"2.0","id":3,"method":"tools/call","params":{
        "name":"wsl_bash",
        "arguments":{
            "script": f'in=$(cat); printf "OUT:%s|%s" "{SAMPLE}" "$in"; printf "ERR:{SAMPLE}" >&2',
            "stdin": SAMPLE,
            "cwd": zh_dir
        }
    }})
    p7b = json.loads(r7b["result"]["content"][0]["text"])
    report("7b. MCP wsl_bash UTF-8 script/stdin/stdout/stderr",
           p7b.get("exit_code") == 0 and p7b.get("stdout") == f"OUT:{SAMPLE}|{SAMPLE}" and p7b.get("stderr") == f"ERR:{SAMPLE}",
           f"rc={p7b.get('exit_code')}, out_ok={p7b.get('stdout')==f'OUT:{SAMPLE}|{SAMPLE}'}, err_ok={p7b.get('stderr')==f'ERR:{SAMPLE}'}")

    r7c = mcall({"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"wsl_path","arguments":{"path":zh_file,"direction":"to_linux"}}})
    lpath = json.loads(r7c["result"]["content"][0]["text"])["result"]
    r7d = mcall({"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"wsl_path","arguments":{"path":lpath,"direction":"to_win"}}})
    wpath = json.loads(r7d["result"]["content"][0]["text"])["result"]
    report("7c. MCP wsl_path Chinese/Emoji roundtrip", wpath == zh_file and lpath.endswith("/测试目录_日本語_🚀/数据_café.txt"))

    proc.stdin.close()
    proc.wait(timeout=5)

    # 8. mcp-proxy UTF-8 JSON-RPC + Chinese cwd
    echo_srv = 'import sys, json, os\nfor line in sys.stdin:\n  d = json.loads(line)\n  sys.stdout.write(json.dumps({"jsonrpc":"2.0","id":d["id"],"result":{"echo":d["params"],"cwd":os.getcwd()}}, ensure_ascii=False) + "\\n")\n  sys.stdout.flush()\n'
    px = subprocess.Popen([BRIDGE, "mcp-proxy", "--cwd", zh_dir, "--", "/usr/bin/python3", "-u", "-c", echo_srv],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    req_bytes = (json.dumps({"jsonrpc":"2.0","id":10,"method":"echo","params":{"text":SAMPLE}}, ensure_ascii=False) + "\n").encode("utf-8")
    px.stdin.write(req_bytes)
    px.stdin.flush()
    resp_line = px.stdout.readline()
    px.stdin.close()
    px.wait(timeout=5)
    resp_obj = json.loads(resp_line.decode("utf-8"))
    report("8. mcp-proxy UTF-8 JSON-RPC + Chinese cwd",
           not resp_line.startswith(b"\xef\xbb\xbf") and b"\r\n" not in resp_line and resp_obj["result"]["echo"]["text"] == SAMPLE and resp_obj["result"]["cwd"].endswith("/测试目录_日本語_🚀"),
           f"cwd_ok={resp_obj['result']['cwd'].endswith('/测试目录_日本語_🚀')}, text_ok={resp_obj['result']['echo']['text']==SAMPLE}, got_cwd={resp_obj['result']['cwd']!r}")

finally:
    shutil.rmtree(tmp_root, ignore_errors=True)

print(f"\nENCODING_SUMMARY: passed={passed}, failed={failed}")
sys.exit(0 if failed == 0 else 1)
