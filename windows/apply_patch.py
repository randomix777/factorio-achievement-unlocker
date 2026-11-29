#!/usr/bin/env python3
"""
One-shot helper for the Factorio cheat/achievement patches.

Does the boring parts for you:

  * finds the Factorio binary (Steam library folders, not just one hardcoded path)
  * detects whether Steam replaced the binary since the last patch
  * asks you to close the game if it is running
  * requests elevation only when the binary is not writable as-is
  * re-runs itself elevated through the OS prompt, keeping the console open
  * patches, then verifies by re-reading the file

Usage
-----
    py windows\\apply_patch.py              # patch (asks nothing unless needed)
    py windows\\apply_patch.py --status     # report only
    py windows\\apply_patch.py --restore    # undo from backup
    py windows\\apply_patch.py --dry-run    # show the plan, write nothing

Nothing here is magic: it locates the same sites as cheat_achievements.py and
delegates the actual edits to it. This file only handles discovery, elevation
and the "Steam just updated me" workflow.
"""

import argparse
import ctypes
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PATCHER = HERE / "cheat_achievements.py"

# Written by the patcher when it succeeds, so we can tell "patched build X"
# from "Steam quietly shipped build Y".
STAMP_NAME = "factorio.exe.patched.json"


# --------------------------------------------------------------------------
# locating Factorio
# --------------------------------------------------------------------------
def steam_roots():
    """Every Steam install we can find, without assuming one drive."""
    roots = []
    for key in (r"HKCU\Software\Valve\Steam", r"HKLM\SOFTWARE\WOW6432Node\Valve\Steam"):
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER
                                if key.startswith("HKCU") else winreg.HKEY_LOCAL_MACHINE,
                                key.split("\\", 1)[1]) as k:
                for name in ("SteamPath", "InstallPath"):
                    try:
                        v, _ = winreg.QueryValueEx(k, name)
                        if v:
                            roots.append(Path(v.replace("/", "\\")))
                    except OSError:
                        pass
        except OSError:
            pass

    for guess in (
        Path(r"C:\Program Files (x86)\Steam"),
        Path(r"C:\Program Files\Steam"),
    ):
        roots.append(guess)

    # libraryfolders.vdf lists extra drives
    seen, out = set(), []
    queue = list(roots)
    while queue:
        r = queue.pop(0)
        try:
            r = r.resolve()
        except OSError:
            continue
        if r in seen or not r.is_dir():
            continue
        seen.add(r)
        out.append(r)
        vdf = r / "steamapps" / "libraryfolders.vdf"
        if vdf.is_file():
            try:
                text = vdf.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for m in re.finditer(r'"path"\s*"([^"]+)"', text):
                queue.append(Path(m.group(1).replace("\\\\", "\\")))
    return out


def find_factorio(explicit: Path | None = None) -> Path | None:
    if explicit:
        return explicit if explicit.is_file() else None

    env = os.environ.get("FACTORIO_BIN")
    if env and Path(env).is_file():
        return Path(env)

    for root in steam_roots():
        cand = root / "steamapps" / "common" / "Factorio" / "bin" / "x64" / "factorio.exe"
        if cand.is_file():
            return cand
        # standalone installs
        cand2 = root / "Factorio" / "bin" / "x64" / "factorio.exe"
        if cand2.is_file():
            return cand2
    return None


# --------------------------------------------------------------------------
# environment checks
# --------------------------------------------------------------------------
def game_running() -> list:
    out = []
    if sys.platform != "win32":
        return out
    try:
        import subprocess as sp
        r = sp.run(["tasklist", "/FI", "IMAGENAME eq factorio.exe", "/NH"],
                   capture_output=True, text=True, timeout=20)
        for line in r.stdout.splitlines():
            if "factorio.exe" in line.lower():
                parts = line.split()
                if len(parts) >= 2 and parts[1].isdigit():
                    out.append(int(parts[1]))
    except Exception:
        pass
    return out


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def can_write(path: Path) -> bool:
    try:
        with path.open("r+b"):
            return True
    except PermissionError:
        return False
    except OSError:
        return False


