# 01. mlapp 노하우 일반화

표기: **(측정)** = 이 PC(R2022a Update 9)에서 공개 예제로 재현함. **(기록)** = 원 출처 프로젝트의 규칙 문서·반려 기록·커밋 기록에 남은 일로, 여기서 아직 재현하지 않음. **(추정)** = 근거는 있으나 확인 전. **미확인** = 근거 부족.

출처 메모: 비공개 업무 레포 하나(MATLAB App Designer 앱 수십 개)의 규칙 문서, 반려 기록, `.mlapp` 도구 스크립트(Python·MATLAB), 관련 커밋 메시지를 **읽기만** 했다. 원문과 코드는 옮기지 않았다. 이 레포의 스크립트는 모두 새로 짰다. 설계도 다르다. 원래 도구는 MATLAB 함수가 `document.xml`을 직접 파싱했지만, 여기서는 파싱을 Python 한 곳에 모으고 MATLAB은 `appModel.mat` 쓰기만 한다. 열람이 제한된 작업 일지는 읽지 않았다.

## 1. 내부 구조와 파일별 역할

`.mlapp`은 OPC 형식의 ZIP이다 (측정: 공개 예제 3개 모두).

| 항목 | 역할 |
|---|---|
| `matlab/document.xml` | 클래스 코드 **전체**. CDATA 블록 하나에 들어 있다. 명령창에서 앱을 실행하면 이 코드가 돈다 (측정, 실험 A②) |
| `appdesigner/appModel.mat` | MAT v5(압축) 파일. 변수 `components`(구조체), `code`(구조체), `appData`(MCOS 객체)가 있다. 그 밖에 MCOS 서브시스템 데이터 블록이 있다 (측정) |
| `metadata/*.xml` | 앱 메타데이터, 저장한 릴리스(`matlabRelease` / `release`), 최소 지원 릴리스 등 |
| `metadata/appScreenshot.png` | 앱 목록에 쓰는 썸네일 |
| `[Content_Types].xml`, `_rels/.rels` | OPC 포장 정보 |

`appModel.mat`의 `code` 구조체 (측정):

| 필드 | 내용 |
|---|---|
| `ClassName` | 클래스 이름. 파일 이름, `classdef` 이름과 같아야 한다 |
| `EditableSectionCode` | 사용자가 쓴 properties와 헬퍼 methods. `function`…`end` **전체**를 줄 단위 cell로 저장한다 |
| `Callbacks(i).Name` / `.Code` | 콜백 이름과 **본문만**. `function` 줄과 마지막 `end`는 없다. 들여쓰기는 그대로 둔다 |
| `StartupCallback.Name` / `.Code` | `startupFcn` 본문만. 콜백이 없으면 필드 자체가 없을 수 있다 (redbutton) |
| `AppTypeData` | 최신 릴리스 파일에만 있었다 (CaTx, R2023a) |

cell 방향은 릴리스마다 다르다 (측정). R2019a 파일은 N×1이고 R2023a 파일은 1×N이다. 쓰는 도구는 그 파일이 쓰는 방향을 따라야 한다.

`document.xml` 안의 코드 배치 (측정: 세 예제 공통):

```
classdef App < matlab.apps.AppBase
    % Properties that correspond to app components   <- 생성 영역
    properties (Access = public) ... end
    <사용자 properties / 헬퍼 methods>                <- EditableSectionCode
    % Callbacks that handle component events          <- 콜백 영역 (본문만 Callbacks에)
    methods (Access = private) ... end
    % Component initialization                        <- 생성 영역 (createComponents)
    % App creation and deletion                       <- 생성 영역
end
```

## 2. 이중 진실과 어긋났을 때 생기는 일

코드는 `document.xml`과 `appModel.mat`(`code`) 두 곳에 있다.

