# Parches binarios para Factorio

**Juega como quieras y sigue desbloqueando logros de Steam.**

Parches a nivel de byte para el ejecutable de Factorio en un jugador, que mantienen
los logros funcionando a pesar del modo trampa, los comandos de consola `/c`, el
editor de mapas y la restricción de menos del 50 % de tiempo jugado. Sin mods, sin
inyección de DLL, sin servicios en línea: solo pequeños cambios reversibles en tu
ejecutable local.

[English](../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · **Español** · [Français](README.fr.md) · [Русский](README.ru.md) · [Português (BR)](README.pt-BR.md)

---

## Qué incluye

| Plataforma | Estado | Herramienta |
| --- | --- | --- |
| **Windows x64** | ✅ **Verificado en 2.1.25** — el aviso de logro aparece con trampas activas | [`windows/cheat_achievements.py`](../windows/cheat_achievements.py) |
| Linux (ELF) | ✅ Probado en 2.0.76 / Space Age — basado en símbolos, resiste actualizaciones | [`linux/achievement_unlocker.py`](../linux/achievement_unlocker.py) |
| Reparación de partidas | ✅ Verificado en 2.1.25 | [`saves/fix_save.py`](../saves/fix_save.py) |

En realidad son **dos problemas distintos** con dos soluciones:

- **La barrera del binario**: cuando el motor cree que la sesión está "sucia",
  se niega a *otorgar* logros. Se resuelve parcheando el ejecutable.
- **La marca de la partida**: la partida queda marcada permanentemente como
  "logros invalidados". Se resuelve editando el archivo (o evitando que se marque,
  que es lo que hace el parche de Windows).

Rara vez necesitas ambas, pero son independientes y las dos están incluidas.

---

## Inicio rápido (Windows)

```powershell
git clone https://github.com/randomix777/factorio-achievement-unlocker.git
cd factorio-achievement-unlocker

python windows\cheat_achievements.py --status   # inspecciona, no escribe nada
python windows\cheat_achievements.py            # aplica (crea .bak)
python windows\cheat_achievements.py --restore   # deshace
```

Luego inicia Factorio desde Steam como siempre. Ya está: usa trampas y los logros
siguen desbloqueándose.

¿Partida ya arruinada? Repárala aparte:

```powershell
python saves\fix_save.py "$env:APPDATA\Factorio\saves\MySave.zip" --check
python saves\fix_save.py "$env:APPDATA\Factorio\saves\MySave.zip"
```

Otra ubicación de instalación:

```powershell
python windows\cheat_achievements.py --binary "E:\Games\Factorio\bin\x64\factorio.exe"
```

Si la ruta no es correcta, la herramienta lo indica claramente; nunca adivina en silencio.

---

## Cómo funciona

### 1. `AchievementStats::allowed()` → siempre `true`

Es la única barrera consultada antes de otorgar **cualquier** logro: unos 40
caminos de llamada (`AchievementStats::on*`, `Achievement::onGainedLocal/Global`,
`Shooter::shootInternal`, `ScenarioExecutionContext::setPlayerWon`, …). También
controla que las tarjetas se vean grises como "trampa usada / editor usado" y
contiene la comprobación de tiempo jugado `<50 %`.

Se reescribe la entrada de la función con un stub de 3 bytes:

```asm
mov al, 1    ; siempre "permitido"
ret
```

### 2. Los escritores de las marcas de mapa → escriben `0` en vez de `1`

Estos son los que realmente **marcan la sesión como sucia**. Escriben directamente
en `Map+266h` (trampa) y `Map+267h` (editor) y — esto es clave — **no pasan por
`allowed()`**. Parchear solo la barrera no basta; la partida seguiría arruinada.

| Función | Desplazamiento | Marca |
| --- | --- | --- |
| `CommandProcessor::cheat` | `+0x851` | `266h` |
| `CommandProcessor::doExecuteCommand` | `+0xB64` | `266h` |
| `CommandProcessor::editor` | `+0x772` | `267h` |
| `InputActionHandler::playerJoinGame` | `+0x98E` | `267h` |
| `LuaPlayer::luaSetController` | `+0x17B` | `267h` |

> ⚠️ Los desplazamientos `22Fh` / `230h` que circulan están **obsoletos**. En 2.1.x
> apuntan a código no relacionado (`AtlasImage::AtlasImage`,
> `DeconstructionItemGui`, …). Por eso varias herramientas públicas de Windows
> parecen no hacer nada.

`GL_RunCommandQueue` también escribe estas marcas, pero ya escribe `0`: sin tocar.

### 3. La ruta hacia Steam: nada que parchear

Se desensamblaron `SteamContext::setStat` y `SteamContext::unlockAchievement`:
ninguno referencia `266h`/`267h`; solo comprueban si el backend de estadísticas
está inicializado. Así que la barrera más los escritores de marcas son el conjunto completo.

### 4. Linux: por símbolos, no por firmas

Wube distribuye el binario de Linux **sin strippear**, así que cada punto se
localiza por el nombre manglado en `.symtab`. Eso hace que el parche de Linux
siga funcionando entre actualizaciones sin reanálisis: ver
[`linux/achievement_unlocker.py`](../linux/achievement_unlocker.py).

---

## Cómo se localizan los puntos (sin direcciones fijas)

Windows no tiene símbolos, así que `cheat_achievements.py` usa **dos anclas
independientes que deben coincidir**, o no escribe nada:

1. Una firma de bytes única en `.text`: el prólogo de `allowed()`, el montaje de
   argumentos y el `jne +0x123` que salta el bloque de trampas.
2. El par de comprobaciones trampa/editor dentro de la función
   (`cmp byte [rdi+266h],0 / jne` dos veces), y luego retroceder hasta el prólogo
   de función más cercano.

Ambas llegan a RVA `0x1B4530` en 2.1.25, con el ancla 2 en `+0xDE`. Cada escritor
de marca tiene su propia firma de 15 bytes.

**No hay modo forzado.** Las versiones no soportadas dan un error claro en lugar
de un binario silenciosamente corrupto.

---

## La marca de la partida

Una partida de Factorio es un zip; el mapa es `level.dat0..N`, cada fragmento
comprimido con zlib. Cerca del final del flujo hay una estructura de marcas del
jugador identificada por `PF` (`50 46`):

```
... [flag] 00 [tick u64 LE] ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff  50 46 ...
     PF-27                                                                    marca
```

| Campo | Desplazamiento desde `PF` | Limpio | Tras un comando |
| --- | --- | --- | --- |
| Marca de comando usado | `-27` (1 byte) | `00` | `01` |
| Tick del último comando | `-24` (u64 LE) | `ff…ff` | valor del tick |

`saves/fix_save.py` limpia ambos. Localiza la estructura con el ancla estable
`ff*8 + PF`, que es única en las partidas actuales de 2.1.x.

> ⚠️ **No** busques `ff ff 00 01 00` en el flujo crudo. En una partida real de
> 26 MB aparece cientos de veces en datos no relacionados; invertir cada
> coincidencia corrompe la partida. Las firmas fijas de 18 bytes que usan algunas
> herramientas públicas también fallan en 2.1.25, porque el byte `PF+9` no es estable.

La herramienta **nunca** escribe en la partida original: genera `<nombre>-fixed.zip`,
vuelve a analizar la salida y la borra si la verificación falla.

---

## Verificación

Windows, Factorio **2.1.25 (build 88022, win64, steam)** — servidor headless real
más RCON contra una copia de una partida auténtica:

| Prueba | Resultado |
| --- | --- |
| sin parchear + trampas `/c` | marca `0x00 → 0x01` (arruinada) |
| parcheado + trampas `/c` | la marca **se queda en `0x00`** |
| la trampa se aplica de verdad | `infinity-chest` cantidad `0 → 10`, `cheat_mode false → true` |
| ¿`setStat` / `unlockAchievement` tienen barrera? | **no** (desensamblado) |
| la partida reparada carga en el juego | sí (`Map version 2.1.25-10`, salida limpia) |
| **aviso de logro con trampas** | **confirmado en el cliente real** |

Linux, Factorio 2.0.76 / Space Age: los cinco parches aplicados y verificados por
el autor original.

`CHEAT_SHEET.md` va más allá: se ejecutaron 40 comandos de trampa en 2.1.25 con
consultas de estado antes/después. Cada comando está marcado ✅ verificado,
⚠️ requiere cliente gráfico o 📖 solo documentado.

---

## Compatibilidad y mantenimiento

| Tema | Detalle |
| --- | --- |
| Windows | Las firmas apuntan a la forma del código 2.x. Una actualización mayor puede romperlas; en ese caso la herramienta **se niega** en vez de adivinar. |
| Linux | Basado en símbolos; sobrevive actualizaciones mientras Wube no strippee. |
| Actualizaciones de Steam | Steam sobrescribe el binario parcheado en cada actualización. Vuelve a ejecutar la herramienta; detecta el estado y reaplica. |
| Partidas con mods | Es **otra** barrera: los mods usan un archivo de logros separado. Este parche no lo evita. |
| Multijugador | Solo afecta a tu cliente. El servidor sigue decidiendo qué cuenta. |

---

## Seguridad

- Solo modifica tu copia local del binario. No toca partidas, ajustes ni datos de
  Steam (salvo que los logros que ganes se registran normalmente).
- En la primera ejecución crea un `.bak` junto al binario; `--restore` lo restaura.
- La reparación de partidas nunca sobrescribe el original: siempre genera un
  nuevo `-fixed.zip`.
- Factorio no verifica checksums del binario, así que no afecta a unirse a servidores.

Si algo sale mal: Steam → Factorio → Propiedades → Archivos instalados →
**Verificar integridad de los archivos del juego** restaura el binario original al instante.

---

## Estructura del repositorio

```
windows/cheat_achievements.py    # el parche funcional de Windows (6 ediciones)
windows/achievement_unlocker.py  # andamio antiguo - reemplazado, solo histórico
windows/_pe.py                   # parser PE32+ mínimo
linux/achievement_unlocker.py    # parche Linux basado en símbolos (5 ediciones)
linux/_elf.py                    # parser ELF64 mínimo
saves/fix_save.py                # limpia la marca de "arruinada"
saves/README.md                  # formato de la marca
CHEAT_KEEP_ACHIEVEMENTS.md       # interioridades del parche + verificación
CHEAT_SHEET.md                   # referencia de comandos (probada en 2.1.25)
docs/README.<lang>.md            # traducciones
```

> `windows/achievement_unlocker.py` es el andamio original sin probar, basado en
> desplazamientos obsoletos `22Fh`/`230h`. Se conserva solo como referencia: usa
> `cheat_achievements.py`.

---

## Créditos

Investigación original de Linux y andamio inicial: **BeLikeBrett** (MIT).
Desplazamientos de Windows 2.1.x, parche trampa/logros, herramienta de reparación
y verificación: **randomix777** (este fork).

Sin relación con Wube Software. Úsalo bajo tu responsabilidad, aunque todo aquí es reversible.

## Licencia

MIT — ver [LICENSE](../LICENSE).
