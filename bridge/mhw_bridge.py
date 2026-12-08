"""PhoneBox x Monster Hunter Wilds bridge.

Forwards the game data written by phonebox_mhw.lua to the local PhoneBox agent (127.0.0.1:8765).

  python mhw_bridge.py                      find the game folder by itself and run
  python mhw_bridge.py PATH_TO_JSON         use a specific export file
  python mhw_bridge.py --install-startup    start the bridge hidden at every Windows login
  python mhw_bridge.py --remove-startup     undo that
  python mhw_bridge.py --find               only print the export file it would use

Pushes key 'mhw' (live) and 'mhwtrail' (explored cells per stage). The explored cells persist in trail.json.
"""
import json, os, re, string, subprocess, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TRAIL = os.path.join(HERE, "trail.json")
CELL = 8  # metres per explored cell
URL = "http://127.0.0.1:8765/api/push/"
GAME = "MonsterHunterWilds"
REL = os.path.join("reframework", "data", "phonebox_mhw.json")
STARTUP_NAME = "PhoneBox MHWilds bridge.vbs"


# ---------------------------------------------------------------- finding the game
def steam_libraries():
    libs = []
    steam = None
    try:
        import winreg
        for hive, key in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
                          (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam")):
            try:
                with winreg.OpenKey(hive, key) as k:
                    steam = winreg.QueryValueEx(k, "SteamPath" if hive == winreg.HKEY_CURRENT_USER else "InstallPath")[0]
                    break
            except OSError:
                pass
    except ImportError:
        pass
    if steam:
        libs.append(steam)
        vdf = os.path.join(steam, "steamapps", "libraryfolders.vdf")
        try:
            for m in re.finditer(r'"path"\s+"([^"]+)"', open(vdf, encoding="utf-8", errors="ignore").read()):
                libs.append(m.group(1).replace("\\\\", "\\"))
        except OSError:
            pass
    for d in string.ascii_uppercase:            # common manual layouts, in case Steam's own list is unusable
        for sub in ("SteamLibrary", r"Program Files (x86)\Steam", "Steam", "Games"):
            libs.append(f"{d}:\\{sub}")
    seen, out = set(), []
    for l in libs:
        n = os.path.normcase(os.path.normpath(l))
        if n not in seen:
            seen.add(n); out.append(l)
    return out


def find_game():
    for lib in steam_libraries():
        g = os.path.join(lib, "steamapps", "common", GAME)
        if os.path.isdir(g):
            return g
    return None


# ---------------------------------------------------------------- Windows start-up
def startup_file():
    return os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", "Startup", STARTUP_NAME)


def install_startup():
    py = sys.executable
    pyw = os.path.join(os.path.dirname(py), "pythonw.exe")
    exe = pyw if os.path.exists(pyw) else py
    script = os.path.abspath(__file__)
    # a tiny VBScript runs the bridge without a console window
    vbs = 'CreateObject("WScript.Shell").Run """%s"" ""%s""", 0, False\n' % (exe, script)
    path = startup_file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write(vbs)
    print("Installed:", path)
    print("The bridge will start hidden at your next Windows login. Remove it with --remove-startup.")


def remove_startup():
    p = startup_file()
    if os.path.exists(p):
        os.remove(p); print("Removed", p)
    else:
        print("Nothing to remove.")


# ---------------------------------------------------------------- bridge
def push(key, obj, ttl):
    body = json.dumps({"value": json.dumps(obj, separators=(",", ":"))}).encode()
    req = urllib.request.Request(f"{URL}{key}?ttl={ttl}", body, {"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=2).read()


def run(path):
    try:
        trail = {k: set(map(tuple, v)) for k, v in json.load(open(TRAIL)).items()}
    except Exception:
        trail = {}
    last_mtime = 0
    d = None
    dirty = False
    last_save = last_trail_push = 0
    last_err = 0
    while True:
        try:
            m = os.stat(path).st_mtime
            if m != last_mtime:
                last_mtime = m
                d = json.load(open(path, encoding="utf-8"))
                push("mhw", d, 5)
                st, pl = d.get("stage"), d.get("player")
                if st and pl:
                    c = (round(pl["pos"][0] / CELL), round(pl["pos"][2] / CELL))
                    s = trail.setdefault(st, set())
                    if c not in s:
                        s.add(c); dirty = True
            now = time.time()
            if now - last_trail_push > 2:
                last_trail_push = now
                st = d.get("stage") if d else None
                if st and st in trail:
                    push("mhwtrail", {"stage": st, "cell": CELL, "cells": sorted(trail[st])}, 60)
            if dirty and now - last_save > 15:
                json.dump({k: sorted(v) for k, v in trail.items()}, open(TRAIL, "w"))
                dirty = False; last_save = now
        except FileNotFoundError:
            pass                                  # the game has not written the file yet
        except Exception as e:
            if time.time() - last_err > 30:       # do not flood the console while PhoneBox is closed
                print("bridge:", e, flush=True); last_err = time.time()
        time.sleep(0.03)


def main():
    a = sys.argv[1:]
    if "--install-startup" in a: return install_startup()
    if "--remove-startup" in a: return remove_startup()
    path = next((x for x in a if not x.startswith("--")), None)
    if not path:
        g = find_game()
        if not g:
            sys.exit("Could not find Monster Hunter Wilds. Pass the export file: python mhw_bridge.py \"<game folder>\\reframework\\data\\phonebox_mhw.json\"")
        path = os.path.join(g, REL)
        print("Game folder:", g, flush=True)
    if "--find" in a:
        print(path); return
    print("Reading", path, flush=True)
    run(path)


if __name__ == "__main__":
    main()
