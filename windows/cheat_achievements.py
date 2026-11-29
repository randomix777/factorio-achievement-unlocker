#!/usr/bin/env python3
"""
Factorio "cheat but keep achievements" patcher — Windows x64.

Patches every gate that Factorio consults when deciding whether the current
save may still earn achievements, so you can use `/c`, `/cheat` or `/editor`
and keep unlocking normally.

What gets patched
-----------------
1. `AchievementStats::allowed()` -> `mov al,1 ; ret`
   The single grant gate (~40 call paths: every AchievementStats::on* event,
   Achievement::onGained*, Shooter::shootInternal, ...).  Also removes the
   low-playtime (<50%) check and stops the achievement panel greying out.

2. Every `mov byte [reg+266h], 1` / `mov byte [reg+267h], 1` (the Map's
   "cheat used" / "editor used" dirty flags) is changed to `..., 0`.
   266h/267h are the *real* offsets in 2.1.x — the widely circulated
   22Fh/230h values are stale and point at unrelated code.

   Sites, resolved via the shipped factorio.pdb:

     CommandProcessor::cheat              +0x851   266h
     CommandProcessor::doExecuteCommand   +0xb64   266h
     CommandProcessor::editor             +0x772   267h
     InputActionHandler::playerJoinGame   +0x98e   267h
     LuaPlayer::luaSetController          +0x17b   267h

   (`GL_RunCommandQueue` writes 0 already and is left alone.)

3. Optionally `--no-banner`: the "play more than 50%" nag in
   `AchievementGui::updateInGameLongEnoughLabel`.

Tested against Factorio 2.1.25 (build 88022, win64, steam).

Usage
-----
    py cheat_achievements.py --status
    py cheat_achievements.py --dry-run
    py cheat_achievements.py                    # patch (creates .bak)
    py cheat_achievements.py --restore
    py cheat_achievements.py --binary "D:\\...\\factorio.exe"

Nothing is written unless every site is located unambiguously and the file is
recognised as a supported build. There is no force flag.
"""

import argparse
import datetime
import shutil
import struct
import sys
from pathlib import Path

DEFAULT_BINARY = Path(
    r"D:\Program Files (x86)\Steam\steamapps\common\Factorio\bin\x64\factorio.exe")

RETURN_TRUE = bytes.fromhex("B001C3")          # mov al,1 ; ret

# --- anchor 1: allowed() prologue + argument setup (unique in .text) --------
SIG_ALLOWED = bytes.fromhex(
    "48895C240848896C2410488974241857"          # mov [rsp+8],rbx ... push rdi
    "4883EC20"                                  # sub rsp,20h
    "80790A00"                                  # cmp byte [rcx+0Ah],0
    "410FB6F1"                                  # movzx r14d,r9b
    "410FB6E8"                                  # movzx ebp,r8b
    "0FB6DA"                                    # movzx ebx,dl
    "488BF9"                                    # mov rdi,rcx
    "0F8523010000"                              # jne +0x123
)

# --- anchor 2: cheat/editor gate pair inside allowed() (unique) ------------
SIG_GATE = bytes.fromhex(
    "80BF66020000007568"                        # cmp byte [rdi+266h],0 ; jne
    "80BF6702000000755F"                        # cmp byte [rdi+267h],0 ; jne
)

PROLOGUE = bytes.fromhex("48895C240848896C24104889742418574883EC20")
EXPECTED_DELTA = 0xDE      # entry -> gate pair, 2.1.25
MAX_BACKSCAN = 0x400

# --- Map dirty-flag writers -------------------------------------------------
# Located structurally rather than by a frozen byte signature.
#
# A signature that includes the bytes *preceding* the store is fragile: the
# short `jmp` displacement immediately before CommandProcessor::editor's store
# changed from 0x1a/0x17 to 0x01 in the 2026-11-29 build, so the old 15-byte
# signature matched nothing -- and the previous code then mis-reported the site
# as "already patched", silently leaving one flag writer at 1.
#
# Instead we enumerate every `mov byte [reg+disp32], imm8` that targets 266h or
# 267h, attribute it to a function, and accept it only if the owner matches and
# the offset inside that function is close to the recorded one.