| 경로 | 읽는 쪽 | 근거 |
|---|---|---|
| 명령창에서 앱 이름으로 실행 | `document.xml` | (측정) A·X는 1을 냈고, M(`appModel.mat`만 수정)은 마커가 실행되지 않았다 |
| App Designer로 열기 / Code View | `appModel.mat`을 바탕으로 코드를 다시 만든다 | (기록) "한쪽만 고치면 Code View에 옛 코드가 보인다". 사람 확인 목록 H2~H4 |
| App Designer에서 저장 | 편집기 모델로 `document.xml`을 다시 쓴다 → `document.xml`에만 넣은 수정이 사라진다 | (기록) "저장 시 롤백". 사람 확인 H10 |
| App Designer의 Run | **미확인**. 저장 후 실행하는지, 모델에서 만든 코드를 실행하는지 | 사람 확인 H2~H4 |

어긋남의 결과 (기록): ① 실행은 새 코드, 편집기는 옛 코드를 보여 준다 ② 열면 `*`(저장 안 됨)가 뜬다 ③ 그 상태로 저장하면 `document.xml` 쪽 수정이 사라진다.

## 3. `*` 유발 시나리오 목록

| # | 하는 일 | 결과 (기록) | 조치 순서 | 오히려 망가뜨린 조치 |
|---|---|---|---|---|
| S1 | `document.xml`만 수정 (콜백·startup·헬퍼) | `*`, Code View에 수정 없음, 저장 시 수정 소실 | `appModel.mat` `code`를 `document.xml`에 맞춤(MATLAB load → 수정 → save -struct) → 다시 압축 → MATLAB load 검사 → 사람이 열어 확인 | `*` 상태에서 일반 저장 → 수정 소실 |
| S2 | 콜백 본문에 `function` 줄이나 마지막 `end`를 넣음 | 함수가 중복되거나 깨진다 | 본문만 남긴다 | — |
| S3 | 헬퍼 함수를 콜백 methods 블록에만 넣고 `EditableSectionCode`에는 넣지 않음 | 열 때 헬퍼가 사라지거나 `*`가 뜬다 | 헬퍼는 editable 영역과 `EditableSectionCode` 양쪽에 둔다 | — |
| S4 | `ClassName` ≠ 파일 이름 (Save As로 `Foo_2`가 된 뒤 이름을 되돌릴 때 생김) | 다른 앱으로 취급하거나 `*`가 뜬다 | `Foo_2` **토큰만** `Foo`로 치환 (`code.ClassName`, CDATA, 메타데이터) | `Foo`를 전역 치환하면 이름에 `Foo`가 든 다른 문자열(제품명·하이픈 이름)이 깨졌다 |
| S5 | 코드는 맞는데 제목에만 `*` (컴포넌트 선언 순서, `createComponents` 공백, 특정 컴포넌트의 직렬화 차이) | 코드 비교로 안 잡힌다 | App Designer에서 **Save As**로 새 이름 저장 → 클래스 이름 토큰만 원래대로 되돌려 채택 | `createComponents`를 손으로 고쳐 `*`를 지우려 하면 더 꼬였다 |
| S6 | `appModel.mat`을 MATLAB 없이 다시 씀 | MATLAB이 `Cannot read file`로 못 읽는다 → 앱이 안 열린다 | MATLAB load/save -struct로 다시 함 | 정적 가드(해시, 일치 검사)는 통과했다. MATLAB load 검사에서야 잡혔다 |
| S7 | 저장한 릴리스보다 **옛** MATLAB에서 `appModel.mat`을 load/save | (측정) R2023a 파일을 R2022a에서 load하면 함수 핸들 경고가 난다. 그대로 저장하면 정보가 빠질 수 있다 (추정) | 같은 릴리스 이상에서 고친다 | 미확인 |
| S8 | 줄 끝 공백만 다름 | **미확인** (사람 확인 H6) | — | — |

계층 구분 (기록): **A층** = 코드 내용 불일치(S1~S4) → 두 곳 동기화로 해결. **B층** = 코드는 같은데 직렬화 차이(S5) → Save As + 이름 복원으로 해결.

