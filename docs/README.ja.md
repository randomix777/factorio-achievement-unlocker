# Factorio バイナリパッチ

**好きなように遊んで、Steam 実績もそのまま解除。**

シングルプレイ用 Factorio 実行ファイルへのバイトパッチで、チートモード、
`/c` コンソールコマンド、マップエディタ、プレイ時間 50% 未満の制限があっても
実績が通常どおり解除されます。MOD なし、DLL インジェクションなし、オンライン
サービスなし —— ローカルの `factorio` 実行ファイルへの小さく可逆な変更だけです。

[English](../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · **日本語** · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Français](README.fr.md) · [Русский](README.ru.md) · [Português (BR)](README.pt-BR.md)

---

## 提供内容

| プラットフォーム | 状態 | ツール |
| --- | --- | --- |
| **Windows x64** | ✅ **2.1.25 で検証済み** —— チート中でも実績トーストが出ます | [`windows/cheat_achievements.py`](../windows/cheat_achievements.py) |
| Linux (ELF) | ✅ 2.0.76 / Space Age で検証済み —— シンボル基準で更新に強い | [`linux/achievement_unlocker.py`](../linux/achievement_unlocker.py) |
| セーブ修復 | ✅ 2.1.25 で検証済み | [`saves/fix_save.py`](../saves/fix_save.py) |

これは実は**2 つの別問題**で、それぞれ別の対処が必要です。

- **バイナリ側のゲート** —— 一度セッションが「汚い」と判定されると、エンジンは実績の*付与*を拒否します。実行ファイルをパッチして解決。
- **セーブ側のフラグ** —— セーブ自体に「実績無効」の印が永続的に付きます。セーブを編集して解決（あるいは最初から付かないようにする —— Windows パッチがやっていること）。

両方が必要なことは稀ですが、独立した問題なので両方同梱しています。

---

## クイックスタート（Windows）

```powershell
git clone https://github.com/randomix777/factorio-achievement-unlocker.git
cd factorio-achievement-unlocker

python windows\cheat_achievements.py --status   # 確認のみ、書き込みなし
python windows\cheat_achievements.py            # 適用（.bak を自動作成）
python windows\cheat_achievements.py --restore   # 元に戻す
```

あとは通常どおり Steam から Factorio を起動するだけ。チートしても実績は解除され続けます。

セーブが既に汚れている場合は別途修復：

```powershell
python saves\fix_save.py "$env:APPDATA\Factorio\saves\MySave.zip" --check
python saves\fix_save.py "$env:APPDATA\Factorio\saves\MySave.zip"
```

インストール先が違う場合：

```powershell
python windows\cheat_achievements.py --binary "E:\Games\Factorio\bin\x64\factorio.exe"
```

パスが違えば明確にエラーを出します。黙って推測することはありません。

---

## 仕組み

### 1. `AchievementStats::allowed()` → 常に `true` を返す

**あらゆる**実績付与の前に参照される唯一のゲートです —— 約 40 の呼び出し経路
（`AchievementStats::on*`、`Achievement::onGainedLocal/Global`、
`Shooter::shootInternal`、`ScenarioExecutionContext::setPlayerWon` など）。
パネルで実績カードを「チート使用／エディタ使用」でグレーアウトする判定や、
プレイ時間 `<50%` のチェックもここに含まれます。

関数の先頭を 3 バイトのスタブに書き換えます：

```asm
mov al, 1    ; 常に「許可」
ret
```

### 2. Map ダーティフラグの書き込み → `1` ではなく `0` を書く

実際に**セッションを汚染扱いにする**のはこちらです。`Map+266h`（チート）と
`Map+267h`（エディタ）へ直接書き込み、しかも重要なことに
**`allowed()` を経由しません**。ゲートだけをパッチしても不十分で、
セーブは汚染されたままになります。