# (function, recorded offset within function, flag offset, description)
FLAG_SITES = [
    ("CommandProcessor::cheat",             0x851, 0x266, "[Map+266h] cheat flag"),
    ("CommandProcessor::doExecuteCommand",  0xB64, 0x266, "[Map+266h] command flag"),
    ("CommandProcessor::editor",            0x772, 0x267, "[Map+267h] editor flag"),
    ("InputActionHandler::playerJoinGame",  0x98E, 0x267, "[Map+267h] join flag"),
    ("LuaPlayer::luaSetController",        0x17B, 0x267, "[Map+267h] controller flag"),
]

# How far the store may drift inside its function and still be accepted.
FLAG_OFFSET_TOLERANCE = 0x20

# --- optional: 50% playtime banner ----------------------------------------
# AchievementGui::updateInGameLongEnoughLabel+0x52: 72 2F  (jb +0x2f)
# -> eb 2f would force it; we instead skip the banner branch entirely.
SIG_BANNER = bytes.fromhex("488B88B001000048D1E9483BD1743172 2F".replace(" ", ""))


# ---------------------------------------------------------------------------
# Symbol lookup via dbghelp + the factorio.pdb Wube ships next to the binary.
#
# Used only to attribute a candidate store instruction to a function, so that
# the right site is chosen without depending on the bytes that precede it.
# If the PDB is missing the tool reports that and stops; it never falls back to
# guessing which function a store belongs to.
# ---------------------------------------------------------------------------
class Symbols:
    def __init__(self, binary: Path, image_base: int, image_size: int):
        import ctypes
        from ctypes import wintypes

        self._ctypes = ctypes
        self._wintypes = wintypes
        self._MAX = 4096
        self._loaded = False

        MAX = self._MAX

        class SYMBOL_INFO(ctypes.Structure):
            _fields_ = [
                ("SizeOfStruct", wintypes.ULONG), ("TypeIndex", wintypes.ULONG),
                ("Reserved", ctypes.c_ulonglong * 2), ("Index", wintypes.ULONG),
                ("Size", wintypes.ULONG), ("ModBase", ctypes.c_ulonglong),
                ("Flags", wintypes.ULONG), ("Value", ctypes.c_ulonglong),
                ("Address", ctypes.c_ulonglong), ("Register", wintypes.ULONG),
                ("Scope", wintypes.ULONG), ("Tag", wintypes.ULONG),
                ("NameLen", wintypes.ULONG), ("MaxNameLen", wintypes.ULONG),
                ("Name", ctypes.c_char * MAX),
            ]

        self._SI = SYMBOL_INFO
        self._dbghelp = ctypes.WinDLL("dbghelp.dll")
        self._kernel32 = ctypes.WinDLL("kernel32.dll")

        k, d = self._kernel32, self._dbghelp
        k.GetCurrentProcess.restype = wintypes.HANDLE
        k.CreateFileW.restype = wintypes.HANDLE
        k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                  ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                                  wintypes.HANDLE]
        d.SymInitialize.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, wintypes.BOOL]
        d.SymInitialize.restype = wintypes.BOOL
        d.SymLoadModuleEx.argtypes = [wintypes.HANDLE, wintypes.HANDLE, wintypes.LPCSTR,
                                      wintypes.LPCSTR, ctypes.c_ulonglong,
                                      wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        d.SymLoadModuleEx.restype = ctypes.c_ulonglong
        d.SymFromAddr.argtypes = [wintypes.HANDLE, ctypes.c_ulonglong,
                                  ctypes.POINTER(ctypes.c_ulonglong), ctypes.c_void_p]
        d.SymFromAddr.restype = wintypes.BOOL
        d.SymUnloadModule.argtypes = [wintypes.HANDLE, ctypes.c_ulonglong]
        d.SymCleanup.argtypes = [wintypes.HANDLE]
        k.CloseHandle.argtypes = [wintypes.HANDLE]

        self._hproc = k.GetCurrentProcess()
        if not d.SymInitialize(self._hproc, None, False):
            raise RuntimeError("SymInitialize failed (dbghelp unavailable)")

        self._hfile = k.CreateFileW(str(binary), 0x80000000, 1, None, 3, 0x80, None)
        if self._hfile == wintypes.HANDLE(-1).value:
            raise RuntimeError(f"could not open {binary} for symbol loading")
        base = d.SymLoadModuleEx(self._hproc, self._hfile, str(binary).encode(),
                                 None, image_base, image_size, None, 0)
        if not base:
            raise RuntimeError(
                "could not load symbols — factorio.pdb missing or mismatched. "
                "Refusing to guess which function a flag store belongs to.")
        self._base = image_base
        self._loaded = True

    def owner(self, rva: int):
        ctypes = self._ctypes
        si = self._SI()
        si.SizeOfStruct = 88
        si.MaxNameLen = self._MAX
        disp = ctypes.c_ulonglong(0)
        if not self._dbghelp.SymFromAddr(self._hproc, self._base + rva,
                                         ctypes.byref(disp), ctypes.byref(si)):
            return None, None
        name = si.Name[:si.NameLen].decode("utf-8", "replace")
        # Symbol names can carry an offset suffix; strip it if present.
        if "+" in name:
            name = name.split("+", 1)[0]
        return name, (disp.value if disp.value != 0 else 0)

    def close(self):
        """Release the symbol handler and the file handle dbghelp keeps open.

        Without this, a subsequent open(..., 'r+b') on the same binary fails
        with PermissionError because dbghelp still holds a read handle.
        """
        if not getattr(self, "_loaded", False):
            return
        self._loaded = False
        try:
            self._dbghelp.SymUnloadModule(self._hproc, self._base)
        except Exception:
            pass
        try:
            self._dbghelp.SymCleanup(self._hproc)
        except Exception:
            pass
        try:
            self._kernel32.CloseHandle(self._hfile)
        except Exception:
            pass
        self._hfile = None


class Patcher:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.data = self.path.read_bytes()
        self.sections = self._parse_sections()
        self.text = next((s for s in self.sections if s["name"] == ".text"), None)
        if self.text is None:
            raise RuntimeError(".text section not found — not a Factorio PE?")
        self.region_data = self.data[self.text["ro"]:self.text["ro"] + self.text["rs"]]

    def _parse_sections(self):
        d = self.data
        if d[:2] != b"MZ":
            raise RuntimeError("not a PE file (no MZ header)")
        e = struct.unpack_from("<I", d, 0x3C)[0]
        if d[e:e + 4] != b"PE\0\0":
            raise RuntimeError("bad PE signature")
        nsec, = struct.unpack_from("<H", d, e + 6)
        optsz, = struct.unpack_from("<H", d, e + 20)
        opt = e + 24
        magic, = struct.unpack_from("<H", d, opt)
        if magic != 0x20B:
            raise RuntimeError(f"not PE32+ (magic 0x{magic:x}); need 64-bit Factorio")
        self.image_base, = struct.unpack_from("<Q", d, opt + 24)
        self.image_size, = struct.unpack_from("<I", d, opt + 56)
        out = []
        o = opt + optsz
        for i in range(nsec):
            s = o + i * 40
            name = d[s:s + 8].rstrip(b"\0").decode("utf-8", "replace")
            vs, va, rs, ro = struct.unpack_from("<IIII", d, s + 8)
            out.append({"name": name, "vs": vs, "va": va, "rs": rs, "ro": ro})
        return out

    def rva2off(self, rva):
        for s in self.sections:
            if s["va"] <= rva < s["va"] + max(s["vs"], s["rs"]):
                delta = rva - s["va"]
                if delta < s["rs"]:
                    return s["ro"] + delta
        return None

    def find_all(self, pat):
        out, i, r = [], 0, self.region_data
        while True:
            j = r.find(pat, i)
            if j < 0:
                return out
            out.append(j)
            i = j + 1

    # -- locate allowed() --------------------------------------------------
    def locate_allowed(self):
        r = self.region_data
        a1 = self.find_all(SIG_ALLOWED)
        a2 = self.find_all(SIG_GATE)
        if len(a2) != 1:
            raise RuntimeError(
                f"cheat/editor gate anchor matched {len(a2)} times, expected 1 — "
                f"unsupported build")
        gate_rva = self.text["va"] + a2[0]

        if len(a1) == 1:
            entry_rva = self.text["va"] + a1[0]
            lo = max(0, a2[0] - MAX_BACKSCAN)
            back = r.rfind(PROLOGUE, lo, a2[0])
            cross = self.text["va"] + back if back >= 0 else None
            if cross != entry_rva:
                raise RuntimeError(
                    f"anchors disagree (sig 0x{entry_rva:x} vs back-scan "
                    f"{('0x%x' % cross) if cross else 'none'}) — refusing")
        elif len(a1) == 0:
            entry_rva = gate_rva - EXPECTED_DELTA
            off = self.rva2off(entry_rva)
            if off is None or self.data[off:off + 3] != RETURN_TRUE:
                raise RuntimeError(
                    "allowed() prologue not found and fallback is not already "
                    "patched — unsupported build")
        else:
            raise RuntimeError(
                f"allowed() prologue matched {len(a1)} times, expected 1")

        return entry_rva, gate_rva

    # -- locate flag writers ----------------------------------------------
    def _candidate_flag_writes(self):
        """Every `mov byte [reg+disp32], imm8` targeting 266h or 267h.

        Only the instruction itself is matched, so compiler reordering of the
        surrounding code cannot break the search.
        """
        out = []
        r = self.region_data
        for flag in (0x266, 0x267):
            tail = flag.to_bytes(4, "little")
            for modrm in range(0x80, 0x88):
                pat = bytes([0xC6, modrm]) + tail
                i = 0
                while True:
                    j = r.find(pat, i)
                    if j < 0:
                        break
                    i = j + 1
                    if j + 6 >= len(r):
                        continue
                    out.append({
                        "off_in_text": j,
                        "rva": self.text["va"] + j,
                        "flag": flag,
                        "value": r[j + 6],
                    })
        return out

    def locate_flag_sites(self):
        """Resolve each recorded site to a concrete file offset.

        Sites that cannot be resolved are reported as missing, never silently
        treated as already patched.
        """
        if getattr(self, "_symbols", None) is None:
            size_of_image = self.image_size
            self._symbols = Symbols(self.path, self.image_base, size_of_image)
        self.owner_of_rva = self._symbols.owner

        cands = self._candidate_flag_writes()
        resolved = []

        for fn_name, want_off, flag, desc in FLAG_SITES:
            hit = None
            for c in cands:
                if c["flag"] != flag:
                    continue
                owner, disp = self.owner_of_rva(c["rva"])
                if owner is None:
                    continue
                if owner != fn_name:
                    continue
                if abs(disp - want_off) > FLAG_OFFSET_TOLERANCE:
                    continue
                hit = dict(c, owner=owner, disp=disp, desc=desc)
                break
            resolved.append(hit)

        missing = [(FLAG_SITES[i][0], FLAG_SITES[i][3])
                   for i, h in enumerate(resolved) if h is None]

        # Drop the symbol handler so its read handle on the binary is released
        # before the caller tries to open the file for writing.
        try:
            self._symbols.close()
        finally:
            self._symbols = None

        return resolved, missing

    # -- optional banner ---------------------------------------------------
    def locate_banner(self):
        hits = self.find_all(SIG_BANNER)
        return hits


def _is_pristine_variant(bak_data: bytes, current: "Patcher") -> bool:
    """True if `bak_data` looks like the same build as `current`, unpatched.

    A previous run's backup is the current binary with the six edits applied, so
    comparing the bytes at the patch sites is enough to tell "same build, already
    patched" from "a completely different Factorio version".
    """
    if len(bak_data) != len(current.data):
        return False
    try:
        entry_rva, _ = current.locate_allowed()
    except RuntimeError:
        return False
    off = current.rva2off(entry_rva)
    if off is None:
        return False
    # allow either the pristine prologue or an already-patched stub
    head = bak_data[off:off + 3]
    if head not in (RETURN_TRUE, SIG_ALLOWED[:3], PROLOGUE[:3]):
        return False
    # the six edited bytes must agree with what we are about to change
    for hit in current._candidate_flag_writes():
        site = current.text["ro"] + hit["off_in_text"] + 6
        if bak_data[site] not in (0x00, 0x01):
            return False
    return True


def describe(p: Patcher):
    entry_rva, gate_rva = p.locate_allowed()
    off = p.rva2off(entry_rva)
    cur = p.data[off:off + 3]
    if cur == RETURN_TRUE:
        state = "PATCHED"
    elif cur == SIG_ALLOWED[:3] or cur[:3] == PROLOGUE[:3]:
        state = "UNPATCHED"
    else:
        state = f"UNKNOWN ({cur.hex(' ')})"

    print(f"binary        : {p.path}")
    print(f"image base    : 0x{p.image_base:x}")
    print(f"allowed()     : RVA 0x{entry_rva:x}  file 0x{off:x}")
    print(f"gate pair     : RVA 0x{gate_rva:x}  (+0x{gate_rva - entry_rva:x})")
    print(f"allowed()     : {cur.hex(' ')}  [{state}]")

    print("\nMap dirty-flag writers (want 01 -> 00):")
    resolved, missing = p.locate_flag_sites()
    for fn_name, want_off, flag, desc in FLAG_SITES:
        hit = next((h for h in resolved if h and h["owner"] == fn_name), None)
        if hit is None:
            print(f"  {fn_name:36s} +0x{want_off:<4x} {desc}  NOT LOCATED")
            continue
        val = hit["value"]
        drift = hit["disp"] - want_off
        d = f" drift{drift:+d}" if drift else ""
        print(f"  {fn_name:36s} +0x{hit['disp']:<4x} {desc}  value=0x{val:02x}"
              f"{'  (already 0)' if val == 0 else '  (would patch)'}{d}")

    if missing:
        print("\n  MISSING SITES — this build cannot be patched safely:")
        for fn_name, desc in missing:
            print(f"    {fn_name}  {desc}")

    print("\nplaytime banner:")
    b = p.locate_banner()
    print(f"  signature matches: {len(b)}")

    return state, missing


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--binary", type=Path, default=DEFAULT_BINARY)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--restore", action="store_true")
    a = ap.parse_args()

    binary = a.binary
    if not binary.exists():
        sys.exit(f"binary not found: {binary}")
    bak = binary.with_suffix(binary.suffix + ".bak")

    if a.restore:
        if not bak.exists():
            sys.exit(f"no backup at {bak}")
        shutil.copy2(bak, binary)
        print(f"restored from {bak}")
        return

    p = Patcher(binary)
    try:
        state, missing = describe(p)
        resolved, _ = p.locate_flag_sites()
    except RuntimeError as ex:
        sys.exit(f"[!] {ex}")

    if a.status:
        return

    if missing:
        print()
        sys.exit("[!] refusing to patch: not every flag-writer site was located.")

    edits = []
    entry_rva, _ = p.locate_allowed()
    if state != "PATCHED":
        edits.append((p.rva2off(entry_rva), RETURN_TRUE, "allowed() -> return true"))
    if state.startswith("UNKNOWN"):
        sys.exit("\n[!] allowed() entry looks unexpected; refusing to patch")

    for hit in resolved:
        if hit is None:
            continue
        site_off = p.rva2off(hit["rva"]) + 6
        label = f"{hit['owner']} +0x{hit['disp']:x} {hit['desc']}"
        val = p.data[site_off]
        if val == 0x01:
            edits.append((site_off, b"\x00", f"{label}: 01 -> 00"))
        elif val != 0x00:
            sys.exit(f"\n[!] {label}: unexpected value 0x{val:02x}, refusing")

    if not edits:
        print("\nNothing to do — every patch already applied.")
        return

    print(f"\nplanned edits ({len(edits)}):")
    for off, new, what in edits:
        old = p.data[off:off + len(new)]
        print(f"  0x{off:x}: {old.hex(' ')} -> {new.hex(' ')}   {what}")
    print(f"\nbackup: {bak}")

    # The backup must represent *this* build. Steam replaces the binary on
    # every update, so a stale .bak would restore an older game build.
    if bak.exists():
        bak_data = bak.read_bytes()
        same_build = (bak_data == p.data) or _is_pristine_variant(bak_data, p)
        if not same_build:
            stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
            stale = bak.with_suffix(bak.suffix + f".stale-{stamp}")
            print(f"existing backup is from a different build — keeping it as")
            print(f"  {stale.name}")
            bak.rename(stale)
            bak_exists_same = False
        else:
            bak_exists_same = True
    else:
        bak_exists_same = False

    if a.dry_run:
        print("\n--dry-run: nothing written.")
        return

    if not bak_exists_same:
        shutil.copy2(binary, bak)
        print("backup created from the current build")
    else:
        print("backup already matches this build, left alone")

    try:
        with binary.open("r+b") as f:
            for off, new, _ in edits:
                f.seek(off)
                f.write(new)
    except PermissionError:
        sys.exit(
            "\n[!] permission denied writing the binary.\n"
            "    Factorio lives under Program Files, so this needs an elevated\n"
            "    shell: right-click PowerShell/Terminal -> 'Run as administrator',\n"
            "    then re-run the same command.")

    print(f"\napplied {len(edits)} edit(s).")
    after = Patcher(binary)
    st, st_missing = describe(after)
    print(f"\nverify: allowed() = {st}")
    if st != "PATCHED" or st_missing:
        sys.exit("[!] verification failed")


if __name__ == "__main__":
    main()
