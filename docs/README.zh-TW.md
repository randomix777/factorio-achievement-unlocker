# Factorio 二進位補丁

**想怎麼玩就怎麼玩 —— 同時照常解鎖 Steam 成就。**

針對單機版 Factorio 執行檔的位元組補丁，讓你在使用作弊模式、`/c` 主控台指令、
地圖編輯器，以及遊玩時數不足 50% 的情況下，成就依然正常解鎖。
不用 mod、不注入 DLL、不連網 —— 只對本機 `factorio` 執行檔做少量可逆修改。

[English](../README.md) · [简体中文](README.zh-CN.md) · **繁體中文** · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Français](README.fr.md) · [Русский](README.ru.md) · [Português (BR)](README.pt-BR.md)

---

## 提供什麼

| 平台 | 狀態 | 工具 |
| --- | --- | --- |
| **Windows x64** | ✅ **已在 2.1.25 實測** —— 作弊時成就彈窗正常出現 | [`windows/cheat_achievements.py`](../windows/cheat_achievements.py) |
| Linux (ELF) | ✅ 已在 2.0.76 / Space Age 實測 —— 依符號定位，可跨版本 | [`linux/achievement_unlocker.py`](../linux/achievement_unlocker.py) |
| 存檔修復 | ✅ 已在 2.1.25 實測 | [`saves/fix_save.py`](../saves/fix_save.py) |

這裡其實是**兩個獨立的問題**，對應兩種修復：

- **程式閘門** —— 引擎一旦認為本次遊戲「不乾淨」，就拒絕*發放*成就。靠修改執行檔解決。
- **存檔標記** —— 存檔本身被永久標記為「成就已失效」。靠修改存檔解決（或從一開始就不讓它被設定 —— Windows 補丁做的事）。

通常不需要兩個都用，但它們彼此獨立，工具都提供了。

---

## 快速開始（Windows）

```powershell
git clone https://github.com/randomix777/factorio-achievement-unlocker.git
cd factorio-achievement-unlocker

python windows\cheat_achievements.py --status   # 只檢查，不寫入
python windows\cheat_achievements.py            # 套用（自動產生 .bak）
python windows\cheat_achievements.py --restore   # 還原
```

然後照常透過 Steam 啟動 Factorio。就這樣 —— 隨便作弊，成就照常解鎖。

存檔已經髒了？單獨修：

```powershell
python saves\fix_save.py "$env:APPDATA\Factorio\saves\MySave.zip" --check
python saves\fix_save.py "$env:APPDATA\Factorio\saves\MySave.zip"
```

自訂安裝路徑：

```powershell
python windows\cheat_achievements.py --binary "E:\Games\Factorio\bin\x64\factorio.exe"
```

路徑不對時工具會明確報錯，不會靜默猜一個。

---

## 原理

### 1. `AchievementStats::allowed()` → 永遠回傳 `true`

這是發放**任何**成就之前唯一的閘門 —— 約 40 條呼叫路徑
（`AchievementStats::on*`、`Achievement::onGainedLocal/Global`、
`Shooter::shootInternal`、`ScenarioExecutionContext::setPlayerWon` …）。
它還決定面板上是否把成就卡灰掉成「作弊/編輯器」，並包含遊玩時數 `<50%` 的檢查。

函式入口被改寫成 3 位元組樁：

```asm
mov al, 1    ; 永遠「允許」
ret
```

### 2. Map 髒標記的寫入點 → 從 `1` 改成 `0`

這些才是真正**把本次工作階段標記為髒**的地方。它們直接寫入
`Map+266h`（作弊）和 `Map+267h`（編輯器），而且 —— 關鍵 ——
**完全不經過 `allowed()`**。只改閘門是不夠的，存檔依然會被污染。

| 函式 | 偏移 | 旗標 |
| --- | --- | --- |
| `CommandProcessor::cheat` | `+0x851` | `266h` |
| `CommandProcessor::doExecuteCommand` | `+0xB64` | `266h` |
| `CommandProcessor::editor` | `+0x772` | `267h` |
| `InputActionHandler::playerJoinGame` | `+0x98E` | `267h` |
| `LuaPlayer::luaSetController` | `+0x17B` | `267h` |

> ⚠️ 網路上流傳的 `22Fh` / `230h` 是**過時的**。在 2.1.x 上它們指向無關程式碼
> （`AtlasImage::AtlasImage`、`DeconstructionItemGui` …）。
> 改這些偏移正是若干公開 Windows 工具「看起來毫無作用」的原因。

`GL_RunCommandQueue` 也寫這兩個旗標，但它本來就寫 `0` —— 不動。

### 3. Steam 推送路徑 —— 無需修改

反組譯確認 `SteamContext::setStat` 和 `SteamContext::unlockAchievement`
都沒有引用 `266h`/`267h`，只檢查統計後端是否就緒。
所以「閘門 + 旗標寫入點」就是完整的關卡集合。

### 4. Linux：依符號而非位元組簽章

Wube 發佈的 Linux 版**未 strip**，所以每個補丁點都能透過 `.symtab`
裡的符號名定位。這意味著 Linux 補丁在遊戲更新後通常無需重新分析 ——
見 [`linux/achievement_unlocker.py`](../linux/achievement_unlocker.py)。

---

## 補丁點如何定位（不寫死位址）

Windows 版沒有符號表，所以 `cheat_achievements.py` 用**兩個互相印證的錨點**，
任一不符就**拒絕寫入**：

1. `.text` 中唯一的位元組簽章 —— `allowed()` 的序言、參數設定，以及跳過作弊區塊的 `jne +0x123`。
2. 函式內部的作弊/編輯器判斷配對（`cmp byte [rdi+266h],0 / jne` 連出現兩次），
   再向前回溯到最近的函式序言。

