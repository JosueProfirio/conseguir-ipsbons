#!/usr/bin/env python3
"""Conecta o app Lantern no Windows (clica no toggle da VPN) e confirma que a rota subiu.

Como funciona: acha a janela Flutter do Lantern ("ORG_GETLANTERN_LANTERN_WINDOW"),
restaura/traz para frente e clica no toggle central (coordenadas proporcionais ao
tamanho da janela). Depois espera aparecer o adaptador TUN "tun0" (sing-tun) do Radiance.

Uso:
    python scripts/lantern-connect.py           # conecta se ainda nao estiver conectado
    python scripts/lantern-connect.py --status  # so informa o estado (exit 0 conectado / 1 nao)

Fallback: se o clique automatico nao funcionar (janela em outro monitor, escala
diferente etc.), abra o app Lantern e clique manualmente no botao central de VPN.
"""
import argparse
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes as wt

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CLASS = "ORG_GETLANTERN_LANTERN_WINDOW"
TITLE = "lantern"
LANTERN_EXE = r"C:\Program Files\Lantern\lantern.exe"
u32 = ctypes.windll.user32
u32.FindWindowW.restype = wt.HWND
u32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
u32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
u32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
u32.GetForegroundWindow.restype = wt.HWND


def find_window():
    h = u32.FindWindowW(CLASS, TITLE)
    if h:
        return h
    # fallback: so pela classe
    h = u32.FindWindowW(CLASS, None)
    return h or 0


def tun_adapters():
    try:
        ps = ("Get-NetAdapter | Where-Object { $_.Status -eq 'Up' -and "
              "($_.InterfaceDescription -match 'sing-tun' -or $_.Name -eq 'tun0') } | "
              "Select-Object -ExpandProperty Name")
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                             capture_output=True, text=True, timeout=15).stdout
        return [x.strip() for x in out.splitlines() if x.strip()]
    except Exception:
        return []


def exit_ip():
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY")}
    try:
        q = subprocess.run([r"C:\Windows\System32\curl.exe", "-sS", "-m", "6",
                            "https://api.ipify.org"], capture_output=True, text=True,
                           timeout=9, env=env)
        return (q.stdout or q.stderr).strip()[:60]
    except Exception:
        return ""


def lantern_running():
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq lantern.exe"],
                             capture_output=True, text=True, timeout=10).stdout.lower()
        return "lantern.exe" in out
    except Exception:
        return False


def open_lantern():
    if lantern_running():
        return True
    if not os.path.isfile(LANTERN_EXE):
        print("Lantern nao instalado em", LANTERN_EXE)
        return False
    subprocess.Popen([LANTERN_EXE], cwd=os.path.dirname(LANTERN_EXE))
    for _ in range(30):
        time.sleep(1)
        if find_window():
            return True
    return False


def click_toggle(hwnd):
    u32.ShowWindow(hwnd, 9)  # SW_RESTORE
    time.sleep(0.5)
    u32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002)  # TOPMOST
    u32.SetWindowPos(hwnd, -2, 0, 0, 0, 0, 0x0001 | 0x0002)  # NOTOPMOST
    u32.SetForegroundWindow(hwnd)
    u32.BringWindowToTop(hwnd)
    time.sleep(1.0)
    r = wt.RECT()
    u32.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    if w < 400 or h < 300:
        return False
    # toggle central: (635, 305) numa janela de referência 1280x720
    sx = r.left + int(635 * w / 1280)
    sy = r.top + int(305 * h / 720)
    u32.SetCursorPos(sx, sy)
    time.sleep(0.25)
    u32.mouse_event(2, 0, 0, 0, 0)  # LEFTDOWN
    time.sleep(0.12)
    u32.mouse_event(4, 0, 0, 0, 0)  # LEFTUP
    print(f"clique no toggle em ({sx},{sy}); aguardando tunel...", flush=True)
    return True


def wait_for_tunnel(seconds):
    t0 = time.time()
    while time.time() - t0 < seconds:
        time.sleep(3)
        ad = tun_adapters()
        if ad:
            # deixa o handshake terminar e tenta o IP de saida
            for _ in range(8):
                time.sleep(2)
                ip = exit_ip()
                if ip and "timed out" not in ip and "Could not" not in ip:
                    return ad, ip
            return ad, ""
        if int(time.time() - t0) % 15 < 3:
            print(f"  ... {int(time.time() - t0)}s (sem tun0 ainda)", flush=True)
    return [], ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--timeout", type=int, default=100)
    args = ap.parse_args()

    ad = tun_adapters()
    if ad:
        print("Lantern conectado (adaptador:", ",".join(ad), ") | exit IP:", exit_ip() or "?")
        sys.exit(0)
    if args.status:
        print("Lantern NAO conectado (sem adaptador sing-tun/tun0).")
        sys.exit(1)

    if not open_lantern():
        print("Nao consegui abrir a janela do Lantern. Abra o app manualmente.")
        sys.exit(1)
    hwnd = find_window()
    if not hwnd:
        print("Janela do Lantern nao encontrada.")
        sys.exit(1)
    if not click_toggle(hwnd):
        print("Janela pequena demais (minimizada?). Fallback: abra o app e clique no toggle.")
        sys.exit(1)
    ad, ip = wait_for_tunnel(args.timeout)
    if ad:
        print("Lantern conectado! adaptador:", ",".join(ad), "| exit IP:", ip or "(sem resposta ainda)")
        sys.exit(0)
    print("Nao conectou em", args.timeout, "s. Fallback: abra o app Lantern e clique manualmente no toggle central da VPN.")
    sys.exit(1)


if __name__ == "__main__":
    main()
