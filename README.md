# Factorio Binary Patches

**Play how you want â€” and still earn Steam achievements.**

Byte patches for the single-player Factorio binary that keep achievements
working through cheat mode, `/c` console commands, map-editor usage and the
sub-50% playtime restriction. No mods, no DLL injection, no online services â€”
just small, reversible edits to your local `factorio` executable.

[English](README.md) Â· [ç®€ä½“ä¸­æ–‡](docs/README.zh-CN.md) Â· [ç¹é«”ä¸­æ–‡](docs/README.zh-TW.md) Â· [æ—¥æœ¬èªž](docs/README.ja.md) Â· [í•œêµ­ì–´](docs/README.ko.md) Â· [Deutsch](docs/README.de.md) Â· [EspaÃ±ol](docs/README.es.md) Â· [FranÃ§ais](docs/README.fr.md) Â· [Ð ÑƒÑÑÐºÐ¸Ð¹](docs/README.ru.md) Â· [PortuguÃªs (BR)](docs/README.pt-BR.md)

---

## What you get

| Platform | Status | Tool |
| --- | --- | --- |
| **Windows x64** | âœ… **Verified on 2.1.25** â€” achievements toast fires while cheating | [`windows/cheat_achievements.py`](windows/cheat_achievements.py) |
| Linux (ELF) | âœ… Tested on 2.0.76 / Space Age â€” symbol-located, survives updates | [`linux/achievement_unlocker.py`](linux/achievement_unlocker.py) |
| Save-file repair | âœ… Verified on 2.1.25 | [`saves/fix_save.py`](saves/fix_save.py) |

Two separate problems, two separate fixes:

- **Binary gate** â€” the engine refuses to *grant* achievements once it thinks
  the session is dirty. Fixed by patching the executable.
- **Save flag** â€” the save itself is permanently marked "achievements spoiled".
  Fixed by editing the save file (or never letting it be set, which the Windows
  patch does).

You rarely need both, but they are independent and both are included.

---

## Quick start (Windows)

Fastest path is the one-click launcher. It finds your Factorio install, refuses
to run while the game is open, requests elevation only when the folder needs it,
and can be re-run after every Steam update:

```powershell
# double-click apply-patch.cmd, or from a terminal:
.\apply-patch.cmd              # patch
.\apply-patch.cmd --status     # report only
.\apply-patch.cmd --restore    # undo
```

Prefer doing it explicitly? Both layers work on their own:

```powershell
git clone https://github.com/randomix777/factorio-achievement-unlocker.git
cd factorio-achievement-unlocker

python windows\apply_patch.py --status        # auto-discovers the install
python windows\apply_patch.py                 # applies (creates .bak)
python windows\apply_patch.py --restore       # undo

python windows\cheat_achievements.py --status # the patcher itself
python windows\cheat_achievements.py
python windows\cheat_achievements.py --restore
```

Then launch Factorio through Steam as usual. Cheat freely; achievements keep
unlocking.

Already-spoiled save? Repair it separately:

```powershell
python saves\fix_save.py "$env:APPDATA\Factorio\saves\MySave.zip" --check
python saves\fix_save.py "$env:APPDATA\Factorio\saves\MySave.zip"
```

Custom install location:

```powershell
.\apply-patch.cmd --binary "E:\Games\Factorio\bin\x64\factorio.exe"
```

or set `FACTORIO_BIN` once. If the game can't be found the tool says so rather
than guessing silently.

> Close Factorio before patching — Windows locks the executable while it runs.
> `apply_patch.py` checks this for you.

---

## How it works

### 1. `AchievementStats::allowed()` â†’ always `true`

This is the single gate consulted before **any** achievement is granted â€”
roughly 40 call paths (`AchievementStats::on*`, `Achievement::onGainedLocal/Global`,
`Shooter::shootInternal`, `ScenarioExecutionContext::setPlayerWon`, â€¦). It also
drives the "cheat used / editor used" greying-out in the panel and contains the
`<50%` playtime check.

