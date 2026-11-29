# Cheat and still unlock achievements

Patches `factorio.exe` so `/c`, `/cheat` and `/editor` no longer stop achievements
from unlocking in that save.

Only touches your local binary. Creates a `.bak` on first run; `--restore` undoes it.

## Quick start

```powershell
cd D:\factorio-achievement-unlocker

# 1. check what would be changed — writes nothing
python windows\cheat_achievements.py --status

# 2. apply (backup created automatically)
python windows\cheat_achievements.py

# 3. verify
python windows\cheat_achievements.py --status
```

Then launch Factorio normally. Cheat freely; achievements keep working.

Undo:

```powershell
python windows\cheat_achievements.py --restore
```

Custom install:

```powershell
python windows\cheat_achievements.py --binary "E:\Games\Factorio\bin\x64\factorio.exe"
```

## What it patches

### 1. `AchievementStats::allowed()` → always `true`

This is the single gate consulted before **any** achievement is granted — roughly
40 call paths (`AchievementStats::on*`, `Achievement::onGainedLocal/Global`,
`Shooter::shootInternal`, `ScenarioExecutionContext::setPlayerWon`, …). It also
drives the "cheat used / editor used" greying-out in the panel, and contains the
`<50%` playtime check.

Patched entry: `48 89 5C 24 08 …` → `B0 01 C3` (`mov al,1 ; ret`).

### 2. Map dirty-flag writers → write `0` instead of `1`

These are the places that actually **set** the save's "achievements spoiled"
state. They write directly to `Map+266h` (cheat) and `Map+267h` (editor) and do
**not** go through `allowed()`, which is why patching `allowed()` alone is not
enough.

| Function | Offset | Flag |
| --- | --- | --- |
| `CommandProcessor::cheat` | `+0x851` | `266h` |
| `CommandProcessor::doExecuteCommand` | `+0xB64` | `266h` |
| `CommandProcessor::editor` | `+0x772` | `267h` |
| `InputActionHandler::playerJoinGame` | `+0x98E` | `267h` |
| `LuaPlayer::luaSetController` | `+0x17B` | `267h` |

> ⚠️ The widely circulated offsets `22Fh` / `230h` are **stale**. On 2.1.x they
> point at unrelated code (`AtlasImage::AtlasImage`, `DeconstructionItemGui`, …).
> Patching them is why other Windows tools silently do nothing useful.

`GL_RunCommandQueue` also writes these flags but writes `0` already — untouched.

### 3. Steam push path — verified clean, nothing to patch

`SteamContext::setStat` and `SteamContext::unlockAchievement` were disassembled:
neither references `266h`/`267h`. They only check whether the stats backend is
initialised. So `allowed()` + the flag writers are the complete set of gates.

## How the sites are located

No hard-coded RVAs. Two independent anchors must agree:

1. A byte signature unique in `.text` — the `allowed()` prologue plus its
   argument setup and the `jne +0x123` that skips the cheat block.
2. The cheat/editor gate pair inside the function
   (`cmp byte [rdi+266h],0 / jne` twice), then walk backwards to the nearest
   function prologue.

Both land on RVA `0x1B4570` on the current 2.1.25 build, with anchor 2 at `+0xDE`.

The five flag writers are located **structurally**, not by a frozen signature.
Every `mov byte [reg+disp32], imm8` targeting `266h`/`267h` is enumerated, then
attributed to a function via the `factorio.pdb` that ships next to the binary
(through `dbghelp.dll`). A candidate is accepted only if the owning function
matches and the offset inside it is within `±0x20` of the recorded value.

That distinction turned out to matter. The 2026-11-29 build recompiled
`CommandProcessor::editor` and changed the short-`jmp` displacement right before
its store, which broke the old 15-byte signature. The previous code then
reported that site as "already patched" and silently left one flag writer at
`1`. The structural locator finds all five regardless of surrounding code.

If the PDB is missing, or any site cannot be resolved, the tool **refuses to
write**.

## Verified

**Confirmed working in the real game**: with the patch applied to a real Steam
installation, cheats active, achievements still unlocked and the toast fired.

Automated checks below were run on Factorio **2.1.25 (build 88022, win64,
steam)** with a headless server + RCON against a copy of a genuine save
(5 MB, 5 level.dat chunks):

| Test | Result |
| --- | --- |
| unpatched + `/c` cheats | save flag `0x00 → 0x01` (achievements spoiled) |
| patched + `/c` cheats | save flag **stays `0x00`** |
| item actually created | `infinity-chest` count `0 → 10` |
| `cheat_mode` actually on | `false → true` |
| research actually applied | all technologies researched |
| `setStat` / `unlockAchievement` gated? | **no** (disassembled) |
| Steam overwrote `achievements.dat` during the run? | yes, file written |
| **achievement toast while cheating (real client, real install)** | **confirmed** |

### After the 2026-11-29 Steam update

The binary was replaced by Steam (size `49770448 → 49763280`). Re-running the
tool on the new build:

| Test | Result |
| --- | --- |
| signatures still resolve | yes — `allowed()` moved `0x1B4530 → 0x1B4570` |
| all five flag writers located | yes, offset drift `0` |
| patched + `/c` cheats on a real save | save flag **stays `0x00`** |
| cheats applied | `infinity-chest` `→ 13`, `cheat_mode` `true` |
| binary still starts | yes (`2.1.25 build 88022`) |

The stale `.bak` from the previous build was detected and renamed to
`.bak.stale-<timestamp>` rather than being reused, so `--restore` can never
silently roll the game back to an older version.

### End-to-end confirmation

The last mile was verified by the user on the real Steam client with the real
installation patched: with cheats active, achievements still unlocked and the
toast appeared.

This matches the static analysis — `AchievementStats::allowed()` is the only
grant gate, and `SteamContext::setStat` / `SteamContext::unlockAchievement`
contain no additional cheat check, so short-circuiting `allowed()` lets the
grant reach Steam unchanged.

What the automated tests additionally cover: the save is not marked as spoiled
(flag stays `0x00`), which is the part that used to break achievements
permanently even after the gate was bypassed.

## Limits

- **Windows only.** The Linux binary is unstripped and can be patched by symbol
  name; that is a separate, simpler job (see `linux/`).
- **Binary is build-specific.** Signatures target the 2.x code shape. A major
  Factorio update may break them — the tool then refuses rather than guessing.
  Steam overwrites the patch on every update; re-run the tool.
- **Existing spoiled saves stay spoiled.** This prevents *new* spoiling. To fix
  a save that already has flag `1`, use `saves/fix_save.py`.
- **Modded saves are a different gate.** Mods use a separate achievement data
  file; this patch does not bypass that.
- **Multiplayer:** only affects your client's copy. Server-side rules still
  decide what counts on the server.

## Troubleshooting

| Symptom | Meaning |
| --- | --- |
| `anchor ... matched 0 times` | Unsupported/changed build. Update the tool; don't force it. |
| `anchors disagree` | Signature drift. Refusing by design. |
| `already patched` | Nothing to do (Steam update reverted it — re-run). |
| `no backup` on `--restore` | `.bak` was deleted; verify files via Steam. |

If something goes wrong: Steam → Factorio → Properties → Installed Files →
**Verify integrity of game files**, which restores the original binary.
