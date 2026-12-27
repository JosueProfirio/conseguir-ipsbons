#!/usr/bin/env python3
"""Aplica config/infinite.json (do repo) no Rune. O Rune monitora o arquivo: aplica a quente.

Uso:
    python scripts/apply-config.py            # aplica (faz backup .bak-<ts> do atual)
    python scripts/apply-config.py --dry-run  # só mostra o que faria
"""
import argparse
import json
import os
import shutil
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "config", "infinite.json")
APPDATA = os.environ.get("APPDATA") or os.path.expanduser("~/AppData/Roaming")
DST = os.path.join(APPDATA, "rune-opencode", "infinite.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--src", default=SRC)
    ap.add_argument("--dst", default=DST)
    args = ap.parse_args()

    if not os.path.isfile(args.src):
        print("config nao encontrada:", args.src)
        sys.exit(1)
    cfg = json.load(open(args.src, encoding="utf-8"))
    mode = cfg.get("mode", "AUTO")
    custom = len((cfg.get("custom") or "").splitlines())
    socks = len((cfg.get("socks") or "").splitlines())
    print(f"config: mode={mode} auto={cfg.get('auto')} attempts={cfg.get('attempts')} "
          f"custom={custom} socks={socks}")
    print("destino:", args.dst)
    if args.dry_run:
        print("(dry-run) nada foi alterado.")
        return

    os.makedirs(os.path.dirname(args.dst), exist_ok=True)
    if os.path.exists(args.dst):
        bak = args.dst + ".bak-" + time.strftime("%Y%m%d-%H%M%S")
        shutil.copy2(args.dst, bak)
        print("backup do atual:", bak)
    tmp = args.dst + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    os.replace(tmp, args.dst)
    print("aplicado. O Rune aplica o modo a quente (sem reiniciar).")
    print("Teste real da rota: python scripts/probe-route.py")


if __name__ == "__main__":
    main()
