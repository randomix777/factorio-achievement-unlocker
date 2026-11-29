# Patchs binaires pour Factorio

**Jouez comme vous voulez — et débloquez quand même les succès Steam.**

Des patchs au niveau de l'octet pour l'exécutable de Factorio en solo, qui
maintiennent le déblocage des succès malgré le mode triche, les commandes console
`/c`, l'éditeur de carte et la restriction de moins de 50 % de temps de jeu.
Pas de mods, pas d'injection de DLL, pas de services en ligne — juste de petites
modifications réversibles sur votre exécutable local.

[English](../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Español](README.es.md) · **Français** · [Русский](README.ru.md) · [Português (BR)](README.pt-BR.md)

---

## Ce que vous obtenez

| Plateforme | État | Outil |
| --- | --- | --- |
| **Windows x64** | ✅ **Vérifié sur 2.1.25** — le succès s'affiche même en trichant | [`windows/cheat_achievements.py`](../windows/cheat_achievements.py) |
| Linux (ELF) | ✅ Testé sur 2.0.76 / Space Age — basé sur les symboles, résiste aux mises à jour | [`linux/achievement_unlocker.py`](../linux/achievement_unlocker.py) |
| Réparation de sauvegarde | ✅ Vérifié sur 2.1.25 | [`saves/fix_save.py`](../saves/fix_save.py) |

Ce sont en fait **deux problèmes distincts**, avec deux solutions :

- **La barrière du binaire** — dès que le moteur estime la session « sale », il
  refuse d'*attribuer* les succès. Réglé en patchant l'exécutable.
- **Le marqueur de sauvegarde** — la sauvegarde elle-même est marquée
  définitivement « succès invalidés ». Réglé en éditant le fichier (ou en évitant
  qu'il soit posé, ce que fait le patch Windows).

Il est rare d'avoir besoin des deux, mais ils sont indépendants et les deux outils
sont fournis.

---

## Démarrage rapide (Windows)

```powershell
git clone https://github.com/randomix777/factorio-achievement-unlocker.git
cd factorio-achievement-unlocker

python windows\cheat_achievements.py --status   # inspecte, n'écrit rien
python windows\cheat_achievements.py            # applique (crée un .bak)
python windows\cheat_achievements.py --restore   # annule
```

Lancez ensuite Factorio via Steam comme d'habitude. C'est tout — trichez, les
succès continuent de se débloquer.

Sauvegarde déjà abîmée ? Réparez-la séparément :

```powershell
python saves\fix_save.py "$env:APPDATA\Factorio\saves\MySave.zip" --check
python saves\fix_save.py "$env:APPDATA\Factorio\saves\MySave.zip"
```

Autre emplacement d'installation :

```powershell
python windows\cheat_achievements.py --binary "E:\Games\Factorio\bin\x64\factorio.exe"
```

Si le chemin est incorrect, l'outil le signale clairement ; il ne devine jamais en silence.

---

## Fonctionnement

### 1. `AchievementStats::allowed()` → renvoie toujours `true`

C'est la seule barrière consultée avant l'attribution de **n'importe quel**
succès — environ 40 chemins d'appel (`AchievementStats::on*`,
`Achievement::onGainedLocal/Global`, `Shooter::shootInternal`,
`ScenarioExecutionContext::setPlayerWon`, …). Elle pilote aussi le grisage des
cartes « triche/éditeur utilisés » et contient la vérification des `<50 %` de temps de jeu.

L'entrée de la fonction est réécrite en un stub de 3 octets :

```asm
mov al, 1    ; toujours « autorisé »
ret
```

### 2. Les écrivains des marqueurs de carte → écrivent `0` au lieu de `1`

Ce sont eux qui **marquent réellement la session comme sale**. Ils écrivent
directement dans `Map+266h` (triche) et `Map+267h` (éditeur) et — point crucial —
**ne passent pas par `allowed()`**. Patcher la barrière seule ne suffit pas ; la
sauvegarde resterait abîmée.

