#!/usr/bin/env python3
"""Oráculo real do gateway OpenCode via proxy local do Rune (127.0.0.1:18120).

Só o CLI serve de teste: curl direto no gateway devolve 429 (FreeUsageLimitError)
até de IP limpo. Este script roda o mesmo `opencode-cli run` que o app usa.

Uso:
    python scripts/probe-route.py
    python scripts/probe-route.py --proxy http://127.0.0.1:18120 --timeout 50

Saída: OK (pong) / LIMITED (bucket do IP queimado) / TIMEOUT / OTHER.
Exit code 0 somente quando OK.
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
MODEL = "opencode/deepseek-v4.1-flash-free"
PROMPT = "Reply with exactly: pong"


def clean_env():
    return {k: v for k, v in os.environ.items()
            if k.upper() not in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY")}


def find_cli():
    base = os.path.join(clean_env().get("APPDATA", os.path.expanduser("~/AppData/Roaming")),
                        "rune-opencode", "cli")
    cands = glob.glob(os.path.join(base, "*", "opencode-cli.exe"))
    if cands:
        return max(cands, key=os.path.getmtime)
    for name in ("opencode-cli.exe", "opencode-cli", "opencode"):
        p = shutil.which(name)
        if p:
            return p
    return None


def exit_ip_via(proxy):
    try:
        op = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
        with op.open("https://api.ipify.org", timeout=8) as r:
            ip = r.read().decode("ascii", "replace").strip()
        return ip if len(ip) < 60 else ""
    except Exception:
        return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--proxy", default="http://127.0.0.1:18120")
    ap.add_argument("--timeout", type=int, default=50)
    args = ap.parse_args()

    cli = find_cli()
    if not cli:
        print("ERRO: opencode-cli.exe nao encontrado (Rune instalado?)")
        sys.exit(2)
    print("CLI:", cli)
    print("proxy:", args.proxy, "| exit IP via proxy:", exit_ip_via(args.proxy) or "<sem resposta>")

    probe_dir = os.path.join(tempfile.gettempdir(), "opencode", "cli_probe")
    os.makedirs(probe_dir, exist_ok=True)
    env = clean_env()
    env["HTTPS_PROXY"] = args.proxy
    env["HTTP_PROXY"] = args.proxy
    t0 = time.time()
    try:
        p = subprocess.run(
            [cli, "run", "--model", MODEL, "--format", "json", "--title", "cli-probe", PROMPT],
            capture_output=True, text=True, timeout=args.timeout, encoding="utf-8",
            errors="replace", env=env, cwd=probe_dir)
    except subprocess.TimeoutExpired:
        print(f"TIMEOUT ({args.timeout}s) — a rota nao respondeu")
        sys.exit(3)

    out = p.stdout or ""
    err = p.stderr or ""
    took = round(time.time() - t0, 1)
    text = ""
    for line in out.splitlines():
        try:
            ev = json.loads(line)
            if ev.get("type") == "text":
                text = (ev.get("part") or {}).get("text", "")
        except Exception:
            pass
    if "FreeUsageLimitError" in out + err or "Free usage limit" in out + err:
        verdict, code = "LIMITED", 1
        print(f"LIMITED ({took}s) — este IP ja gastou o bucket do dia. O Rune precisa rotacionar.")
    elif text.strip():
        verdict, code = "OK", 0
        print(f"OK ({took}s): {text.strip()[:60]}")
    else:
        verdict, code = "OTHER", 4
        tail = (err or out).strip().splitlines()[-3:]
        print(f"OTHER rc={p.returncode} ({took}s): " + " | ".join(tail)[-300:])
    print("resultado:", verdict)
    sys.exit(code)


if __name__ == "__main__":
    main()