## 4. 이중 패치 절차와 가드

1. 백업 (버전 관리에 커밋되어 있으면 그것이 백업이다)
2. 풀기 + 시점 해시 기록
3. `document.xml` 수정
4. 같은 내용을 `appModel.mat` `code`에 반영 — **MATLAB `load` → 필드 수정 → `save -struct`**
5. 가드 후 다시 압축
   - 한쪽만 바뀌었으면 거부한다 (풀 때의 해시와 비교. 의도한 동기화는 예외 플래그로 허용)
   - 콜백 본문에 `function` 줄이 있으면 거부한다
   - 결정적 순서로 압축하고, 백업 파일이나 해시 파일은 넣지 않는다
6. **MATLAB load 검사**: 실제 MATLAB에서 load해서 필드를 확인하고 경고도 실패로 본다. (기록) 한 번에 약 7초 걸린다. 이 검사가 생긴 계기가 S6이다
7. 사람이 App Designer로 열어 `*`와 Code View를 확인한다. 정상이면 저장하지 않는다

## 5. Export `.m`과 미러 사용 문제 (기록)

- **이중 관리:** App Designer의 Export to `.m`(한 방향)이나 압축을 푼 읽기용 사본을 원본처럼 고치면, `.mlapp`에 반영되지 않은 채 "완료" 처리되는 일이 생겼다. 규칙: 읽기용 사본(extract)은 힌트일 뿐이고, 진실은 `.mlapp`이다.
- **path 충돌:** 내보낸 `.m`, 패치 스크립트, `*_backup.m`을 앱 폴더(= MATLAB path, 컴파일 루트)에 두면 이름이 같은 함수를 가리거나 컴파일 대상에 섞였다. 그래서 이런 파일을 경로 밖 로컬 폴더로 옮기는 정리 커밋이 있었다. **미확인:** 같은 폴더에 `App.m`과 `App.mlapp`이 함께 있을 때 어느 쪽이 우선인지는 이 PC에서 재현하지 않았다.
- **읽기 캐시 신선도:** 읽기용 사본에 원본 해시를 함께 적고, 다르면 다시 풀게 했다.

## 6. 운영 규칙과 이유 (기록)

| 규칙 | 이유 |
|---|---|
| 같은 `.mlapp`을 두 작업(사람·에이전트·브랜치)이 동시에 고치지 않는다 | 바이너리 ZIP이라 병합이 안 된다. 나중에 쓴 쪽이 이긴다 |
| 임시 `.mlapp`을 앱 폴더에 만들지 않는다 (`_tmp_*.mlapp`, 백업 등) | path에 걸리면 클래스 이름 충돌이 나고, 컴파일 대상에도 섞인다. 임시 파일은 path 밖에 둔다 |
| `*`가 뜬 채 일반 저장하지 않는다 | `document.xml`에만 있던 수정이 사라진다 (S1) |
| 일반 zip 도구로 다시 압축하지 않는다 | 백업이나 해시 파일이 섞이는 것을 막고 가드를 강제하려는 것. 압축 순서·방식 자체는 결과에 영향이 없었다 (측정, 실험 E) |
| `appModel.mat`은 MATLAB으로만 쓴다 | S6 |
| 같은 실수가 두 번 나면 문서가 아니라 장치(스크립트 가드)로 올린다 | S6은 반려 기록 후 MATLAB load 검사 가드로 올라갔다 |
| `*` 판정은 사람이 한다 | 에이전트는 화면을 못 본다. 확인 대기 목록에 올리고 무엇을 볼지 적는다 |

## 6-1. 실전 앱 49개로 새로 안 것 (측정, 2026-12-05)

이 PC에 있는 비공개 실전 앱 49개를 레포 밖에 복사해 검사했다. 앱 이름과 내용은 기록하지 않았다. 상세는 `04-validation.md`.

