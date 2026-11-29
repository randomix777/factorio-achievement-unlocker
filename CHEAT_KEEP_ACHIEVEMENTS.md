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

Both land on RVA `0x1B4530` on 2.1.25, with anchor 2 at `+0xDE`.

Each flag writer has its own 15-byte signature. If any site is missing or
matches more than once the tool **refuses to write**.

## Verified

Against Factorio **2.1.25 (build 88022, win64, steam)**, headless server + RCON,
using a copy of a genuine 2.1.25 save (`2026.zip`, 5 MB, 5 level.dat chunks):

| Test | Result |
| --- | --- |
| unpatched + `/c` cheats | save flag `0x00 → 0x01` (achievements spoiled) |
| patched + `/c` cheats | save flag **stays `0x00`** |
| item actually created | `infinity-chest` count `0 → 10` |
| `cheat_mode` actually on | `false → true` |
| research actually applied | all technologies researched |
| `setStat` / `unlockAchievement` gated? | **no** (disassembled) |
| Steam overwrote `achievements.dat` during the run? | yes, file written |

### What is still NOT verified

- **No achievement was actually observed being granted end to end.** The save's
  `AchievementStats` table only holds state for already-earned entries; it did
  not change in the test because the scripted actions did not trip a specific
  achievement condition. Proving a new grant requires a graphical client where
  you can see the achievement toast.
- **The real game client was never launched patched.** Steam refuses to start
  the game outside the client (`Steam requires game restart`), and the server
  path cannot observe achievement toasts. So the patch is verified at the
  level of *save state and disassembly*, not by watching a toast appear.
- **Your live install was never touched.** All tests used throwaway copies.

If you want the last mile confirmed, patch your real `factorio.exe`, start
Factorio through Steam, enable `cheat_mode`, then do something trivial that has
an achievement attached (e.g. place a chest for `automate-this`, or hand-craft
one item) and watch for the toast.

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