| 関数 | オフセット | フラグ |
| --- | --- | --- |
| `CommandProcessor::cheat` | `+0x851` | `266h` |
| `CommandProcessor::doExecuteCommand` | `+0xB64` | `266h` |
| `CommandProcessor::editor` | `+0x772` | `267h` |
| `InputActionHandler::playerJoinGame` | `+0x98E` | `267h` |
| `LuaPlayer::luaSetController` | `+0x17B` | `267h` |

> ⚠️ 出回っている `22Fh` / `230h` は**古い値**です。2.1.x では無関係なコード
> （`AtlasImage::AtlasImage`、`DeconstructionItemGui` など）を指します。
> これらをパッチしているのが、公開されている Windows ツールが「効いていないように見える」理由です。

`GL_RunCommandQueue` もこのフラグを書きますが、元から `0` を書くので触りません。

### 3. Steam への送信経路 —— パッチ不要

`SteamContext::setStat` と `SteamContext::unlockAchievement` を逆アセンブルしたところ、
どちらも `266h`/`267h` を参照していません。統計バックエンドの初期化状態しか見ていません。
したがって「ゲート + フラグ書き込み」で全体が網羅されます。

### 4. Linux：シグネチャではなくシンボル基準

Wube の Linux ビルドは**ストリップされていません**。そのため各パッチ位置は
`.symtab` のマングル名で特定できます。つまり Linux 版はゲーム更新後も
再解析なしで動き続けます —— [`linux/achievement_unlocker.py`](../linux/achievement_unlocker.py) 参照。

---

## パッチ位置の特定方法（アドレスのハードコードなし）

Windows 版にはシンボルがないため、`cheat_achievements.py` は
**相互に検証する 2 つのアンカー**を使い、どちらかが食い違えば**書き込みを拒否**します。

1. `.text` 内で一意なバイトシグネチャ —— `allowed()` のプロローグ、引数設定、
   チートブロックを飛ばす `jne +0x123`。
2. 関数内のチート／エディタ判定ペア（`cmp byte [rdi+266h],0 / jne` が 2 回）、
   そこから直前の関数プロローグまで遡る。

2.1.25 では両方とも RVA `0x1B4530` に到達し、アンカー 2 は `+0xDE` にあります。
各フラグ書き込み位置には固有の 15 バイトシグネチャがあります。

**強制モードはありません。** 未対応ビルドでは明確なエラーを出し、
バイナリを壊すことはありません。

---

## セーブのフラグ

Factorio のセーブは zip で、マップは `level.dat0..N`、各チャンクは zlib 圧縮されています。
ストリームの終盤近くに `PF`（`50 46`）で始まるプレイヤーフラグ構造があります：

```
... [flag] 00 [tick u64 LE] ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff  50 46 ...
     PF-27                                                                    マーカー
```

| フィールド | `PF` からのオフセット | クリーン | コマンド実行後 |
| --- | --- | --- | --- |
| コマンド使用フラグ | `-27`（1 バイト） | `00` | `01` |
| 最終コマンド tick | `-24`（u64 LE） | `ff…ff` | tick 値 |

`saves/fix_save.py` は両方をクリアします。位置特定には安定した `ff*8 + PF`
アンカーを使い、これは現行 2.1.x セーブで一意です。

> ⚠️ 生のストリームに対して `ff ff 00 01 00` を検索してはいけません。
> 実際の 26 MB セーブでは無関係なデータに数百回ヒットし、全部反転すると
> セーブが壊れます。一部の公開ツールが使う固定 18 バイトの `PF` ヘッダ
> シグネチャも、`PF+9` のバイトが安定しないため 2.1.25 では失敗します。

ツールは**元のセーブを一切書き換えません** —— `<名前>-fixed.zip` を出力し、
その後もう一度解析して検証し、失敗すれば出力を削除します。

---

## 検証内容

Windows / Factorio **2.1.25 (build 88022, win64, steam)** ——
実際のヘッドレスサーバー + RCON で、正規セーブのコピーを使用：

