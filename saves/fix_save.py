#!/usr/bin/env python3
"""
Factorio achievement re-enabler for saves (tested on 2.1.25 build 88022).

Works like dazzo31/factorio-achievement-fix, but locates the player-flags
structure with a signature that matches current 2.1.x saves:

    ff*8 + 'PF'

(the fixed 18-byte 'PF...' signature those tools use has byte PF+9 = 0x01,
 which is 0x00 on many 2.1.25 saves, so it silently misses.)

Structure, relative to the 'PF' marker:
    PF-27 : u8   command-used flag  (0 = achievements ok, 1 = disabled)
    PF-24 : u64  tick of last command (all ff = never)
    PF+9  : u8   varies (0x00/0x01) -> NOT part of any reliable signature

Safety:
  * never writes to the original save
  * writes <name>-fixed.zip next to it
  * refuses if the signature is not unique
  * refuses if the flag is neither 0 nor 1
  * --check inspects without writing

Usage:
    python fix_save.py "<path to save.zip>"            # patch -> -fixed.zip
    python fix_save.py "<path to save.zip>" --check    # inspect only
"""
import argparse
import re
import struct
import sys
import zipfile
import zlib
from pathlib import Path

PF_SIG = b"\xff" * 8 + b"PF"
FLAG_OFF = -27
TICK_OFF = -24
NEVER = 0xFFFFFFFFFFFFFFFF


def decompress(b: bytes):
    """Return (payload, kind)."""
    try:
        return zlib.decompress(b), "zlib"
    except zlib.error:
        pass
    try:
        return zlib.decompress(b, -15), "raw"
    except zlib.error:
        pass
    return b, "none"


def recompress(data: bytes, kind: str) -> bytes:
    if kind == "zlib":
        return zlib.compress(data, 6)
    if kind == "raw":
        c = zlib.compressobj(6, zlib.DEFLATED, -15)
        return c.compress(data) + c.flush()
    return data


def list_chunks(z: zipfile.ZipFile):
    return sorted(
        [n for n in z.namelist() if re.search(r"(^|/)level\.dat\d*$", n)],
        key=lambda s: int(re.sub(r"\D", "", s.rsplit("/", 1)[-1]) or 0),
    )


def analyse(path: Path):
    """Return dict with everything we know about the save."""
    with zipfile.ZipFile(path) as z:
        chunks = list_chunks(z)
        if not chunks:
            raise RuntimeError("no level.dat* entries — not a Factorio save?")

        # save version: prefer the level.dat stream header (level-init.dat holds
        # the *map generation* version instead, which can differ)
        ver = "?"
        ordered = chunks[:1] + [n for n in z.namelist() if n.lower().endswith("level-init.dat")]
        for cand in ordered:
            head = z.read(cand)
            if head[:1] == b"\x78":
                try:
                    head = zlib.decompress(head)
                except zlib.error:
                    pass
            if len(head) >= 8:
                maj, mi, pa, _bu = struct.unpack_from("<HHHH", head, 0)
                if maj < 100:
                    ver = f"{maj}.{mi}.{pa}"
                    break

        # find the structure across the concatenated stream, then map back
        payloads, kinds, offsets = [], [], []
        total = 0
        for n in chunks:
            raw = z.read(n)
            data, kind = decompress(raw)
            payloads.append(data)
            kinds.append(kind)
            offsets.append(total)
            total += len(data)

        stream = b"".join(payloads)
        hits = []
        i = 0
        while True:
            j = stream.find(PF_SIG, i)
            if j < 0:
                break
            hits.append(j + 8)  # index of 'PF'
            i = j + 1

        return {
            "zip": z,
            "chunks": chunks,
            "payloads": payloads,
            "kinds": kinds,
            "offsets": offsets,
            "stream": stream,
            "pf_hits": hits,
            "version": ver,
        }


def locate(info):
    """Validate uniqueness + shape. Returns (chunk_index, pos_in_chunk, flag, tick)."""
    hits = info["pf_hits"]
    if not hits:
        raise RuntimeError(
            "player-flags structure not found (no 'ff*8 + PF' signature). "
            "Save format may have changed — do not force a patch."
        )
    if len(hits) > 1:
        raise RuntimeError(
            f"signature is ambiguous: {len(hits)} candidates at "
            + ", ".join(hex(h) for h in hits[:5])
            + " — refusing to guess."
        )
    pf = hits[0]
    if pf < 27:
        raise RuntimeError("structure too close to the start of the stream.")

    flag = info["stream"][pf + FLAG_OFF]
    tick = int.from_bytes(info["stream"][pf + TICK_OFF:pf + TICK_OFF + 8], "little")
    if flag not in (0, 1):
        raise RuntimeError(
            f"unexpected flag value 0x{flag:02x} at PF-27 — layout changed, aborting."
        )

    # map back to the owning chunk
    for ci, (start, data) in enumerate(zip(info["offsets"], info["payloads"])):
        if start <= pf < start + len(data):
            return ci, pf - start, flag, tick
    raise RuntimeError("structure maps outside all chunks (should not happen).")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("save", type=Path, help="path to the save .zip")
    ap.add_argument("--check", action="store_true", help="inspect only, write nothing")
    ap.add_argument("--output", type=Path, default=None, help="output path")
    args = ap.parse_args()

    src = args.save
    if not src.exists():
        sys.exit(f"save not found: {src}")

    info = analyse(src)
    ci, pos, flag, tick = locate(info)
    chunk = info["chunks"][ci]

    print(f"save      : {src.name}")
    print(f"version   : {info['version']}")
    print(f"chunks    : {len(info['chunks'])}")
    print(f"structure : {chunk} @ +0x{pos:x}")
    print(f"flag      : 0x{flag:02x}  ({'achievements DISABLED' if flag else 'achievements OK'})")
    print(f"last cmd  : {'never' if tick == NEVER else tick}")

    if flag == 0 and tick == NEVER:
        print("\nSave is already clean — nothing to do.")
        return

    if args.check:
        print("\n--check: would clear the flag and reset the tick. Nothing written.")
        return

    dst = args.output or src.with_name(src.stem + "-fixed.zip")
    if dst == src:
        sys.exit("refusing to overwrite the original save")

    # patch a copy of the chunk payload
    payload = bytearray(info["payloads"][ci])
    payload[pos + FLAG_OFF] = 0x00
    payload[pos + TICK_OFF:pos + TICK_OFF + 8] = b"\xff" * 8
    new_chunk = recompress(bytes(payload), info["kinds"][ci])

    # archive every entry from the source; only the owning chunk is replaced
    tmp = dst.with_suffix(".tmp")
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = new_chunk if item.filename == chunk else zin.read(item.filename)
            zi = zipfile.ZipInfo(item.filename, date_time=item.date_time)
            zi.compress_type = item.compress_type
            zi.external_attr = item.external_attr
            zout.writestr(zi, data)
    tmp.replace(dst)

    # verify the result
    check = analyse(dst)
    _, _, nflag, ntick = locate(check)
    ok = nflag == 0 and ntick == NEVER
    print(f"\nwrote     : {dst.name}")
    print(f"verify    : flag=0x{nflag:02x} tick={'never' if ntick == NEVER else ntick} "
          f"{'OK' if ok else 'FAILED'}")
    if not ok:
        dst.unlink(missing_ok=True)
        sys.exit("verification failed — output removed")
    print("\nLoad the -fixed save in Factorio; the achievements warning should be gone.")


if __name__ == "__main__":
    main()