The function entry is rewritten to a 3-byte stub:

```asm
mov al, 1    ; always "allowed"
ret
```

### 2. The Map dirty-flag writers â†’ write `0` instead of `1`

These are what actually **mark the session dirty**. They store directly into
`Map+266h` (cheat) and `Map+267h` (editor) and â€” importantly â€” **do not go
through `allowed()`**. Patching the gate alone is not enough; the save would
still be spoiled.

| Function | Offset | Flag |
| --- | --- | --- |
| `CommandProcessor::cheat` | `+0x851` | `266h` |
| `CommandProcessor::doExecuteCommand` | `+0xB64` | `266h` |
| `CommandProcessor::editor` | `+0x772` | `267h` |
| `InputActionHandler::playerJoinGame` | `+0x98E` | `267h` |
| `LuaPlayer::luaSetController` | `+0x17B` | `267h` |

> âš ï¸ Widely circulated offsets `22Fh` / `230h` are **stale**. On 2.1.x they point
> at unrelated code (`AtlasImage::AtlasImage`, `DeconstructionItemGui`, â€¦).
> Patching them is why several public Windows tools appear to do nothing.

`GL_RunCommandQueue` also writes these flags but writes `0` already â€” untouched.

### 3. Steam push path â€” nothing to patch

`SteamContext::setStat` and `SteamContext::unlockAchievement` were disassembled:
neither references `266h`/`267h`. They only check whether the stats backend is
initialised. So the gate + the flag writers are the complete set.

### 4. Linux: symbol-based, not signature-based

Wube ships the Linux build **unstripped**, so every patch site is located by
mangled function name in `.symtab`. That means the Linux patch keeps working
across Factorio updates without re-deriving anything â€” see
[`linux/achievement_unlocker.py`](linux/achievement_unlocker.py).

---

## How patch sites are located (no hard-coded addresses)

Windows has no symbols, so `cheat_achievements.py` uses **two independent
anchors that must agree**, or it refuses to write:

1. A byte signature unique in `.text` â€” the `allowed()` prologue plus argument
   setup and the `jne +0x123` that skips the cheat block.
2. The cheat/editor gate pair inside the function
   (`cmp byte [rdi+266h],0 / jne` twice), then walk backwards to the nearest
   function prologue.

Both land on RVA `0x1B4570` on the current 2.1.25 build, with anchor 2 at `+0xDE`.

The five flag writers are located structurally rather than by a frozen signature:
every `mov byte [reg+disp32], imm8` targeting `266h`/`267h` is enumerated,
then attributed to a function using the `factorio.pdb` shipped next to the binary
(via `dbghelp.dll`). A site is accepted only if the owning function matches and
the offset inside it is within `±0x20` of the recorded value.

This matters: the 2026-11-29 build recompiled `CommandProcessor::editor` and
changed the short-`jmp` displacement before its store, which broke the old
15-byte signature. The earlier code then reported that site as "already
patched" and silently left one flag writer at `1`.

There is **no force flag**. Unsupported builds produce a clear error instead of
a silently corrupted binary.

---

## The save flag

A Factorio save is a zip; the map is `level.dat0..N`, each chunk zlib-compressed.
Near the end of the stream sits a player-flags structure marked `PF` (`50 46`):

```
... [flag] 00 [tick u64 LE] ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff  50 46 ...
     PF-27                                                                    marker
```

| Field | Offset from `PF` | Clean | After a command |
| --- | --- | --- | --- |
| command-used flag | `-27` (1 byte) | `00` | `01` |
| last-command tick | `-24` (u64 LE) | `ffâ€¦ff` | tick number |

`saves/fix_save.py` clears both. It locates the structure with the stable
`ff*8 + PF` anchor, which is unique in current 2.1.x saves.

