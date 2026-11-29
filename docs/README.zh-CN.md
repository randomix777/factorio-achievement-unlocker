# Factorio 二进制补丁

**想怎么玩就怎么玩 —— 同时照常解锁 Steam 成就。**

针对单机版 Factorio 可执行文件的字节补丁，让你在用作弊模式、`/c` 控制台命令、
地图编辑器、以及游玩时长不足 50% 的情况下，成就依然正常解锁。
不用 mod、不注入 DLL、不联网 —— 只对本地 `factorio` 可执行文件做少量可逆修改。

[English](../README.md) · **简体中文** · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Français](README.fr.md) · [Русский](README.ru.md) · [Português (BR)](README.pt-BR.md)

---

## 提供什么

| 平台 | 状态 | 工具 |
| --- | --- | --- |
| **Windows x64** | ✅ **已在 2.1.25 实测** —— 作弊时成就弹窗正常出现 | [`windows/cheat_achievements.py`](../windows/cheat_achievements.py) |
| Linux (ELF) | ✅ 已在 2.0.76 / Space Age 实测 —— 按符号定位，可跨版本 | [`linux/achievement_unlocker.py`](../linux/achievement_unlocker.py) |
| 存档修复 | ✅ 已在 2.1.25 实测 | [`saves/fix_save.py`](../saves/fix_save.py) |

这里其实是**两个独立的问题**，对应两种修复：

- **程序闸门** —— 引擎一旦认为本次游戏「不干净」，就拒绝*发放*成就。靠修改可执行文件解决。
- **存档标记** —— 存档本身被永久标记为「成就已失效」。靠修改存档解决（或者从一开始就不让它被置位 —— Windows 补丁做的事）。

通常不需要两个都用，但它们彼此独立，工具都提供了。

---

## 快速开始（Windows）

```powershell
git clone https://github.com/randomix777/factorio-achievement-unlocker.git
cd factorio-achievement-unlocker

python windows\cheat_achievements.py --status   # 只检查，不写入
python windows\cheat_achievements.py            # 应用（自动生成 .bak）
python windows\cheat_achievements.py --restore   # 还原
```

然后照常通过 Steam 启动 Factorio。就这样 —— 随便作弊，成就照常解锁。

存档已经脏了？单独修：

```powershell
python saves\fix_save.py "$env:APPDATA\Factorio\saves\MySave.zip" --check
python saves\fix_save.py "$env:APPDATA\Factorio\saves\MySave.zip"
```

自定义安装路径：

```powershell
python windows\cheat_achievements.py --binary "E:\Games\Factorio\bin\x64\factorio.exe"
```

路径不对时工具会明确报错，不会静默猜一个。

---

## 原理

### 1. `AchievementStats::allowed()` → 永远返回 `true`

这是发放**任何**成就之前唯一的闸门 —— 约 40 条调用路径
（`AchievementStats::on*`、`Achievement::onGainedLocal/Global`、
`Shooter::shootInternal`、`ScenarioExecutionContext::setPlayerWon` …）。
它还决定面板上是否把成就卡灰掉成「作弊/编辑器」，并包含游玩时长 `<50%` 的检查。

函数入口被改写成 3 字节桩：

```asm
mov al, 1    ; 永远「允许」
ret
```

### 2. Map 脏标记的写入点 → 从 `1` 改成 `0`

这些才是真正**把本次会话标记为脏**的地方。它们直接写入
`Map+266h`（作弊）和 `Map+267h`（编辑器），而且 —— 关键 ——
**完全不经过 `allowed()`**。只改闸门是不够的，存档依然会被污染。

| 函数 | 偏移 | 标志位 |
| --- | --- | --- |
| `CommandProcessor::cheat` | `+0x851` | `266h` |
| `CommandProcessor::doExecuteCommand` | `+0xB64` | `266h` |
| `CommandProcessor::editor` | `+0x772` | `267h` |
| `InputActionHandler::playerJoinGame` | `+0x98E` | `267h` |
| `LuaPlayer::luaSetController` | `+0x17B` | `267h` |

> ⚠️ 网上流传的 `22Fh` / `230h` 是**过时的**。在 2.1.x 上它们指向无关代码
> （`AtlasImage::AtlasImage`、`DeconstructionItemGui` …）。
> 改这些偏移正是若干公开 Windows 工具「看起来毫无作用」的原因。

`GL_RunCommandQueue` 也写这两个标志，但它本来就写 `0` —— 不动。

### 3. Steam 推送路径 —— 无需修改

反汇编确认 `SteamContext::setStat` 和 `SteamContext::unlockAchievement`
都没有引用 `266h`/`267h`，只检查统计后端是否就绪。
所以「闸门 + 标志写入点」就是完整的关卡集合。

### 4. Linux：按符号而非字节签名

Wube 发布的 Linux 版**未 strip**，所以每个补丁点都能通过 `.symtab`
里的符号名定位。这意味着 Linux 补丁在游戏更新后通常无需重新分析 ——
见 [`linux/achievement_unlocker.py`](../linux/achievement_unlocker.py)。

---

## 补丁点如何定位（不写死地址）

Windows 版没有符号表，所以 `cheat_achievements.py` 用**两个互相印证的锚点**，
任一不符就**拒绝写入**：

1. `.text` 中唯一的字节签名 —— `allowed()` 的序言、参数设置，以及跳过作弊块的 `jne +0x123`。
2. 函数内部的作弊/编辑器判断配对（`cmp byte [rdi+266h],0 / jne` 连出现两次），
   再向前回溯到最近的函数序言。