- 콜백 안에 **중첩 함수**를 둔 앱이 9개 있었다. 따라서 "콜백 본문에 `function` 금지"는 "본문이 `function` 줄로 **시작**하면 안 된다"가 정확한 규칙이다. 처음 검사기는 이 경우를 오탐했고, 고쳤다.
- App Designer의 구획 주석(`% Callbacks that handle component events` 등)이 **없는** 앱이 있었다. 영역은 주석이 아니라 코드 블록 구조로 찾아야 한다.
- 함수 사이 **빈 줄 개수만** 두 곳이 다른 앱이 있었다. 그런데도 평소에 정상으로 쓰이던 앱이다. 그래서 이런 차이는 오류가 아니라 경고로 분류한다. 이것만으로 `*`가 뜨는지는 미확인이다.
- 아이콘 이미지가 MATLAB path에 없으면 `load`할 때 `invalidIconNotInPath` 경고가 난다. 앱 폴더에서 load하면 나지 않는다. 경고가 난 상태에서 다시 저장해도 `components` 바이트는 같았다(1개 앱으로 확인). 그래서 이 경고는 무해한 메모로 처리한다.
- 새 릴리스(R2023a)에서 저장한 앱을 R2022a에서 load하면 `MATLAB:dispatcher:UnresolvedFunctionHandle` 경고가 난다. 이 경고는 **`evalc`로 잡히지 않았다**. `lastwarn`으로 봐야 한다(측정).

## 6-2. `*`의 정체 (측정, 2026-12-05, R2022a)

자세한 기록은 `05-dirty-check.md`에 있다.

- App Designer는 앱을 열 때 `appModel.mat`로 클래스 코드를 다시 만든다. 그 코드와 `document.xml` 코드를 각각 해시해 비교한다. 해시 전에 주석·빈 줄·들여쓰기를 지운다. 해시가 다르면 `*`다.
- 그래서 빈 줄·들여쓰기 차이는 `*`를 만들지 않는다. **줄 끝 공백 차이는 만든다.**
- 모델 쪽 `ClassName`만 `_2`인 것은 `*`를 만들지 않았다. App Designer는 파일 이름으로 클래스 이름을 만든다.
- 옛 릴리스(R2019a)로 저장한 앱은 R2022a에서 컴포넌트 속성 선언 순서가 달라 `*`가 뜬다. 선언 순서만 바꾸면 사라진다. 동작은 바뀌지 않는다.
- 실제 앱 49개 중 11개는 고치기 전부터 `*`였다. 3개는 선언과 `createComponents`의 순서가 컴포넌트 트리와 달랐고, 7개는 코드 차이가 없었다(원인 미확인). 스킬로 고친 46개 중 새로 `*`가 생긴 것은 0개다.
- 앱에 따라 **열 때마다 컴포넌트 순서가 바뀌어** 고친 것이 없어도 `*`가 뜨는 경우가 있다 (현장에서 알려진 현상, 이 레포에서는 재현하지 않음). 이런 앱의 `*`는 편집 탓이 아니므로, 편집 전 판정과 비교해 사람에게 그렇게 알린다.
- 이 판정은 사람 없이 `mlapp_dirty_check.py`로 한다. 앱 사본을 App Designer로 열고 편집기의 dirty 표시를 읽은 뒤, 저장하지 않고 닫는다. 내부 API라 다른 릴리스에서는 바뀔 수 있다.
- 이 측정으로 sync 버그를 찾았다. 헬퍼 코드의 줄 끝 공백을 모델 쪽에서만 지워 `*`를 만들고 있었다. 고쳤다.

## 7. 규칙 전후 토큰 사용 기록

**원 레포에는 기록이 없다.** 원 레포 문서와 커밋 기록에서 토큰 사용량 측정치를 찾지 못했다. "규칙을 정한 뒤 줄었다"는 체감이었다. 이 키트로 새로 측정한 결과는 `03-tokens.md`에 있다. 같은 과제에서 스킬을 쓰면 비용이 약 58% 줄었고 시간은 약 70% 줄었다(각 3회, Sonnet 5.5).
