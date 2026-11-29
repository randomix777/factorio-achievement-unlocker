# Patches binários para Factorio

**Jogue do jeito que quiser — e continue conquistando as conquistas da Steam.**

Patches em nível de byte para o executável do Factorio single-player, que mantêm
as conquistas funcionando apesar do modo cheat, comandos de console `/c`, editor
de mapas e a restrição de menos de 50 % de tempo jogado. Sem mods, sem injeção de
DLL, sem serviços online — apenas pequenas alterações reversíveis no seu
executável local.

[English](../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Français](README.fr.md) · [Русский](README.ru.md) · **Português (BR)**

---

## O que você recebe

| Plataforma | Status | Ferramenta |
| --- | --- | --- |
| **Windows x64** | ✅ **Verificado no 2.1.25** — a conquista aparece mesmo usando cheats | [`windows/cheat_achievements.py`](../windows/cheat_achievements.py) |
| Linux (ELF) | ✅ Testado no 2.0.76 / Space Age — baseado em símbolos, resiste a updates | [`linux/achievement_unlocker.py`](../linux/achievement_unlocker.py) |
| Reparo de save | ✅ Verificado no 2.1.25 | [`saves/fix_save.py`](../saves/fix_save.py) |

Na verdade são **dois problemas distintos**, com duas soluções:

- **A barreira no binário** — assim que o motor considera a sessão "suja", ele se
  recusa a *conceder* conquistas. Resolvido com patch no executável.
- **A marca no save** — o próprio save fica permanentemente marcado como
  "conquistas invalidadas". Resolvido editando o arquivo (ou evitando que a marca
  seja gravada, que é o que o patch do Windows faz).

Raramente você precisa das duas coisas, mas são independentes e ambas estão incluídas.

---

## Início rápido (Windows)

```powershell
git clone https://github.com/randomix777/factorio-achievement-unlocker.git
cd factorio-achievement-unlocker

python windows\cheat_achievements.py --status   # inspeciona, não grava nada
python windows\cheat_achievements.py            # aplica (cria .bak)
python windows\cheat_achievements.py --restore   # desfaz
```

Depois inicie o Factorio pela Steam normalmente. Pronto — use cheats à vontade, as
conquistas continuam aparecendo.

Save já estragado? Conserte separadamente:

```powershell
python saves\fix_save.py "$env:APPDATA\Factorio\saves\MySave.zip" --check
python saves\fix_save.py "$env:APPDATA\Factorio\saves\MySave.zip"
```

Outro local de instalação:

```powershell
python windows\cheat_achievements.py --binary "E:\Games\Factorio\bin\x64\factorio.exe"
```

Se o caminho estiver errado, a ferramenta avisa claramente; nunca tenta adivinhar.

---

## Como funciona

### 1. `AchievementStats::allowed()` → sempre retorna `true`

É a única barreira consultada antes de conceder **qualquer** conquista — cerca de
40 caminhos de chamada (`AchievementStats::on*`,
`Achievement::onGainedLocal/Global`, `Shooter::shootInternal`,
`ScenarioExecutionContext::setPlayerWon`, …). Ela também controla o
acinzentamento dos cards como "cheat usado / editor usado" e contém a verificação
de tempo jogado `<50 %`.

O início da função é reescrito para um stub de 3 bytes:

```asm
mov al, 1    ; sempre "permitido"
ret
```

### 2. Os gravadores das marcas do mapa → gravam `0` em vez de `1`

São eles que de fato **marcam a sessão como suja**. Escrevem direto em
`Map+266h` (cheat) e `Map+267h` (editor) e — ponto crucial — **não passam por
`allowed()`**. Corrigir só a barreira não basta; o save continuaria marcado.

| Função | Offset | Marca |
| --- | --- | --- |
| `CommandProcessor::cheat` | `+0x851` | `266h` |
| `CommandProcessor::doExecuteCommand` | `+0xB64` | `266h` |
| `CommandProcessor::editor` | `+0x772` | `267h` |
| `InputActionHandler::playerJoinGame` | `+0x98E` | `267h` |
| `LuaPlayer::luaSetController` | `+0x17B` | `267h` |

> ⚠️ Os offsets `22Fh` / `230h` que circulam estão **desatualizados**. No 2.1.x
> apontam para código não relacionado (`AtlasImage::AtlasImage`,
> `DeconstructionItemGui`, …). É por isso que várias ferramentas públicas para
> Windows parecem não fazer nada.

`GL_RunCommandQueue` também grava essas marcas, mas já grava `0` — não é tocado.

### 3. O caminho até a Steam — nada a patchear

`SteamContext::setStat` e `SteamContext::unlockAchievement` foram desmontados:
nenhum referencia `266h`/`267h`. Eles apenas verificam se o backend de
estatísticas está inicializado. Então barreira + gravadores são o conjunto completo.

### 4. Linux: por símbolos, não por assinaturas

A Wube distribui o binário Linux **sem strip**, então cada ponto é localizado pelo
nome mangled em `.symtab`. Isso faz o patch de Linux sobreviver a atualizações sem
reanálise — veja [`linux/achievement_unlocker.py`](../linux/achievement_unlocker.py).

---

## Como os pontos são localizados (sem endereços fixos)

O Windows não tem símbolos, então `cheat_achievements.py` usa **duas âncoras
independentes que precisam concordar**, ou não grava nada:

1. Uma assinatura de bytes única em `.text` — o prólogo de `allowed()`, o setup de
   argumentos e o `jne +0x123` que pula o bloco de cheats.