| Fonction | Décalage | Marqueur |
| --- | --- | --- |
| `CommandProcessor::cheat` | `+0x851` | `266h` |
| `CommandProcessor::doExecuteCommand` | `+0xB64` | `266h` |
| `CommandProcessor::editor` | `+0x772` | `267h` |
| `InputActionHandler::playerJoinGame` | `+0x98E` | `267h` |
| `LuaPlayer::luaSetController` | `+0x17B` | `267h` |

> ⚠️ Les décalages `22Fh` / `230h` qui circulent sont **obsolètes**. En 2.1.x ils
> pointent vers du code sans rapport (`AtlasImage::AtlasImage`,
> `DeconstructionItemGui`, …). C'est pourquoi plusieurs outils Windows publics
> semblent ne rien faire.

`GL_RunCommandQueue` écrit aussi ces marqueurs, mais écrit déjà `0` — non touché.

### 3. La route vers Steam — rien à patcher

`SteamContext::setStat` et `SteamContext::unlockAchievement` ont été désassemblés :
aucun ne référence `266h`/`267h`. Ils vérifient seulement que le backend de
statistiques est initialisé. La barrière plus les écrivains de marqueurs forment
donc l'ensemble complet.

### 4. Linux : par symboles, pas par signatures

Wube livre le binaire Linux **non strippé**, donc chaque point est localisé par
son nom manglé dans `.symtab`. Le patch Linux survit ainsi aux mises à jour sans
réanalyse — voir [`linux/achievement_unlocker.py`](../linux/achievement_unlocker.py).

---

## Localisation des points de patch (aucune adresse codée en dur)

Windows n'a pas de symboles, donc `cheat_achievements.py` utilise **deux ancres
indépendantes qui doivent concorder**, sinon il n'écrit rien :

1. Une signature d'octets unique dans `.text` — le prologue de `allowed()`, la
   mise en place des arguments et le `jne +0x123` qui saute le bloc de triche.
2. La paire de tests triche/éditeur dans la fonction
   (`cmp byte [rdi+266h],0 / jne` deux fois), puis remontée jusqu'au prologue de
   fonction le plus proche.

Les deux aboutissent à RVA `0x1B4530` sur 2.1.25, l'ancre 2 à `+0xDE`. Chaque
écrivain de marqueur possède sa propre signature de 15 octets.

**Aucun mode forcé.** Une version non prise en charge produit une erreur claire
plutôt qu'un binaire silencieusement corrompu.

---

## Le marqueur de sauvegarde

Une sauvegarde Factorio est un zip ; la carte est `level.dat0..N`, chaque fragment
compressé en zlib. Près de la fin du flux se trouve une structure de marqueurs du
joueur repérée par `PF` (`50 46`) :

```
... [flag] 00 [tick u64 LE] ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff  50 46 ...
     PF-27                                                                    marqueur
```

| Champ | Décalage depuis `PF` | Propre | Après une commande |
| --- | --- | --- | --- |
| Marqueur de commande utilisée | `-27` (1 octet) | `00` | `01` |
| Tick de la dernière commande | `-24` (u64 LE) | `ff…ff` | valeur du tick |

`saves/fix_save.py` efface les deux. Il localise la structure avec l'ancre stable
`ff*8 + PF`, unique dans les sauvegardes 2.1.x actuelles.

> ⚠️ **Ne cherchez pas** `ff ff 00 01 00` dans le flux brut. Dans une vraie
> sauvegarde de 26 Mo, ce motif apparaît des centaines de fois dans des données
> sans rapport ; inverser chaque correspondance corrompt la sauvegarde. Les
> signatures fixes de 18 octets utilisées par certains outils publics échouent
> aussi sur 2.1.25, car l'octet `PF+9` n'est pas stable.

L'outil n'écrit **jamais** dans la sauvegarde d'origine — il produit
`<nom>-fixed.zip`, réanalyse la sortie et la supprime si la vérification échoue.

