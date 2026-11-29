# Factorio Binary Patches

**Spiele wie du willst – und sammle trotzdem Steam-Errungenschaften.**

Byte-Patches für die Einzelspieler-`factorio`-Executable, die Errungenschaften
trotz Cheat-Modus, `/c`-Konsolenbefehlen, Karteneditor und der 50 %-Spielzeit-
Sperre freischaltbar halten. Keine Mods, keine DLL-Injection, keine Online-Dienste
– nur kleine, umkehrbare Änderungen an deiner lokalen Executable.

[English](../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · **Deutsch** · [Español](README.es.md) · [Français](README.fr.md) · [Русский](README.ru.md) · [Português (BR)](README.pt-BR.md)

---

## Was du bekommst

| Plattform | Status | Werkzeug |
| --- | --- | --- |
| **Windows x64** | ✅ **Verifiziert auf 2.1.25** – Erfolgsmeldung erscheint trotz Cheats | [`windows/cheat_achievements.py`](../windows/cheat_achievements.py) |
| Linux (ELF) | ✅ Getestet auf 2.0.76 / Space Age – symbolbasiert, updatefest | [`linux/achievement_unlocker.py`](../linux/achievement_unlocker.py) |
| Save-Reparatur | ✅ Verifiziert auf 2.1.25 | [`saves/fix_save.py`](../saves/fix_save.py) |

Das sind eigentlich **zwei getrennte Probleme** mit zwei Lösungen:

- **Binary-Gate** – hält die Engine eine Sitzung für „unsauber“, verweigert sie die
  *Vergabe* von Errungenschaften. Gelöst durch Patchen der Executable.
- **Save-Flag** – der Spielstand selbst wird dauerhaft als „Errungenschaften
  ungültig“ markiert. Gelöst durch Bearbeiten des Saves (oder indem man es gar
  nicht erst setzt – was der Windows-Patch tut).

Beides gleichzeitig braucht man selten, aber sie sind unabhängig – daher sind
beide Werkzeuge enthalten.

---

## Schnellstart (Windows)

```powershell
git clone https://github.com/randomix777/factorio-achievement-unlocker.git
cd factorio-achievement-unlocker

python windows\cheat_achievements.py --status   # prüfen, schreibt nichts
python windows\cheat_achievements.py            # anwenden (erstellt .bak)
python windows\cheat_achievements.py --restore   # rückgängig
```

Danach Factorio wie gewohnt über Steam starten. Fertig – cheaten, Errungenschaften
laufen weiter.

Save schon verdorben? Separat reparieren:

```powershell
python saves\fix_save.py "$env:APPDATA\Factorio\saves\MySave.zip" --check
python saves\fix_save.py "$env:APPDATA\Factorio\saves\MySave.zip"
```

Anderer Installationsort:

```powershell
python windows\cheat_achievements.py --binary "E:\Games\Factorio\bin\x64\factorio.exe"
```

Bei falschem Pfad meldet das Werkzeug das klar, statt still zu raten.

---

## Funktionsweise

### 1. `AchievementStats::allowed()` → gibt immer `true` zurück

Das ist das einzige Gate vor **jeder** Vergabe – rund 40 Aufrufpfade
(`AchievementStats::on*`, `Achievement::onGainedLocal/Global`,
`Shooter::shootInternal`, `ScenarioExecutionContext::setPlayerWon`, …). Es steuert
auch das Ausgrauen der Karten im Panel („Cheat/Editor benutzt“) und enthält die
`<50 %`-Spielzeitprüfung.

Der Funktionsanfang wird zu einem 3-Byte-Stub:

```asm
mov al, 1    ; immer "erlaubt"
ret
```

### 2. Die Map-Dirty-Flag-Schreiber → schreiben `0` statt `1`

Diese markieren die Sitzung tatsächlich als **unsauber**. Sie schreiben direkt
nach `Map+266h` (Cheat) und `Map+267h` (Editor) und laufen – entscheidend –
**nicht** über `allowed()`. Nur das Gate zu patchen reicht nicht; der Spielstand
würde weiterhin verdorben.

| Funktion | Offset | Flag |
| --- | --- | --- |
| `CommandProcessor::cheat` | `+0x851` | `266h` |
| `CommandProcessor::doExecuteCommand` | `+0xB64` | `266h` |
| `CommandProcessor::editor` | `+0x772` | `267h` |
| `InputActionHandler::playerJoinGame` | `+0x98E` | `267h` |
| `LuaPlayer::luaSetController` | `+0x17B` | `267h` |

> ⚠️ Die kursierenden Offsets `22Fh` / `230h` sind **veraltet**. Unter 2.1.x zeigen
> sie auf unrelated Code (`AtlasImage::AtlasImage`, `DeconstructionItemGui`, …).
> Genau deshalb scheinen einige öffentliche Windows-Tools wirkungslos zu sein.

`GL_RunCommandQueue` schreibt diese Flags ebenfalls, aber bereits `0` – unberührt.

### 3. Steam-Übertragung – nichts zu patchen

`SteamContext::setStat` und `SteamContext::unlockAchievement` wurden disassembliert:
keinerlei Referenz auf `266h`/`267h`. Sie prüfen nur, ob das Statistik-Backend
initialisiert ist. Gate + Flag-Schreiber sind also die vollständige Menge.

### 4. Linux: symbolbasiert statt signaturbasiert

Wube liefert den Linux-Build **ungestrippt** aus, daher wird jede Patch-Stelle
über den gemangelten Funktionsnamen in `.symtab` gefunden. Der Linux-Patch
übersteht damit Spielupdates ohne neue Analyse – siehe
[`linux/achievement_unlocker.py`](../linux/achievement_unlocker.py).

---

## Wie die Patch-Stellen gefunden werden (keine festen Adressen)

Windows hat keine Symbole, daher nutzt `cheat_achievements.py` **zwei unabhängige
Anker, die übereinstimmen müssen** – sonst wird nichts geschrieben:

1. Eine in `.text` eindeutige Byte-Signatur – der `allowed()`-Prolog samt
   Argument-Setup und dem `jne +0x123`, das den Cheat-Block überspringt.
2. Das Cheat/Editor-Gate-Paar innerhalb der Funktion
   (`cmp byte [rdi+266h],0 / jne` zweimal), dann rückwärts bis zum nächsten
   Funktionsprolog.

Beide landen auf 2.1.25 bei RVA `0x1B4530`, Anker 2 bei `+0xDE`. Jeder
Flag-Schreiber hat eine eigene 15-Byte-Signatur.

Es gibt **keinen Force-Modus**. Nicht unterstützte Builds erzeugen einen klaren
Fehler statt einer still beschädigten Binary.

---

## Das Save-Flag

Ein Factorio-Save ist ein Zip; die Karte liegt als `level.dat0..N` vor, jeder
Chunk zlib-komprimiert. Nahe dem Ende des Streams sitzt eine Spieler-Flag-Struktur,
markiert durch `PF` (`50 46`):

```
... [flag] 00 [tick u64 LE] ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff  50 46 ...
     PF-27                                                                    Marker
```

| Feld | Offset von `PF` | Sauber | Nach einem Befehl |
| --- | --- | --- | --- |
| Command-Used-Flag | `-27` (1 Byte) | `00` | `01` |
| Letzter-Command-Tick | `-24` (u64 LE) | `ff…ff` | Tick-Wert |

`saves/fix_save.py` löscht beides. Es findet die Struktur über den stabilen
`ff*8 + PF`-Anker, der in aktuellen 2.1.x-Saves eindeutig ist.

> ⚠️ **Nicht** `ff ff 00 01 00` über den rohen Stream suchen. In einem echten
> 26-MB-Save trifft das hunderte Male auf unrelated Daten; jedes Treffer-Byte zu
> kippen zerstört den Spielstand. Die festen 18-Byte-`PF`-Header-Signaturen
> einiger öffentlicher Tools scheitern an 2.1.25 ebenfalls, weil Byte `PF+9`
> nicht stabil ist.

Das Werkzeug schreibt **nie** in das Original – es erzeugt `<name>-fixed.zip`,
parst die Ausgabe erneut und löscht sie, falls die Prüfung fehlschlägt.

---

## Verifiziert

Windows, Factorio **2.1.25 (build 88022, win64, steam)** – echter Headless-Server
plus RCON gegen die Kopie eines echten Saves:

| Test | Ergebnis |
| --- | --- |
| ungepatcht + `/c`-Cheats | Save-Flag `0x00 → 0x01` (verdorben) |
| gepatcht + `/c`-Cheats | Save-Flag **bleibt `0x00`** |
| Cheat wirkt wirklich | `infinity-chest` Anzahl `0 → 10`, `cheat_mode false → true` |
| `setStat` / `unlockAchievement` gegated? | **nein** (disassembliert) |
| reparierter Save lädt im Spiel | ja (`Map version 2.1.25-10`, sauberer Exit) |
| **Erfolgsmeldung trotz Cheats** | **im echten Client bestätigt** |

Linux, Factorio 2.0.76 / Space Age: alle fünf Patches angewendet und vom
ursprünglichen Autor verifiziert.

`CHEAT_SHEET.md` geht weiter: 40 Cheat-Befehle wurden auf 2.1.25 ausgeführt und
mit Vorher/Nachher-Abfragen geprüft. Jeder Befehl ist markiert als ✅ verifiziert,
⚠️ graphischer Client nötig oder 📖 nur dokumentiert.

---

## Kompatibilität & Wartung

| Thema | Details |
| --- | --- |
| Windows | Signaturen zielen auf die 2.x-Codeform. Ein großes Update kann sie brechen; das Werkzeug **verweigert** dann statt zu raten. |
| Linux | Symbolbasiert, übersteht Updates solange Wube ungestrippt ausliefert. |
| Steam-Updates | Steam überschreibt die gepatchte Binary bei jedem Update. Werkzeug erneut ausführen – es erkennt den Zustand und wendet neu an. |
| Modded Saves | Ein **anderes** Gate – Mods nutzen eine separate Achievement-Datendatei. Dieser Patch umgeht das nicht. |
| Multiplayer | Nur dein Client ist betroffen. Serverregeln entscheiden weiterhin, was zählt. |

---

## Sicherheit

- Ändert nur deine lokale Kopie der Binary. Saves, Einstellungen und Steam-Daten
  bleiben unberührt (außer dass verdiente Errungenschaften normal erfasst werden).
- Beim ersten Lauf entsteht ein `.bak` neben der Binary; `--restore` stellt sie wieder her.
- Save-Reparatur überschreibt nie das Original – immer eine neue `-fixed.zip`.
- Factorio prüft keine Checksumme der Binary, Serverbeitritt ist nicht betroffen.

Falls etwas schiefgeht: Steam → Factorio → Eigenschaften → Installierte Dateien →
**Integrität der Spieldateien überprüfen** stellt die Original-Binary sofort wieder her.

---

## Repository-Struktur

```
windows/cheat_achievements.py    # der funktionierende Windows-Patch (6 Stellen)
windows/achievement_unlocker.py  # altes Gerüst - ersetzt, nur historisch
windows/_pe.py                   # minimaler PE32+-Parser
linux/achievement_unlocker.py    # symbolbasierter Linux-Patch (5 Stellen)
linux/_elf.py                    # minimaler ELF64-Parser
saves/fix_save.py                # löscht das "verdorben"-Flag im Save
saves/README.md                  # Format des Save-Flags
CHEAT_KEEP_ACHIEVEMENTS.md       # Patch-Interna + Verifikationsdetails
CHEAT_SHEET.md                   # Konsolen-Cheat-Referenz (auf 2.1.25 geprüft)
docs/README.<lang>.md            # Übersetzungen
```

> `windows/achievement_unlocker.py` ist das ursprüngliche ungetestete Gerüst auf
> Basis veralteter `22Fh`/`230h`-Offsets. Nur als Referenz erhalten – nutze
> `cheat_achievements.py`.

---

## Danksagung

Ursprüngliche Linux-Recherche und erstes Gerüst: **BeLikeBrett** (MIT).
Windows-2.1.x-Offsets, Cheat/Achievement-Patch, Save-Reparatur und Verifikation:
**randomix777** (dieser Fork).

Nicht mit Wube Software verbunden. Nutzung auf eigene Gefahr – wobei hier alles
umkehrbar ist.

## Lizenz

MIT – siehe [LICENSE](../LICENSE).
