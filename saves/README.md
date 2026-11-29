# Re-enabling achievements in a Factorio save

Tools in this folder deal with the **per-save** achievements flag, which is
separate from the binary-level "modded / editor" gate handled by the scripts
in `../windows` and `../linux`.

## When this is the right fix

Factorio disables achievements for a save when a **script / cheat command**
runs in it:

| Command | Disables achievements? |
| --- | --- |
| `/time`, `/help`, `/seed`, `/color`, `/unlock-tips`, `/reset-tips`, `/alerts`, `/evolution`, `/screenshot` | **No** |
| `/c`, `/sc`, `/mc`, `/measured-command` | **Yes** |
| `/cheat`, `/editor` | **Yes** |

The flag lives inside the save, not in the game data, so editing the binary
does nothing for it. Conversely, clearing the save flag does **not** re-enable
achievements if the save was made with mods — that is a different gate.

## The flag

A Factorio save is a zip. The map is serialised as `level.dat0..N`, each chunk
zlib-compressed (the stream is split at 1 MB boundaries). Near the end of the
stream there is a player-flags structure marked by `PF` (`50 46`):

```
... [flag] 00 [tick u64 LE] ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff  50 46 ...
     PF-27                                                                    marker
```

| Field | Offset from `PF` | Clean | After a command |
| --- | --- | --- | --- |
| command-used flag | `-27` (1 byte) | `00` | `01` |
| last-command tick | `-24` (u64 LE) | `ff ff ff ff ff ff ff ff` | tick number |

The command *history* strings elsewhere in the save (`command-ran`,
`command-will-disable-achievements`) are just a log and are not consulted.

## Locating it safely

Anchor on:

```
ff ff ff ff ff ff ff ff 50 46
```

i.e. eight `0xff` bytes immediately followed by `PF`. This is unique in
current 2.1.x saves and survives chunk-boundary shifts.

Do **not** anchor on the literal header bytes after `PF`. Community tools use
an 18-byte fixed signature such as:

```
50 46 00 00 00 00 00 00 00 00 01 00 00 00 00 00 01 00
```

The byte at `PF+9` is not stable — it is `0x01` on some saves and `0x00` on
others. Tools built on that signature fail with
`PF structure not found` on 2.1.25.

Also do **not** pattern-match `ff ff 00 01 00` across the raw stream. On a
real 26 MB save that pattern occurs hundreds of times in unrelated data, and
flipping every match corrupts the save.

## Usage

```powershell
# inspect only — never writes
python fix_save.py "$env:APPDATA\Factorio\saves\MySave.zip" --check

# repair: writes MySave-fixed.zip, original untouched
python fix_save.py "$env:APPDATA\Factorio\saves\MySave.zip"
```

The tool refuses to act when:

* the anchor is missing or matches more than once
* the flag byte is neither `00` nor `01`
* the target structure is too close to the start of the stream

After writing it re-parses the output and deletes it if verification fails.

## Verified behaviour

Checked against Factorio **2.1.25 (build 88022, win64, steam)**:

* clean save reports `flag=0x00 tick=never`
* a save with the flag forced to `01` reports `achievements DISABLED`
* after repair the output re-reads as `flag=0x00 tick=never`
* the repaired save loads in the real game
  (`Map version 2.1.25-10`, 60 benchmark ticks, clean exit)

## Limits

* **Single player / save file only.** Dedicated servers decide for themselves;
  editing a local copy changes nothing about the server.
* Achievements already permanently missed are not retroactively granted — the
  repair only allows future ones in that save.
* Modded saves use a separate achievement data file; clearing this flag does
  not bypass the mod gate.
