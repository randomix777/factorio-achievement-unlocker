# Factorio 바이너리 패치

**원하는 대로 플레이하면서 Steam 도전과제도 그대로 달성하세요.**

싱글플레이 Factorio 실행 파일에 바이트 패치를 적용해, 치트 모드, `/c` 콘솔 명령,
맵 에디터 사용, 플레이 시간 50% 미만 제한이 있어도 도전과제가 정상적으로 달성됩니다.
모드 없음, DLL 주입 없음, 온라인 서비스 없음 —— 로컬 `factorio` 실행 파일에
대한 작고 되돌릴 수 있는 수정뿐입니다.

[English](../README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · **한국어** · [Deutsch](README.de.md) · [Español](README.es.md) · [Français](README.fr.md) · [Русский](README.ru.md) · [Português (BR)](README.pt-BR.md)

---

## 제공 내용

| 플랫폼 | 상태 | 도구 |
| --- | --- | --- |
| **Windows x64** | ✅ **2.1.25에서 검증됨** —— 치트 중에도 도전과제 알림이 뜹니다 | [`windows/cheat_achievements.py`](../windows/cheat_achievements.py) |
| Linux (ELF) | ✅ 2.0.76 / Space Age에서 검증됨 —— 심볼 기반이라 업데이트에 강함 | [`linux/achievement_unlocker.py`](../linux/achievement_unlocker.py) |
| 세이브 복구 | ✅ 2.1.25에서 검증됨 | [`saves/fix_save.py`](../saves/fix_save.py) |

사실 이건 **두 개의 별개 문제**이고 대응도 다릅니다.

- **바이너리 게이트** —— 세션이 "오염됐다"고 판단하면 엔진이 도전과제 *부여*를 거부합니다. 실행 파일을 패치해 해결.
- **세이브 플래그** —— 세이브 자체에 "도전과제 무효" 표시가 영구적으로 남습니다. 세이브를 편집해 해결(또는 애초에 남지 않게 —— Windows 패치가 하는 일).

둘 다 필요한 경우는 드물지만 서로 독립적이라 두 도구 모두 포함했습니다.

---

## 빠른 시작 (Windows)

```powershell
git clone https://github.com/randomix777/factorio-achievement-unlocker.git
cd factorio-achievement-unlocker

python windows\cheat_achievements.py --status   # 확인만, 아무것도 쓰지 않음
python windows\cheat_achievements.py            # 적용 (.bak 자동 생성)
python windows\cheat_achievements.py --restore   # 되돌리기
```

그다음 평소처럼 Steam으로 Factorio를 실행하면 됩니다. 마음껏 치트해도 도전과제는 계속 달성됩니다.

이미 오염된 세이브는 따로 복구:

```powershell
python saves\fix_save.py "$env:APPDATA\Factorio\saves\MySave.zip" --check
python saves\fix_save.py "$env:APPDATA\Factorio\saves\MySave.zip"
```

설치 경로가 다르면:

```powershell
python windows\cheat_achievements.py --binary "E:\Games\Factorio\bin\x64\factorio.exe"
```

경로가 틀리면 명확히 오류를 내고, 조용히 추측하지 않습니다.

---

## 동작 원리

### 1. `AchievementStats::allowed()` → 항상 `true` 반환

**모든** 도전과제 부여 전에 참조되는 유일한 게이트입니다 —— 약 40개의 호출 경로
(`AchievementStats::on*`, `Achievement::onGainedLocal/Global`,
`Shooter::shootInternal`, `ScenarioExecutionContext::setPlayerWon` 등).
패널에서 도전과제 카드를 "치트 사용/에디터 사용"으로 회색 처리하는 판정과
플레이 시간 `<50%` 검사도 여기에 포함됩니다.

함수 진입점을 3바이트 스텁으로 바꿉니다:

```asm
mov al, 1    ; 항상 "허용"
ret
```

### 2. Map 더티 플래그 기록 → `1` 대신 `0` 기록

실제로 **세션을 오염으로 표시하는** 곳은 여기입니다. `Map+266h`(치트)와
`Map+267h`(에디터)에 직접 쓰며, 중요한 점은 **`allowed()`를 거치지 않습니다**.
게이트만 패치하면 부족하고 세이브는 여전히 오염됩니다.

| 함수 | 오프셋 | 플래그 |
| --- | --- | --- |
| `CommandProcessor::cheat` | `+0x851` | `266h` |
| `CommandProcessor::doExecuteCommand` | `+0xB64` | `266h` |
| `CommandProcessor::editor` | `+0x772` | `267h` |
| `InputActionHandler::playerJoinGame` | `+0x98E` | `267h` |
| `LuaPlayer::luaSetController` | `+0x17B` | `267h` |

> ⚠️ 널리 퍼진 `22Fh` / `230h`는 **구식**입니다. 2.1.x에서는 무관한 코드
> (`AtlasImage::AtlasImage`, `DeconstructionItemGui` 등)를 가리킵니다.
> 이 오프셋을 패치하는 것이 일부 공개 Windows 도구가 "아무 효과 없어 보이는" 이유입니다.

`GL_RunCommandQueue`도 이 플래그를 쓰지만 원래 `0`을 쓰므로 건드리지 않습니다.

### 3. Steam 전송 경로 —— 패치 불필요

`SteamContext::setStat`과 `SteamContext::unlockAchievement`를 디스어셈블한 결과
둘 다 `266h`/`267h`를 참조하지 않습니다. 통계 백엔드 초기화 여부만 확인합니다.
따라서 "게이트 + 플래그 기록 지점"이 전체 집합입니다.

### 4. Linux: 시그니처가 아닌 심볼 기반

Wube의 Linux 빌드는 **스트립되지 않았습니다**. 따라서 각 패치 지점을 `.symtab`의
맹글된 이름으로 찾을 수 있습니다. 즉 Linux 패치는 게임 업데이트 후에도
재분석 없이 계속 작동합니다 —— [`linux/achievement_unlocker.py`](../linux/achievement_unlocker.py) 참고.

---

## 패치 지점 탐색 방식 (주소 하드코딩 없음)

Windows에는 심볼이 없으므로 `cheat_achievements.py`는
**서로를 검증하는 두 앵커**를 사용하고, 어느 하나라도 어긋나면 **쓰기를 거부**합니다.

1. `.text` 내에서 유일한 바이트 시그니처 —— `allowed()` 프롤로그, 인자 설정,
   치트 블록을 건너뛰는 `jne +0x123`.
2. 함수 내부의 치트/에디터 판정 쌍(`cmp byte [rdi+266h],0 / jne` 두 번),
   거기서 가장 가까운 함수 프롤로그까지 역추적.

2.1.25에서 둘 다 RVA `0x1B4530`에 도달하며, 앵커 2는 `+0xDE`에 있습니다.
각 플래그 기록 지점에는 고유한 15바이트 시그니처가 있습니다.

**강제 모드는 없습니다.** 지원하지 않는 빌드에서는 바이너리를 망가뜨리는 대신
명확한 오류를 냅니다.

---

## 세이브 플래그

Factorio 세이브는 zip이고, 맵은 `level.dat0..N`이며 각 청크는 zlib 압축됩니다.
스트림 끝부분 근처에 `PF`(`50 46`)로 표시되는 플레이어 플래그 구조가 있습니다:

```
... [flag] 00 [tick u64 LE] ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff  50 46 ...
     PF-27                                                                     마커
```

| 필드 | `PF` 기준 오프셋 | 깨끗함 | 명령 사용 후 |
| --- | --- | --- | --- |
| 명령 사용 플래그 | `-27` (1바이트) | `00` | `01` |
| 마지막 명령 tick | `-24` (u64 LE) | `ff…ff` | tick 값 |

`saves/fix_save.py`가 둘 다 지웁니다. 위치 탐색에는 안정적인 `ff*8 + PF`
앵커를 사용하며, 이는 현재 2.1.x 세이브에서 유일합니다.

> ⚠️ 원본 스트림에서 `ff ff 00 01 00`을 검색하면 **안 됩니다**.
> 실제 26 MB 세이브에서는 무관한 데이터에서 수백 번 매칭되며, 전부 뒤집으면
> 세이브가 손상됩니다. 일부 공개 도구가 쓰는 고정 18바이트 `PF` 헤더
> 시그니처도 `PF+9` 바이트가 안정적이지 않아 2.1.25에서는 실패합니다.

도구는 **원본 세이브에 절대 쓰지 않습니다** —— `<이름>-fixed.zip`을 출력하고,
다시 파싱해 검증한 뒤 실패하면 출력을 삭제합니다.

---

## 검증 내용

Windows / Factorio **2.1.25 (build 88022, win64, steam)** ——
실제 헤드리스 서버 + RCON, 정품 세이브 사본 사용:

| 테스트 | 결과 |
| --- | --- |
| 미패치 + `/c` 치트 | 세이브 플래그 `0x00 → 0x01` (오염) |
| 패치 후 + `/c` 치트 | 세이브 플래그 **`0x00` 유지** |
| 치트 실제 적용 | `infinity-chest` 개수 `0 → 10`, `cheat_mode false → true` |
| `setStat` / `unlockAchievement` 게이트 여부 | **없음** (디스어셈블 확인) |
| 복구된 세이브가 게임에서 로드됨 | 예 (`Map version 2.1.25-10`, 정상 종료) |
| **치트 중 도전과제 알림** | **실제 클라이언트에서 확인됨** |

Linux / Factorio 2.0.76 / Space Age: 5개 패치 모두 적용 및 원저자 검증 완료.

`CHEAT_SHEET.md`는 더 나아가 2.1.25에서 40개의 치트 명령을 실행하고
전후 상태를 조회해 대조했습니다. 각 명령에는 ✅ 검증됨 / ⚠️ 그래픽 클라이언트 필요 /
📖 문서만 있음 표시가 있습니다.

---

## 호환성 및 유지보수

| 항목 | 설명 |
| --- | --- |
| Windows | 시그니처는 2.x 코드 형태를 대상으로 합니다. 대형 업데이트에서 어긋날 수 있으며, 그 경우 도구는 추측하지 않고 **거부**합니다. |
| Linux | 심볼 기반. Wube가 스트립하지 않는 한 업데이트를 넘어 작동합니다. |
| Steam 업데이트 | 게임 업데이트마다 Steam이 패치된 바이너리를 덮어씁니다. 도구를 다시 실행하면 상태를 감지해 재적용합니다. |
| 모드 세이브 | **다른** 게이트입니다 —— 모드는 별도 도전과제 데이터 파일을 사용하며, 이 패치는 우회하지 않습니다. |
| 멀티플레이 | 본인 클라이언트에만 영향. 서버 측 규칙이 여전히 판정합니다. |

---

## 안전성

- 로컬 실행 파일 사본만 수정합니다. 세이브, 설정, Steam 데이터는 건드리지 않습니다
  (정상적으로 얻은 도전과제가 기록되는 것 제외).
- 첫 실행 시 실행 파일 옆에 `.bak`을 만들고, `--restore`로 복원할 수 있습니다.
- 세이브 복구는 원본을 덮어쓰지 않습니다 —— 항상 새 `-fixed.zip`을 만듭니다.
- Factorio는 실행 파일 체크섬을 검사하지 않으므로 서버 접속에 영향이 없습니다.

문제가 생기면: Steam → Factorio → 속성 → 설치된 파일 →
**게임 파일 무결성 검사**로 원본 바이너리를 즉시 되돌릴 수 있습니다.

---

## 저장소 구조

```
windows/cheat_achievements.py    # 작동하는 Windows 패치 (6곳)
windows/achievement_unlocker.py  # 구형 스캐폴드 —— 대체됨, 기록용
windows/_pe.py                   # 최소 PE32+ 파서
linux/achievement_unlocker.py    # Linux 심볼 기반 패치 (5곳)
linux/_elf.py                    # 최소 ELF64 파서
saves/fix_save.py                # 세이브의 "오염" 플래그 제거
saves/README.md                  # 세이브 플래그 형식
CHEAT_KEEP_ACHIEVEMENTS.md       # 패치 내부 및 검증 상세
CHEAT_SHEET.md                   # 콘솔 치트 목록 (2.1.25 검증)
docs/README.<lang>.md            # 언어별 번역
```

> `windows/achievement_unlocker.py`는 구식 `22Fh`/`230h` 오프셋에 기반한
> 미검증 초기 스캐폴드입니다. 참고용으로만 남겨 두었으며,
> 실제로는 `cheat_achievements.py`를 사용하세요.

---

## 크레딧

Linux 초기 연구와 스캐폴드: **BeLikeBrett** (MIT).
Windows 2.1.x 오프셋, 치트/도전과제 패치, 세이브 복구 도구, 검증 작업: **randomix777** (이 포크).

Wube Software와 무관합니다. 책임은 사용자에게 있지만, 여기 있는 모든 것은 되돌릴 수 있습니다.

## 라이선스

MIT —— [LICENSE](../LICENSE) 참고.
