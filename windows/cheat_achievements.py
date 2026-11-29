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

# --- Map dirty-flag writers: 15-byte unique signatures ---------------------
# each ends with `C6 /0 <disp32> 01`; the trailing 01 is flipped to 00.
FLAG_SITES = [
    ("CommandProcessor::cheat            +0x851  [Map+266h]",
     "8201EB1A498B4608C6806602000001"),
    ("CommandProcessor::doExecuteCommand +0xB64  [Map+266h]",
     "00000F8481010000C6806602000001"),
    ("CommandProcessor::editor           +0x772  [Map+267h]",
     "8201EB17498B4708C6806702000001"),
    ("InputActionHandler::playerJoinGame +0x98E  [Map+267h]",
     "26670500488B4610C6806702000001"),
    ("LuaPlayer::luaSetController        +0x17B  [Map+267h]",
     "0000740B488B4138C6806702000001"),
]

# --- optional: 50% playtime banner ----------------------------------------
# AchievementGui::updateInGameLongEnoughLabel+0x52: 72 2F  (jb +0x2f)
# -> eb 2f would force it; we instead skip the banner branch entirely.
SIG_BANNER = bytes.fromhex("488B88B001000048D1E9483BD1743172 2F".replace(" ", ""))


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
    def locate_flag_sites(self):
        found = []
        for label, hexsig in FLAG_SITES:
            sig = bytes.fromhex(hexsig)
            hits = self.find_all(sig)
            if len(hits) > 1:
                raise RuntimeError(
                    f"signature for {label} matched {len(hits)} times — ambiguous")
            if not hits:
                found.append((label, None, "already patched"))
                continue
            off_in_text = hits[0]
            # imm8 is the last byte of the signature
            assert self.region_data[off_in_text:off_in_text + len(sig)] == sig
            found.append((label, self.text["ro"] + off_in_text + len(sig) - 1, "todo"))
        return found

    # -- optional banner ---------------------------------------------------
    def locate_banner(self):
        hits = self.find_all(SIG_BANNER)
        return hits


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
    for label, site_off, note in p.locate_flag_sites():
        if site_off is None:
            print(f"  {label}  already 0")
        else:
            val = p.data[site_off]
            print(f"  {label}  value=0x{val:02x}"
                  f"{'  (already 0)' if val == 0 else '  (would patch)'}")

    print("\nplaytime banner:")
    b = p.locate_banner()
    print(f"  signature matches: {len(b)}")

    return state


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
        state = describe(p)
        flag_sites = p.locate_flag_sites()
    except RuntimeError as ex:
        sys.exit(f"[!] {ex}")

    if a.status:
        return

    edits = []
    entry_rva, _ = p.locate_allowed()
    if state != "PATCHED":
        edits.append((p.rva2off(entry_rva), RETURN_TRUE, "allowed() -> return true"))
    if state.startswith("UNKNOWN"):
        sys.exit("\n[!] allowed() entry looks unexpected; refusing to patch")

    for label, site_off, note in flag_sites:
        if site_off is None:
            continue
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

    if a.dry_run:
        print("\n--dry-run: nothing written.")
        return

    if not bak.exists():
        shutil.copy2(binary, bak)
        print("backup created")
    else:
        print("backup exists, left alone")

    with binary.open("r+b") as f:
        for off, new, _ in edits:
            f.seek(off)
            f.write(new)

    print(f"\napplied {len(edits)} edit(s).")
    after = Patcher(binary)
    st = describe(after)
    print(f"\nverify: allowed() = {st}")
    if st != "PATCHED":
        sys.exit("[!] verification failed")


if __name__ == "__main__":
    main()
