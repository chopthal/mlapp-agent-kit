---
name: mlapp
description: Use when reading or editing a MATLAB App Designer `.mlapp` file (`.mlapp`을 읽거나 고칠 때 쓴다), or when App Designer shows `*` (unsaved) right after opening an app someone edited outside App Designer. Reading and checking need no MATLAB; writing needs MATLAB, including older releases such as R2022a where the official agent toolkit cannot edit apps.
---

# mlapp: App Designer 파일 읽기·고치기

`.mlapp`은 ZIP이고, **코드가 두 곳에 있다.** 한쪽만 고치면 App Designer에서 `*`가 뜨거나, 저장할 때 수정이 사라지거나, 앱이 열리지 않는다.
표기: (측정) = 공개 예제로 R2022a에서 확인함. 미확인 = 확인 전이라 단정하지 않음.

## 1. 구조 지도와 이중 진실

| 항목 | 내용 | 누가 쓰나 |
|---|---|---|
| `matlab/document.xml` | 클래스 코드 전체 (CDATA 하나) | 명령창 실행 (측정) |
| `appdesigner/appModel.mat` → `code` | `ClassName`, `EditableSectionCode`, `Callbacks(i).Name/.Code`, `StartupCallback` | App Designer 편집기 |
| `appdesigner/appModel.mat` → `components`, `appData` | 화면 구성, MCOS 객체 | App Designer |
| `metadata/` | 저장 릴리스, 썸네일 등 | — |

`code` 필드 규칙:
- `Callbacks(i).Code`, `StartupCallback.Code`: **본문만** 넣는다. `function` 줄과 마지막 `end`는 넣지 않는다. 들여쓰기는 원본 그대로.
- `EditableSectionCode`: 사용자 properties와 헬퍼 methods **전체**(`function`…`end` 포함). 헬퍼는 반드시 여기에도 있어야 한다.
- `ClassName` = `classdef` 이름 = 파일 이름.

`document.xml` 안의 영역:
`% Properties that correspond to app components`(생성) → **editable 영역** → `% Callbacks that handle component events`(콜백) → `% Component initialization`(생성). 생성 영역은 손대지 않는다.

## 2. 읽기 (MATLAB 불필요)

```bash
python scripts/mlapp_unpack.py App.mlapp work/App     # work/App/code.m 이 읽기용 코드
python scripts/mlapp_check.py App.mlapp --list        # 두 곳 일치 여부, 콜백 목록, 저장 릴리스
```

`code.m`은 읽기 전용 사본이라, 고쳐도 다시 압축할 때 무시된다.

## 3. 고치기 (MATLAB 필요)

1. **백업한다.** 버전 관리에 커밋된 상태이거나 파일을 복사해 둔다. 고칠 MATLAB 릴리스가 `mlapp_check`의 `saved by:`와 **같거나 더 새 것**인지 확인한다. 옛 릴리스에서 load하면 경고가 난다 (측정: R2023a 파일을 R2022a에서).
2. `mlapp_unpack.py App.mlapp work/App`
3. `work/App/matlab/document.xml`의 CDATA 안에서 콜백 본문, startup 본문, editable 영역만 고친다.
4. 같은 내용을 `appModel.mat`에 반영한다. MATLAB이 load → `code` 수정 → `save -struct`로 쓴다.
   ```bash
   python scripts/mlapp_sync.py work/App --matlab "<matlab 실행 파일>"
   ```
5. 다시 압축한다. 한쪽만 바뀌었거나 두 곳이 어긋나 있으면 거부된다. 기존 파일은 `.bak-<시각>`으로 남는다.
   ```bash
   python scripts/mlapp_pack.py work/App App.mlapp
   ```
6. MATLAB 읽기 검사: `python scripts/mlapp_matlab_check.py App.mlapp --matlab "<…>"` → `MATLAB LOAD: PASS`.
7. 사람에게 넘긴다. "App Designer로 열어 제목에 `*`가 없는지, Code View에 수정이 보이는지 확인해 달라. 저장은 하지 말아 달라."라고 요청한다. `*` 판정은 에이전트가 할 수 없다.

`mlapp_sync.py`는 **이미 있는 콜백의 본문**, startup, editable 영역, `ClassName`만 맞춘다. 콜백이나 컴포넌트를 새로 만들거나, 이름을 바꾸거나, 지우는 일은 `components` 쪽 연결도 바뀌어야 하므로 App Designer에서 사람이 한다.

## 4. `*`가 떴을 때

먼저 저장하지 않는다. 그다음 순서대로 본다.

1. `mlapp_check.py App.mlapp`로 원인을 좁힌다.
   - 콜백·startup·editable이 다르다(MISMATCH) → `document.xml`이 맞다면 unpack → `mlapp_sync.py` → `mlapp_pack.py --allow-model-only` → load 검사 → 사람 확인.
   - `ClassName`이 다르다(예: Save As 뒤 `Foo_2`) → `Foo_2` **토큰만** `Foo`로 바꾼다. `Foo`를 전역 치환하지 않는다. 대상은 CDATA, `code.ClassName`(MATLAB으로), 메타데이터다.
   - 줄 끝 공백만 다르다(WARN) → `mlapp_sync.py`로 맞춘다. 이것만으로 `*`가 뜨는지는 미확인이다.