def elevate(argv: list) -> int:
    """Re-launch this script elevated, keeping the console open afterwards."""
    cmd = " ".join(f'"{a}"' for a in argv)
    # -NoExit so the user can read the result; the child inherits the console.
    params = f'-NoProfile -ExecutionPolicy Bypass -NoExit -Command & {cmd}'
    rc = ctypes.windll.shell32.ShellExecuteW(
        None, "runas", "powershell.exe", params, str(HERE), 1)
    return 0 if rc > 32 else 1


# --------------------------------------------------------------------------
# build identity
# --------------------------------------------------------------------------
def file_sig(path: Path):
    st = path.stat()
    return {"size": st.st_size, "mtime": int(st.st_mtime)}


def stamp_path(binary: Path) -> Path:
    return binary.parent / STAMP_NAME


def read_stamp(binary: Path) -> dict | None:
    p = stamp_path(binary)
    if not p.is_file():
        return None
    try:
        import json
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def write_stamp(binary: Path, extra: dict):
    import json
    data = {"binary": str(binary), **file_sig(binary), **extra}
    try:
        stamp_path(binary).write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError:
        pass  # cosmetic only


def run_patcher(binary: Path, args: list):
    """Run the patcher, returning (exit code, captured text)."""
    cmd = [sys.executable, "-u", str(PATCHER), "--binary", str(binary)] + args
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    text = (r.stdout or "") + (r.stderr or "")
    return r.returncode, text.strip()


# --------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--binary", type=Path, default=None)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--restore", action="store_true")
    ap.add_argument("--no-elevate", action="store_true",
                    help="never re-launch elevated; just fail if not writable")
    args = ap.parse_args()

    if not PATCHER.is_file():
        print(f"[!] missing {PATCHER.name} next to this script")
        return 1

    binary = find_factorio(args.binary)
    if binary is None:
        print("[!] couldn't find factorio.exe.")
        print("    Pass it explicitly:")
        print(r'      py windows\apply_patch.py --binary "D:\Steam\steamapps\common\Factorio\bin\x64\factorio.exe"')
        print("    or set FACTORIO_BIN to that path.")
        return 1

    print(f"[i] Factorio : {binary}", flush=True)

    sig_now = file_sig(binary)
    stamp = read_stamp(binary)
    if stamp and (stamp.get("size") != sig_now["size"]
                  or stamp.get("mtime") != sig_now["mtime"]):
        print("[i] binary changed since the last patch "
              "(Steam update?) - repatching.", flush=True)

    if args.status:
        rc, out = run_patcher(binary, ["--status"])
        print(out)
        return rc

    if args.restore:
        bak = binary.with_suffix(binary.suffix + ".bak")
        if not bak.is_file():
            print(f"[!] no backup at {bak.name}")
            return 1
        if not can_write(binary) and not args.no_elevate and not is_admin():
            print("[i] needs elevation to write the game folder - asking Windows")
            return elevate([sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]])
        rc, out = run_patcher(binary, ["--restore"])
        print(out)
        if rc == 0:
            try:
                stamp_path(binary).unlink(missing_ok=True)
            except OSError:
                pass
            print("\n[i] restored the original binary. Launch Factorio as usual.")
        return rc

    pids = game_running()
    if pids:
        print(f"[!] Factorio is running (PID {', '.join(map(str, pids))}).")
        print("    Close the game first - Windows locks the exe while it runs.")
        print("    Nothing was changed.")
        return 1

    if not can_write(binary):
        if args.no_elevate:
            print("[!] cannot write the binary and --no-elevate was given.")
            return 1
        if not is_admin():
            print("[i] game folder isn't writable from here - asking Windows for elevation.")
            return elevate([sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]])
        print("[!] still not writable even elevated. Check the file's permissions.")
        return 1

    rc, out = run_patcher(binary, ["--dry-run"] if args.dry_run else [])
    print(out)
    if rc != 0:
        print("\n[!] the patcher refused or failed - nothing was changed.")
        return rc

    if args.dry_run:
        return 0

    if "Nothing to do" in out or "already patched" in out.lower():
        write_stamp(binary, {"patched": True})
        print("\n[i] already patched - nothing to do. Launch Factorio as usual.")
        return 0

    write_stamp(binary, {"patched": True})
    print("\n[i] done. Launch Factorio through Steam as usual.")
    print("    If Steam updates the game later, just run this again.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
