#!/usr/bin/env python3
r"""Rune / OpenCode Infinite backup — salva configs, rotas, listas de proxies e chats.

Uso:
    python rune-backup.py                 # cria backup em .\rune-backup\rune-YYYYMMDD-HHMMSS
    python rune-backup.py --dest D:\MeuBackup
    python rune-backup.py --no-zip        # só pasta (sem zip)
    python rune-backup.py --with-cli      # inclui o opencode-cli.exe (~250 MB, baixável de novo)
"""
import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import zipfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HOME = os.path.expanduser("~")
APPDATA = os.environ.get("APPDATA", os.path.join(HOME, "AppData", "Roaming"))
LOCALAPPDATA = os.environ.get("LOCALAPPDATA", os.path.join(HOME, "AppData", "Local"))

RUNE_APPDATA = os.path.join(APPDATA, "rune-opencode")
OPENCODE_SHARE = os.path.join(HOME, ".local", "share", "opencode")
OPENCODE_CONFIG = os.path.join(HOME, ".config", "opencode")
LANTERN_APP = os.path.join(APPDATA, "org.getlantern", "lantern")
WINDSCRIBE_APP = os.path.join(APPDATA, "Windscribe")
PSIPHON_DIR = os.path.join(LOCALAPPDATA, "Programs", "Psiphon3")


def running(names):
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=15).stdout
    except Exception:
        return []
    low = out.lower()
    return [n for n in names if ('"' + n.lower() + '",') in low or ("," + n.lower() + ",") in low]


def copy_tree(src, dst, skip_names=(), min_free=0):
    if not os.path.isdir(src):
        return 0
    total = 0
    for dp, dn, fn in os.walk(src):
        dn[:] = [d for d in dn if d not in skip_names]
        for f in fn:
            sp = os.path.join(dp, f)
            rel = os.path.relpath(sp, src)
            tp = os.path.join(dst, rel)
            os.makedirs(os.path.dirname(tp), exist_ok=True)
            shutil.copy2(sp, tp)
            total += os.path.getsize(tp)
    return total


def copy_file(src, dst):
    if not os.path.exists(src):
        return 0
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)
    return os.path.getsize(dst)


def sqlite_backup(src, dst):
    """Cópia consistente de um DB SQLite comum via backup API."""
    if not os.path.exists(src):
        return 0
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.exists(dst):
        os.remove(dst)
    con = sqlite3.connect("file:" + src.replace("\\", "/") + "?mode=ro", uri=True, timeout=10)
    try:
        out = sqlite3.connect(dst)
        with out:
            con.backup(out)
        out.close()
    finally:
        con.close()
    return os.path.getsize(dst)


def raw_db_copy(src, dst):
    """Copia DB + WAL/SHM como estão (para DBs que usam tokenizer próprio do app)."""
    total = 0
    for suf in ("", "-wal", "-shm"):
        s = src + suf
        if os.path.exists(s):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(s, dst + suf)
            total += os.path.getsize(dst + suf)
    return total