| テスト | 結果 |
| --- | --- |
| 未パッチ + `/c` チート | セーブフラグ `0x00 → 0x01`（汚染） |
| パッチ済み + `/c` チート | セーブフラグが **`0x00` のまま** |
| チートが実際に効く | `infinity-chest` 個数 `0 → 10`、`cheat_mode false → true` |
| `setStat` / `unlockAchievement` にゲート？ | **なし**（逆アセンブル確認） |
| 修復セーブがゲームで読み込める | はい（`Map version 2.1.25-10`、正常終了） |
| **チート中の実績トースト** | **実クライアントで確認済み** |

Linux / Factorio 2.0.76 / Space Age：5 つのパッチすべて適用・原作者が検証済み。

`CHEAT_SHEET.md` はさらに踏み込み、2.1.25 上で 40 個のチートコマンドを実行し、
前後の状態を問い合わせて照合しています。各コマンドには ✅ 検証済み /
⚠️ グラフィカルクライアントが必要 / 📖 ドキュメントのみ、の印があります。

---

## 互換性とメンテナンス

| 項目 | 説明 |
| --- | --- |
| Windows | シグネチャは 2.x のコード形状を対象。大型アップデートで外れる可能性があり、その場合ツールは推測せず**拒否**します。 |
| Linux | シンボル基準。Wube がストリップしない限り更新をまたいで動作します。 |
| Steam アップデート | ゲーム更新のたびに Steam がパッチ済みバイナリを上書きします。ツールを再実行してください。状態を検出して再適用します。 |
| MOD 入りセーブ | **別の**ゲートです —— MOD は別の実績データファイルを使います。本パッチはそれを回避しません。 |
| マルチプレイ | 影響するのは自分のクライアントのみ。サーバー側のルールが優先されます。 |

---

## 安全性

- ローカルの実行ファイルのコピーのみ変更します。セーブ、設定、Steam データには触れません
  （取得した実績が通常どおり記録される点を除く）。
- 初回実行時に実行ファイルの隣に `.bak` を作成し、`--restore` で復元できます。
- セーブ修復は元ファイルを上書きしません —— 常に新しい `-fixed.zip` を生成します。
- Factorio は実行ファイルのチェックサムを取らないため、サーバー参加に影響しません。

問題が起きたら：Steam → Factorio → プロパティ → インストール済みファイル →
**ゲームファイルの整合性を確認** で元のバイナリに即座に戻せます。

---

## リポジトリ構成

```
windows/cheat_achievements.py    # 動作する Windows パッチ（6 箇所）
windows/achievement_unlocker.py  # 旧スキャフォールド —— 置き換え済み、履歴用
windows/_pe.py                   # 最小限の PE32+ パーサ
linux/achievement_unlocker.py    # Linux シンボル基準パッチ（5 箇所）
linux/_elf.py                    # 最小限の ELF64 パーサ
saves/fix_save.py                # セーブの「汚染」フラグを消す
saves/README.md                  # セーブフラグの形式
CHEAT_KEEP_ACHIEVEMENTS.md       # パッチ内部と検証の詳細
CHEAT_SHEET.md                   # コンソールチート一覧（2.1.25 検証済み）
docs/README.<lang>.md            # 各言語の翻訳
```

> `windows/achievement_unlocker.py` は古い `22Fh`/`230h` オフセットに基づく
> 未検証の初期スキャフォールドです。参照用に残しているだけで、
> 実際には `cheat_achievements.py` を使ってください。

---

## クレジット

Linux 版の初期調査とスキャフォールド：**BeLikeBrett**（MIT）。
Windows 2.1.x のオフセット、チート／実績パッチ、セーブ修復ツール、検証作業：**randomix777**（本フォーク）。

Wube Software とは無関係です。自己責任でご利用ください —— ただしここにあるものはすべて可逆です。

## ライセンス

MIT —— [LICENSE](../LICENSE) 参照。