> âš ï¸ Do **not** pattern-match `ff ff 00 01 00` across the raw stream. On a real
> 26 MB save that occurs hundreds of times in unrelated data; flipping every
> match corrupts the save. The fixed 18-byte `PF`-header signatures used by some
> public tools also fail on 2.1.25, because byte `PF+9` is not stable.

The tool never writes to the original save â€” it emits `<name>-fixed.zip`, then
re-parses the output and deletes it if verification fails.

---

## Verification

Windows, Factorio **2.1.25 (build 88022, win64, steam)** â€” real headless server
+ RCON against a copy of a genuine save:

| Test | Result |
| --- | --- |
| unpatched + `/c` cheats | save flag `0x00 â†’ 0x01` (spoiled) |
| patched + `/c` cheats | save flag **stays `0x00`** |
| cheat actually applied | `infinity-chest` count `0 â†’ 10`, `cheat_mode false â†’ true` |
| `setStat` / `unlockAchievement` gated? | **no** (disassembled) |
| repaired save loads in game | yes (`Map version 2.1.25-10`, clean exit) |
| **achievement toast while cheating** | **confirmed on the real client** |

Linux, Factorio 2.0.76 / Space Age: all five patches applied and verified by the
original author.

`CHEAT_SHEET.md` went further: 40 cheat commands were executed on 2.1.25 with
before/after state queries. Each command there is marked âœ… verified, âš ï¸ needs a
graphical client, or ðŸ“– documented only.

---

## Compatibility & maintenance

| Topic | Detail |
| --- | --- |
| Windows | Signatures target the 2.x code shape. A major update may break them; the tool then **refuses** rather than guessing. |
| Linux | Symbol-located, survives updates as long as Wube keeps the binary unstripped. |
| Steam updates | Steam overwrites the patched binary every Factorio update. Re-run the tool; it detects the state and re-applies. |
| Modded saves | A **different** gate â€” mods use a separate achievement data file. This patch does not bypass that. |
| Multiplayer | Only your client is affected. Server-side rules still decide what counts. |

---

## Safety

- Only modifies your local copy of the binary. Does not touch saves, settings,
  or Steam data (except that achievements you earn are recorded normally).
- A `.bak` is created next to the binary on first run; `--restore` puts it back.
- Save repairs never overwrite the original â€” always a new `-fixed.zip`.
- Factorio does not checksum the binary, so this does not affect joining servers.

If anything goes wrong: Steam â†’ Factorio â†’ Properties â†’ Installed Files â†’
**Verify integrity of game files** restores the original binary instantly.

---

## Repository layout

```
windows/apply_patch.py           # one-shot helper: discovery, elevation, re-patch
windows/cheat_achievements.py    # the working Windows patch (6 edits)
windows/achievement_unlocker.py  # legacy scaffold - superseded, kept for history
windows/_pe.py                   # minimal PE32+ parser
linux/achievement_unlocker.py    # symbol-based Linux patch (5 edits)
linux/_elf.py                    # minimal ELF64 parser
saves/fix_save.py                # clear the per-save "spoiled" flag
saves/README.md                  # the on-disk flag format
apply-patch.cmd                  # double-click entry point
CHEAT_KEEP_ACHIEVEMENTS.md       # patch internals + verification detail
CHEAT_SHEET.md                   # console cheat reference (verified on 2.1.25)
docs/README.<lang>.md            # translations
```

> `windows/achievement_unlocker.py` is the original untested scaffold based on
> stale `22Fh`/`230h` offsets. It is kept for reference only â€” use
> `cheat_achievements.py`.

---

## Credits

Original Linux research and the initial scaffold: **BeLikeBrett** (MIT).
Windows 2.1.x offsets, the cheat/achievement patch, the save repair tool and the
verification work: **randomix777** (this fork).

Not affiliated with Wube Software. Use at your own risk â€” though everything here
is reversible.

## License

MIT â€” see [LICENSE](LICENSE).