def main():
    ap = argparse.ArgumentParser()
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument("--dest", default=os.path.join(repo_root, "rune-backup"))
    ap.add_argument("--no-zip", action="store_true")
    ap.add_argument("--with-cli", action="store_true")
    args = ap.parse_args()

    stamp = time.strftime("%Y%m%d-%H%M%S")
    out = os.path.join(args.dest, "rune-" + stamp)
    os.makedirs(out, exist_ok=True)
    manifest = {"created": time.strftime("%Y-%m-%d %H:%M:%S"), "stamp": stamp, "files": [], "missing": []}

    def rec(label, dst, src, size):
        entry = {"label": label, "from": src, "to": os.path.relpath(dst, out), "bytes": size}
        manifest["files"].append(entry)
        print(f"  [{size/1e6:8.2f} MB] {label} <- {src}")
        return size

    print("Rune backup ->", out)

    # 1) Configuração do Rune (tudo que define rotas, proxies, PSIPHON etc.)
    for name in ("infinite.json", "infinite-tokens.json", "psiphon.config.json"):
        s = os.path.join(RUNE_APPDATA, name)
        d = os.path.join(out, "rune-opencode", name)
        n = copy_file(s, d)
        if n:
            rec(name, d, s, n)
        else:
            manifest["missing"].append(s)
    if os.path.isfile(os.path.join(RUNE_APPDATA, "infinite.json")):
        try:
            cfg = json.load(open(os.path.join(RUNE_APPDATA, "infinite.json"), encoding="utf-8"))
            summary = {
                "mode": cfg.get("mode"), "auto": cfg.get("auto"), "attempts": cfg.get("attempts"),
                "custom_entries": len((cfg.get("custom") or "").splitlines()),
                "socks_entries": len((cfg.get("socks") or "").splitlines()),
                "country": cfg.get("country"),
            }
            manifest["infinite_summary"] = summary
            print("  config:", summary)
        except Exception as e:
            print("  aviso: não consegui ler resumo do infinite.json:", e)

    for sub in ("infinite", "psiphon", "tor"):
        s = os.path.join(RUNE_APPDATA, sub)
        d = os.path.join(out, "rune-opencode", sub)
        skip = {"data", "cache", "tor-data"} if sub == "tor" else set()
        n = copy_tree(s, d, skip_names=skip)
        if n:
            rec(sub + "/", d, s, n)

    # 2) Banco do app Rune (histórico/documentos). Usa tokenizer próprio -> cópia bruta.
    db = os.path.join(RUNE_APPDATA, "opencode.sqlite")
    if os.path.exists(db):
        app_running = running(["opencode-desktop.exe", "opencode-cli.exe"])
        if app_running:
            print("  AVISO: Rune/CLI em execução; para backup 100% consistente feche o app e rode de novo.")
        d = os.path.join(out, "rune-opencode", "opencode.sqlite")
        n = raw_db_copy(db, d)
        rec("rune-app opencode.sqlite (+wal/shm)", d, db, n)

    # 3) Chats/sessões reais (sidecar CLI). Backup API SQLite normal.
    cli_db = os.path.join(OPENCODE_SHARE, "opencode.db")
    if os.path.exists(cli_db):
        d = os.path.join(out, "opencode-cli", "opencode.db")
        try:
            n = sqlite_backup(cli_db, d)
            rec("chats opencode.db (sessions)", d, cli_db, n)
        except Exception as e:
            print("  erro no backup do opencode.db:", e)
            manifest["missing"].append(cli_db)

    # 4) Configs do OpenCode/CLI
    for name in ("opencode.json", "service.json"):
        s = os.path.join(OPENCODE_CONFIG, name)
        d = os.path.join(out, "opencode-config", name)
        n = copy_file(s, d)
        if n:
            rec(".config/opencode/" + name, d, s, n)
    agents_md = os.path.join(OPENCODE_SHARE, "agents-md")
    if os.path.isdir(agents_md):
        d = os.path.join(out, "opencode-share", "agents-md")
        n = copy_tree(agents_md, d, skip_names={"repo"})
        if n:
            rec("agents-md", d, agents_md, n)

    # 5) Configs dos apps que o Rune usa
    s = os.path.join(LANTERN_APP, "shared_preferences.json")
    d = os.path.join(out, "apps", "lantern", "shared_preferences.json")
    n = copy_file(s, d)
    if n:
        rec("Lantern shared_preferences.json", d, s, n)
    if os.path.isdir(WINDSCRIBE_APP):
        d = os.path.join(out, "apps", "windscribe")
        n = 0
        for dp, dn, fn in os.walk(WINDSCRIBE_APP):
            for f in fn:
                sp = os.path.join(dp, f)
                if os.path.getsize(sp) <= 5_000_000:
                    tp = os.path.join(d, os.path.relpath(sp, WINDSCRIBE_APP))
                    os.makedirs(os.path.dirname(tp), exist_ok=True)
                    shutil.copy2(sp, tp)
                    n += os.path.getsize(tp)
        if n:
            rec("Windscribe configs", d, WINDSCRIBE_APP, n)
    psiphon_exe = os.path.join(PSIPHON_DIR, "psiphon-tunnel-core.exe")
    if os.path.isfile(psiphon_exe):
        d = os.path.join(out, "apps", "psiphon3", "psiphon-tunnel-core.exe")
        n = copy_file(psiphon_exe, d)
        rec("Psiphon tunnel core", d, psiphon_exe, n)

    # 6) CLI do Rune (opcional)
    if args.with_cli:
        cli_root = os.path.join(RUNE_APPDATA, "cli")
        if os.path.isdir(cli_root):
            d = os.path.join(out, "rune-opencode", "cli")
            n = copy_tree(cli_root, d)
            if n:
                rec("opencode-cli (Rune)", d, cli_root, n)

    manifest["note"] = ("Reinstale os programas apos formatar: OpenCode Infinite Rune, Cloudflare WARP, "
                        "Windscribe, Lantern (e o core do Psiphon fica neste backup).")
    with open(os.path.join(out, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1, ensure_ascii=False)

    total = sum(x["bytes"] for x in manifest["files"])
    print(f"Total: {total/1e6:.1f} MB em {len(manifest['files'])} itens.")

    if not args.no_zip:
        zpath = out + ".zip"
        print("Compactando em", zpath, "...")
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for dp, dn, fn in os.walk(out):
                for f in fn:
                    fp = os.path.join(dp, f)
                    z.write(fp, os.path.relpath(fp, os.path.dirname(out)))
        print(f"ZIP: {zpath} ({os.path.getsize(zpath)/1e6:.1f} MB)")

    print("Backup concluido:", out)


if __name__ == "__main__":
    main()