2. 정적 검사가 OK인데도 `*`가 뜬다면, 코드가 아니라 직렬화 차이(컴포넌트 선언 순서, `createComponents` 공백 등)일 수 있다. 이때는 사람에게 **Save As**로 새 이름(`Foo_2`)으로 저장해 달라고 하고, 그 파일에서 `Foo_2` 토큰만 `Foo`로 되돌려 채택한다. `createComponents`를 손으로 맞추지 않는다. 이 경로는 원 출처의 기록이고, 공개 예제에서는 재현하지 못했다(미확인).
3. 수정이 사라졌거나 파일이 꼬였으면 백업이나 버전 관리 사본으로 되돌린다.

## 5. 하지 말 것과 이유

| 하지 말 것 | 이유 |
|---|---|
| `document.xml`만 고치고 끝내기 | 실행은 새 코드인데(측정) 편집기는 `appModel.mat`을 보므로 `*`가 뜨거나 저장 시 수정이 사라진다 |
| `appModel.mat`을 MATLAB 없이 다시 쓰기 | 다시 쓴 MAT을 MATLAB이 `Cannot read file`로 거부했다 (측정: 헤더의 서브시스템 위치값이 낡음). 위치값을 고치면 load는 됐지만 App Designer 열기는 미확인이고, 함정이 더 있을 수 있다 |
| 콜백 본문에 `function` 줄이나 마지막 `end` 넣기 | 함수가 중복되거나 깨진다 |
| `*`가 뜬 채 일반 저장 | `document.xml`에만 있던 수정이 사라진다 |
| `createComponents` 손편집으로 `*` 지우기 | 더 꼬인다. Save As 경로를 쓴다 |
| Export한 `.m`이나 풀어 둔 사본을 원본처럼 관리하기 | 진실은 `.mlapp` 하나다. 사본만 고치고 끝내는 사고가 난다 |
| 내보낸 `.m`, 임시 `.mlapp`, `*_backup.m`을 앱 폴더(MATLAB path)에 두기 | 이름 충돌, 컴파일 대상 오염. 임시 파일은 path 밖에 둔다 |
| 같은 `.mlapp`을 동시에 두 작업이 고치기 | 바이너리라 병합되지 않는다. 나중에 쓴 쪽이 이긴다 |
| 저장 릴리스보다 옛 MATLAB으로 고치기 | load 경고가 나고, 새 릴리스 정보가 빠질 수 있다 |

## 6. 한계

- **공식 도구가 아니다.** MathWorks 문서에 없는 내부 구조를 관찰해서 만들었다. 릴리스가 바뀌면 깨질 수 있다. 확인한 범위는 R2019a·R2023a에서 저장한 파일을 R2022a로 다룬 경우뿐이다.
- **완벽한 리버스 엔지니어링이 아니다.** `components`와 `appData`(MCOS)는 해석하지 않고 MATLAB이 load한 그대로 다시 저장한다.
- **고치기는 MATLAB이 필요하다.** 읽기와 정적 검사만 MATLAB 없이 된다.
- **`*` 판정은 사람이 한다.** load 검사를 통과해도 `*`가 없다는 보장은 없다.
- **반드시 백업한다.**
- R2026b 이상에서는 앱을 텍스트(`.m` + `.xml`)로 저장할 수 있다. MathWorks의 MATLAB Agentic Toolkit(`matlab-build-app`)도 앱을 편집한다. 다만 이 툴킷은 R2022a에서 `.mlapp`을 열지 못했다(측정: R2022a에 없는 내부 API를 부름). 새 릴리스를 쓸 수 있으면 공식 경로를 먼저 검토한다.

## 스크립트

| 파일 | 하는 일 | MATLAB |
|---|---|---|
| `scripts/mlapp_unpack.py` | 풀기, 해시 기록, `code.m` 읽기 사본 | 불필요 |
| `scripts/mlapp_check.py` | 두 곳 코드 일치 검사, 저장 릴리스 표시 | 불필요 |
| `scripts/mlapp_pack.py` | 가드 후 다시 압축, 기존 파일 백업 | 불필요 |
| `scripts/mlapp_sync.py` + `mlapp_sync_model.m` | `document.xml` → `appModel.mat` 반영 | 필요 |
| `scripts/mlapp_matlab_check.py` + `mlapp_load_check.m` | MATLAB이 실제로 읽는지 검사 | 필요 |

MATLAB 위치는 `--matlab`, 환경 변수 `MLAPP_KIT_MATLAB`, PATH의 `matlab` 순으로 찾는다. 여러 릴리스가 깔려 있으면 `--matlab`으로 명시한다.