两个方法在 2.1.25 上都落在 RVA `0x1B4530`，锚点 2 位于 `+0xDE`。
每个标志写入点都有自己 15 字节的唯一签名。

**没有强制模式。** 遇到不支持的版本会明确报错，而不是把二进制改坏。

---

## 存档标记

Factorio 存档是个 zip；地图是 `level.dat0..N`，每个分块各自 zlib 压缩。
在数据流末尾附近有一个玩家标志结构，以 `PF`（`50 46`）标记：

```
... [flag] 00 [tick u64 LE] ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff  50 46 ...
     PF-27                                                                    标记
```

| 字段 | 相对 `PF` 的偏移 | 干净 | 用过命令后 |
| --- | --- | --- | --- |
| 命令使用标志 | `-27`（1 字节） | `00` | `01` |
| 最后命令 tick | `-24`（u64 LE） | `ff…ff` | 具体 tick 值 |

`saves/fix_save.py` 会把两者都清掉。它用稳定的 `ff*8 + PF` 锚点定位，
该锚点在当前 2.1.x 存档中唯一。

> ⚠️ **不要**在原始数据流里匹配 `ff ff 00 01 00`。在真实的 26 MB 存档里，
> 这个模式会在无关数据中命中数百次，把每一处都翻转会直接毁掉存档。
> 某些公开工具使用的固定 18 字节 `PF` 头签名在 2.1.25 上也会失效，
> 因为 `PF+9` 那个字节并不稳定。

工具**从不写入原存档** —— 它输出 `<名称>-fixed.zip`，然后再解析一遍校验，
失败就删掉输出。

---

## 验证情况

Windows / Factorio **2.1.25 (build 88022, win64, steam)** ——
真实 headless 服务端 + RCON，使用正版存档副本：

| 测试项 | 结果 |
| --- | --- |
| 未打补丁 + `/c` 作弊 | 存档 flag `0x00 → 0x01`（已污染） |
| 已打补丁 + `/c` 作弊 | 存档 flag **保持 `0x00`** |
| 作弊确实生效 | `infinity-chest` 数量 `0 → 10`，`cheat_mode false → true` |
| `setStat` / `unlockAchievement` 有闸门吗 | **没有**（反汇编确认） |
| 修复后的存档能被游戏加载 | 能（`Map version 2.1.25-10`，正常退出） |
| **作弊时成就弹窗** | **已在真实客户端确认** |

Linux / Factorio 2.0.76 / Space Age：五个补丁全部应用并由原作者验证。

`CHEAT_SHEET.md` 更进一步：在 2.1.25 上执行了 40 条作弊命令，每条都做前后状态查询对照，
并标注 ✅ 已实测 / ⚠️ 需图形客户端 / 📖 仅文档记载。

---

## 兼容性与维护

| 项目 | 说明 |
| --- | --- |
| Windows | 签名针对 2.x 代码形态。大版本更新可能失配，此时工具会**拒绝**而不是猜测。 |
| Linux | 按符号定位，只要 Wube 不 strip 就能跨版本工作。 |
| Steam 更新 | 每次游戏更新 Steam 都会覆盖补丁。重跑工具即可，它会自动检测状态。 |
| 带 mod 的存档 | 这是**另一道**独立闸门 —— mod 使用单独的成就数据文件，本补丁不绕过它。 |
| 多人游戏 | 只影响你本地客户端。服务器端规则仍然决定什么算数。 |

---

## 安全性

- 只修改本地可执行文件副本。不碰存档、设置或 Steam 数据
  （除了你正常获得的成就照常记录）。
- 首次运行会在可执行文件旁生成 `.bak`，`--restore` 可还原。
- 存档修复永不覆盖原文件 —— 总是生成新的 `-fixed.zip`。
- Factorio 不对可执行文件做校验和，所以不影响加入服务器。

出问题的话：Steam → Factorio → 属性 → 已安装文件 →
**验证游戏文件完整性**，可立即恢复原始可执行文件。

---

## 仓库结构

```
windows/cheat_achievements.py    # Windows 可用补丁（6 处修改）
windows/achievement_unlocker.py  # 旧脚手架 —— 已被取代，仅作历史保留
windows/_pe.py                   # 精简 PE32+ 解析器
linux/achievement_unlocker.py    # Linux 按符号补丁（5 处修改）
linux/_elf.py                    # 精简 ELF64 解析器
saves/fix_save.py                # 清除存档的「已污染」标记
saves/README.md                  # 存档标记格式说明
CHEAT_KEEP_ACHIEVEMENTS.md       # 补丁内部细节与验证记录
CHEAT_SHEET.md                   # 控制台作弊命令参考（2.1.25 实测）
docs/README.<lang>.md            # 各语言翻译
```

> `windows/achievement_unlocker.py` 是最初未经验证的脚手架，基于过时的
> `22Fh`/`230h` 偏移。保留仅供参照 —— 请使用 `cheat_achievements.py`。

---

## 致谢

Linux 版原始研究与初始脚手架：**BeLikeBrett**（MIT）。
Windows 2.1.x 偏移、作弊/成就补丁、存档修复工具与验证工作：**randomix777**（本 fork）。

与 Wube Software 无关联。使用风险自负 —— 不过这里的一切都是可逆的。

## 许可证

MIT —— 见 [LICENSE](../LICENSE)。