2. O par de verificações cheat/editor dentro da função
   (`cmp byte [rdi+266h],0 / jne` duas vezes), depois volta até o prólogo de função
   mais próximo.

Ambas chegam a RVA `0x1B4530` no 2.1.25, com a âncora 2 em `+0xDE`. Cada gravador
de marca tem sua própria assinatura de 15 bytes.

**Não existe modo forçado.** Builds não suportadas geram um erro claro em vez de um
binário silenciosamente corrompido.

---

## A marca no save

Um save de Factorio é um zip; o mapa é `level.dat0..N`, cada pedaço comprimido com
zlib. Perto do fim do stream há uma estrutura de marcas do jogador identificada por
`PF` (`50 46`):

```
... [flag] 00 [tick u64 LE] ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff  50 46 ...
     PF-27                                                                    marca
```

| Campo | Offset a partir de `PF` | Limpo | Depois de um comando |
| --- | --- | --- | --- |
| Marca de comando usado | `-27` (1 byte) | `00` | `01` |
| Tick do último comando | `-24` (u64 LE) | `ff…ff` | valor do tick |

`saves/fix_save.py` limpa os dois. Ele localiza a estrutura com a âncora estável
`ff*8 + PF`, que é única nos saves atuais do 2.1.x.

> ⚠️ **Não** procure `ff ff 00 01 00` no stream cru. Num save real de 26 MB isso
> aparece centenas de vezes em dados não relacionados; inverter cada ocorrência
> corrompe o save. As assinaturas fixas de 18 bytes usadas por algumas ferramentas
> públicas também falham no 2.1.25, porque o byte `PF+9` não é estável.

A ferramenta **nunca** grava no save original — gera `<nome>-fixed.zip`, analisa a
saída novamente e a apaga se a verificação falhar.

---

## Verificação

Windows, Factorio **2.1.25 (build 88022, win64, steam)** — servidor headless real
mais RCON, numa cópia de um save autêntico:

| Teste | Resultado |
| --- | --- |
| sem patch + cheats `/c` | marca `0x00 → 0x01` (estragado) |
| com patch + cheats `/c` | a marca **permanece `0x00`** |
| o cheat realmente aplica | `infinity-chest` quantidade `0 → 10`, `cheat_mode false → true` |
| `setStat` / `unlockAchievement` têm barreira? | **não** (desmontado) |
| o save reparado carrega no jogo | sim (`Map version 2.1.25-10`, saída limpa) |
| **conquista aparecendo ao usar cheats** | **confirmado no cliente real** |

Linux, Factorio 2.0.76 / Space Age: os cinco patches aplicados e verificados pelo
autor original.

`CHEAT_SHEET.md` vai além: 40 comandos de cheat foram executados no 2.1.25 com
consultas de estado antes/depois. Cada comando está marcado ✅ verificado,
⚠️ precisa de cliente gráfico ou 📖 apenas documentado.

---

## Compatibilidade e manutenção

| Tema | Detalhe |
| --- | --- |
| Windows | As assinaturas miram a forma do código 2.x. Uma atualização grande pode quebrá-las; nesse caso a ferramenta **se recusa** em vez de adivinhar. |
| Linux | Baseado em símbolos; sobrevive a updates enquanto a Wube não fizer strip. |
| Updates da Steam | A Steam sobrescreve o binário patchado a cada atualização. Rode a ferramenta de novo; ela detecta o estado e reaplica. |
| Saves com mods | É **outra** barreira — mods usam um arquivo de conquistas separado. Este patch não contorna isso. |
| Multiplayer | Afeta só o seu cliente. As regras do servidor continuam decidindo. |

---

## Segurança

- Modifica apenas sua cópia local do binário. Não mexe em saves, configurações ou
  dados da Steam (exceto que conquistas obtidas são registradas normalmente).
- Um `.bak` é criado ao lado do binário na primeira execução; `--restore` restaura.
- O reparo de save nunca sobrescreve o original — sempre gera um novo `-fixed.zip`.
- O Factorio não verifica checksum do binário, então não afeta entrar em servidores.

Se algo der errado: Steam → Factorio → Propriedades → Arquivos instalados →
**Verificar integridade dos arquivos do jogo** restaura o binário original na hora.

---

## Estrutura do repositório

```
windows/cheat_achievements.py    # o patch funcional do Windows (6 edições)
windows/achievement_unlocker.py  # andaime antigo - substituído, só histórico
windows/_pe.py                   # parser PE32+ mínimo
linux/achievement_unlocker.py    # patch Linux baseado em símbolos (5 edições)
linux/_elf.py                    # parser ELF64 mínimo
saves/fix_save.py                # limpa a marca de "estragado"
saves/README.md                  # formato da marca no save
CHEAT_KEEP_ACHIEVEMENTS.md       # interior do patch + detalhes de verificação
CHEAT_SHEET.md                   # referência de comandos (testada no 2.1.25)
docs/README.<lang>.md            # traduções
```

> `windows/achievement_unlocker.py` é o andaime original não testado, baseado em
> offsets desatualizados `22Fh`/`230h`. Mantido só como referência — use
> `cheat_achievements.py`.

---

## Créditos

Pesquisa original do Linux e andaime inicial: **BeLikeBrett** (MIT).
Offsets do Windows 2.1.x, patch cheat/conquistas, ferramenta de reparo e
verificação: **randomix777** (este fork).

Sem vínculo com a Wube Software. Use por sua conta e risco — mas tudo aqui é reversível.

## Licença

MIT — veja [LICENSE](../LICENSE).