---

## Vérification

Windows, Factorio **2.1.25 (build 88022, win64, steam)** — serveur headless réel
plus RCON, sur une copie d'une vraie sauvegarde :

| Test | Résultat |
| --- | --- |
| non patché + triches `/c` | marqueur `0x00 → 0x01` (abîmée) |
| patché + triches `/c` | le marqueur **reste à `0x00`** |
| la triche s'applique vraiment | `infinity-chest` quantité `0 → 10`, `cheat_mode false → true` |
| `setStat` / `unlockAchievement` filtrés ? | **non** (désassemblé) |
| la sauvegarde réparée se charge | oui (`Map version 2.1.25-10`, sortie propre) |
| **succès affiché en trichant** | **confirmé sur le client réel** |

Linux, Factorio 2.0.76 / Space Age : les cinq patchs appliqués et vérifiés par
l'auteur original.

`CHEAT_SHEET.md` va plus loin : 40 commandes de triche ont été exécutées sur
2.1.25 avec des relevés d'état avant/après. Chaque commande est marquée ✅ vérifiée,
⚠️ nécessite un client graphique, ou 📖 documentée seulement.

---

## Compatibilité et maintenance

| Sujet | Détail |
| --- | --- |
| Windows | Les signatures ciblent la forme du code 2.x. Une grosse mise à jour peut les casser ; l'outil **refuse** alors plutôt que de deviner. |
| Linux | Basé sur les symboles ; survit aux mises à jour tant que Wube ne strippe pas. |
| Mises à jour Steam | Steam écrase le binaire patché à chaque mise à jour. Relancez l'outil ; il détecte l'état et réapplique. |
| Sauvegardes moddées | C'est une **autre** barrière — les mods utilisent un fichier de succès séparé. Ce patch ne la contourne pas. |
| Multijoueur | Seul votre client est affecté. Les règles du serveur décident toujours. |

---

## Sécurité

- Ne modifie que votre copie locale du binaire. Ne touche ni aux sauvegardes, ni
  aux réglages, ni aux données Steam (sauf que les succès obtenus sont enregistrés normalement).
- Un `.bak` est créé à côté du binaire au premier lancement ; `--restore` le remet en place.
- La réparation ne écrase jamais l'original — toujours un nouveau `-fixed.zip`.
- Factorio ne vérifie pas de somme de contrôle du binaire : aucun impact sur la
  connexion aux serveurs.

En cas de problème : Steam → Factorio → Propriétés → Fichiers installés →
**Vérifier l'intégrité des fichiers du jeu** restaure immédiatement le binaire d'origine.

---

## Structure du dépôt

```
windows/cheat_achievements.py    # le patch Windows fonctionnel (6 modifications)
windows/achievement_unlocker.py  # ancien échafaudage - remplacé, historique
windows/_pe.py                   # parseur PE32+ minimal
linux/achievement_unlocker.py    # patch Linux basé sur les symboles (5 modifications)
linux/_elf.py                    # parseur ELF64 minimal
saves/fix_save.py                # efface le marqueur « abîmée »
saves/README.md                  # format du marqueur
CHEAT_KEEP_ACHIEVEMENTS.md       # interne du patch + détails de vérification
CHEAT_SHEET.md                   # référence des commandes (testée sur 2.1.25)
docs/README.<lang>.md            # traductions
```

> `windows/achievement_unlocker.py` est l'échafaudage original non testé, basé sur
> des décalages obsolètes `22Fh`/`230h`. Conservé pour référence uniquement —
> utilisez `cheat_achievements.py`.

---

## Crédits

Recherche Linux initiale et échafaudage : **BeLikeBrett** (MIT).
Décalages Windows 2.1.x, patch triche/succès, outil de réparation et vérification :
**randomix777** (ce fork).

Non affilié à Wube Software. À utiliser à vos risques — mais tout ici est réversible.

## Licence

MIT — voir [LICENSE](../LICENSE).
