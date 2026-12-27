#!/usr/bin/env python3
"""Restaura um backup feito por rune-backup.py.

Uso:
    python rune-restore.py C:\\...\\rune-backup\\rune-YYYYMMDD-HHMMSS [--yes]

Feche o Rune antes de restaurar. Script guarda copia .pre-restore do banco atual.
"""
import argparse
import json
import os
import shutil
import sys
import time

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


def copy_over(src, dst):
    if not os.path.exists(src):
        return
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)
    print("  restaurado:", dst)


def backup_existing(path, stamp):
    if os.path.exists(path):
        bak = path + ".pre-restore-" + stamp
        shutil.copy2(path, bak)
        print("  backup do atual:", bak)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("backup_dir")
    ap.add_argument("--yes", action="store_true")
    args = ap.parse_args()
    src = os.path.abspath(args.backup_dir)
    if os.path.isfile(src) and src.lower().endswith(".zip"):
        import tempfile, zipfile
        tmp = tempfile.mkdtemp(prefix="rune-restore-")
        with zipfile.ZipFile(src) as z:
            z.extractall(tmp)
        subs = [os.path.join(tmp, d) for d in os.listdir(tmp) if os.path.isdir(os.path.join(tmp, d))]
        src = subs[0] if len(subs) == 1 else tmp
        print("ZIP extraido para:", src)
    man_path = os.path.join(src, "manifest.json")
    if not os.path.isfile(man_path):
        print("manifest.json nao encontrado em", src)
        sys.exit(1)
    man = json.load(open(man_path, encoding="utf-8"))
    print("Backup de:", man.get("created"), "| modo:", (man.get("infinite_summary") or {}).get("mode"))
    if not args.yes:
        ans = input("Isso sobrescreve as configuracoes atuais do Rune. Continuar? [s/N] ").strip().lower()
        if ans not in ("s", "sim", "y", "yes"):
            print("cancelado.")
            return

    stamp = time.strftime("%Y%m%d-%H%M%S")

    # Configs do Rune
    for name in ("infinite.json", "infinite-tokens.json", "psiphon.config.json"):
        s = os.path.join(src, "rune-opencode", name)
        d = os.path.join(RUNE_APPDATA, name)
        if os.path.exists(s):
            backup_existing(d, stamp)
            copy_over(s, d)
    for sub in ("infinite", "psiphon", "tor"):
        sdir = os.path.join(src, "rune-opencode", sub)
        if os.path.isdir(sdir):
            for dp, dn, fn in os.walk(sdir):
                for f in fn:
                    sp = os.path.join(dp, f)
                    tp = os.path.join(RUNE_APPDATA, sub, os.path.relpath(sp, sdir))
                    os.makedirs(os.path.dirname(tp), exist_ok=True)
                    shutil.copy2(sp, tp)
            print("  restaurado:", os.path.join(RUNE_APPDATA, sub))

    # Banco do app Rune
    sdb = os.path.join(src, "rune-opencode", "opencode.sqlite")
    if os.path.exists(sdb):
        ddb = os.path.join(RUNE_APPDATA, "opencode.sqlite")
        for suf in ("", "-wal", "-shm"):
            dst = ddb + suf
            if os.path.exists(dst):
                try:
                    os.replace(dst, dst + ".pre-restore-" + stamp)
                except Exception:
                    pass
            if os.path.exists(sdb + suf):
                shutil.copy2(sdb + suf, dst)
        print("  restaurado: opencode.sqlite (+wal/shm)")

    # Chats (opencode.db)
    sdb = os.path.join(src, "opencode-cli", "opencode.db")
    if os.path.exists(sdb):
        ddir = OPENCODE_SHARE
        os.makedirs(ddir, exist_ok=True)
        ddb = os.path.join(ddir, "opencode.db")
        backup_existing(ddb, stamp)
        for suf in ("-wal", "-shm"):
            if os.path.exists(ddb + suf):
                try:
                    os.replace(ddb + suf, ddb + suf + ".pre-restore-" + stamp)
                except Exception:
                    pass
        shutil.copy2(sdb, ddb)
        print("  restaurado: chats opencode.db")

    # Configs
    for name in ("opencode.json", "service.json"):
        copy_over(os.path.join(src, "opencode-config", name), os.path.join(OPENCODE_CONFIG, name))
    agents_src = os.path.join(src, "opencode-share", "agents-md")
    if os.path.isdir(agents_src):
        for dp, dn, fn in os.walk(agents_src):
            for f in fn:
                sp = os.path.join(dp, f)
                tp = os.path.join(OPENCODE_SHARE, "agents-md", os.path.relpath(sp, agents_src))
                os.makedirs(os.path.dirname(tp), exist_ok=True)
                shutil.copy2(sp, tp)
        print("  restaurado: agents-md")

    # Apps
    copy_over(os.path.join(src, "apps", "lantern", "shared_preferences.json"),
              os.path.join(LANTERN_APP, "shared_preferences.json"))
    ws_src = os.path.join(src, "apps", "windscribe")
    if os.path.isdir(ws_src):
        for dp, dn, fn in os.walk(ws_src):
            for f in fn:
                sp = os.path.join(dp, f)
                tp = os.path.join(WINDSCRIBE_APP, os.path.relpath(sp, ws_src))
                os.makedirs(os.path.dirname(tp), exist_ok=True)
                shutil.copy2(sp, tp)
        print("  restaurado: Windscribe configs")
    psi_src = os.path.join(src, "apps", "psiphon3", "psiphon-tunnel-core.exe")
    if os.path.isfile(psi_src):
        copy_over(psi_src, os.path.join(PSIPHON_DIR, "psiphon-tunnel-core.exe"))

    print("\nRestauracao concluida. Abra o Rune e confira o modo na barra inferior.")
    print(man.get("note", ""))


if __name__ == "__main__":
    main()