兩個方法在 2.1.25 上都落在 RVA `0x1B4530`，錨點 2 位於 `+0xDE`。
每個旗標寫入點都有自己 15 位元組的唯一簽章。

**沒有強制模式。** 遇到不支援的版本會明確報錯，而不是把二進位改壞。

---

## 存檔標記

Factorio 存檔是個 zip；地圖是 `level.dat0..N`，每個分塊各自 zlib 壓縮。
在資料流末尾附近有一個玩家旗標結構，以 `PF`（`50 46`）標記：

```
... [flag] 00 [tick u64 LE] ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff  50 46 ...
     PF-27                                                                    標記
```

| 欄位 | 相對 `PF` 的偏移 | 乾淨 | 用過指令後 |
| --- | --- | --- | --- |
| 指令使用旗標 | `-27`（1 位元組） | `00` | `01` |
| 最後指令 tick | `-24`（u64 LE） | `ff…ff` | 具體 tick 值 |

`saves/fix_save.py` 會把兩者都清掉。它用穩定的 `ff*8 + PF` 錨點定位，
該錨點在目前 2.1.x 存檔中唯一。

> ⚠️ **不要**在原始資料流裡比對 `ff ff 00 01 00`。在真實的 26 MB 存檔裡，
> 這個模式會在無關資料中命中數百次，把每一處都翻轉會直接毀掉存檔。
> 某些公開工具使用的固定 18 位元組 `PF` 頭簽章在 2.1.25 上也會失效，
> 因為 `PF+9` 那個位元組並不穩定。

工具**從不寫入原存檔** —— 它輸出 `<名稱>-fixed.zip`，然後再解析一遍校驗，
失敗就刪掉輸出。

---

## 驗證情況

Windows / Factorio **2.1.25 (build 88022, win64, steam)** ——
真實 headless 伺服器 + RCON，使用正版存檔副本：

| 測試項 | 結果 |
| --- | --- |
| 未打補丁 + `/c` 作弊 | 存檔 flag `0x00 → 0x01`（已污染） |
| 已打補丁 + `/c` 作弊 | 存檔 flag **保持 `0x00`** |
| 作弊確實生效 | `infinity-chest` 數量 `0 → 10`，`cheat_mode false → true` |
| `setStat` / `unlockAchievement` 有閘門嗎 | **沒有**（反組譯確認） |
| 修復後的存檔能被遊戲載入 | 能（`Map version 2.1.25-10`，正常結束） |
| **作弊時成就彈窗** | **已在真實客戶端確認** |

Linux / Factorio 2.0.76 / Space Age：五個補丁全部套用並由原作者驗證。

`CHEAT_SHEET.md` 更進一步：在 2.1.25 上執行了 40 條作弊指令，每條都做前後狀態查詢對照，
並標註 ✅ 已實測 / ⚠️ 需圖形客戶端 / 📖 僅文件記載。

---

## 相容性與維護

| 項目 | 說明 |
| --- | --- |
| Windows | 簽章針對 2.x 程式碼形態。大版本更新可能失配，此時工具會**拒絕**而不是猜測。 |
| Linux | 依符號定位，只要 Wube 不 strip 就能跨版本工作。 |
| Steam 更新 | 每次遊戲更新 Steam 都會覆蓋補丁。重跑工具即可，它會自動偵測狀態。 |
| 帶 mod 的存檔 | 這是**另一道**獨立閘門 —— mod 使用獨立的成就資料檔，本補丁不繞過它。 |
| 多人遊戲 | 只影響你本機客戶端。伺服器端規則仍然決定什麼算數。 |

---

## 安全性

- 只修改本機執行檔副本。不碰存檔、設定或 Steam 資料
  （除了你正常獲得的成就照常記錄）。
- 首次執行會在執行檔旁產生 `.bak`，`--restore` 可還原。
- 存檔修復永不覆蓋原檔 —— 總是產生新的 `-fixed.zip`。
- Factorio 不對執行檔做校驗和，所以不影響加入伺服器。

出問題的話：Steam → Factorio → 內容 → 已安裝檔案 →
**驗證遊戲檔案完整性**，可立即恢復原始執行檔。

---

## 儲存庫結構

```
windows/cheat_achievements.py    # Windows 可用補丁（6 處修改）
windows/achievement_unlocker.py  # 舊鷹架 —— 已被取代，僅作歷史保留
windows/_pe.py                   # 精簡 PE32+ 解析器
linux/achievement_unlocker.py    # Linux 依符號補丁（5 處修改）
linux/_elf.py                    # 精簡 ELF64 解析器
saves/fix_save.py                # 清除存檔的「已污染」標記
saves/README.md                  # 存檔標記格式說明
CHEAT_KEEP_ACHIEVEMENTS.md       # 補丁內部細節與驗證記錄
CHEAT_SHEET.md                   # 主控台作弊指令參考（2.1.25 實測）
docs/README.<lang>.md            # 各語言翻譯
```

> `windows/achievement_unlocker.py` 是最初未經驗證的鷹架，基於過時的
> `22Fh`/`230h` 偏移。保留僅供參照 —— 請使用 `cheat_achievements.py`。

---

## 致謝

Linux 版原始研究與初始鷹架：**BeLikeBrett**（MIT）。
Windows 2.1.x 偏移、作弊/成就補丁、存檔修復工具與驗證工作：**randomix777**（本 fork）。

與 Wube Software 無關聯。使用風險自負 —— 不過這裡的一切都是可逆的。

## 授權條款

MIT —— 見 [LICENSE](../LICENSE)。
