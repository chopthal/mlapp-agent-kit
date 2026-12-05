# 02. 공개 예제 실험 (R2022a Update 9, Windows 11)

예제와 해시는 `samples.md`에 있다. 변형 파일 생성은 `experiments/make_variants.py`와 `experiments/raw_mat_rewrite.py`가 하고, 명령창 실행 관찰은 `experiments/run_cmdline.m`이 한다. 키트 스크립트는 `skills/mlapp/scripts/`에 있다.

## 관찰 방법

calculator.mlapp의 `startupFcn` 본문에 마커를 넣었다. 마커는 값을 출력하고 `setappdata(groot,'MLAPP_KIT_MARK',값)`으로 남긴다.
- 1 = `document.xml`에만 넣은 코드
- 2 = `appModel.mat`에만 넣은 코드 (MATLAB으로 씀)
- 3 = 두 곳에 같은 코드를 넣음 (정상 이중 패치)

클래스 이름이 파일 이름과 같아야 하므로, 변형마다 폴더를 따로 두고 파일 이름은 모두 `calculator.mlapp`로 유지했다.

## 변형과 결과

| 변형 | 내용 | 정적 검사 (`mlapp_check`) | MATLAB load 검사 | 명령창 실행 (`calculator`) |
|---|---|---|---|---|
| 원본 | 수정 없음 | OK | PASS | — |
| A | `document.xml`만 = 1 | MISMATCH (startup) | PASS | **1** |
| M | `appModel.mat`만 = 2 | MISMATCH (startup) | PASS | **마커 없음** |
| X | doc = 1, mat = 2 | MISMATCH | PASS | **1** |
| B | 두 곳 = 3 (`mlapp_sync.py`) | OK | PASS | **3** |
| E-sorted / E-reversed | B를 다른 항목 순서로 압축 | OK | PASS | 3 |
| E-stored | B를 무압축(STORED)으로 압축 | OK | PASS | 3 |
| N | `ClassName` = `calculator_2` (MATLAB으로 씀) | MISMATCH (ClassName) | PASS → 키트 검사는 이름 불일치를 실패로 바꿈 | 마커 없음 (startup 비어 있음) |
| W | `appModel.mat` 콜백 한 줄 끝에 공백 1개 | WARN (공백만 다름) | PASS | — |
| A-fixed / N-fixed / W-fixed | A·N·W를 `mlapp_sync.py`로 복구 | OK | (A-fixed 단계에서 sync 내부 reload 검사 PASS) | — |
| R-stale | MATLAB 없이 `code` 변수를 다시 직렬화·압축. 헤더는 그대로 | MISMATCH (의도한 편집) | **FAIL: `Cannot read file`** | — |
| R-fixed | R-stale과 같되, 헤더의 서브시스템 위치값(116~123바이트)을 새 위치로 고침 | MISMATCH (의도한 편집) | **PASS** | — |
| R-same | 내용은 그대로 두고 재직렬화만, 위치값 고침 | OK | PASS | — |
| B-redbutton | redbutton(startup 없음) 콜백 1줄 추가 → sync | OK | PASS | — |
| B-CaTx | R2023a 파일 콜백 1줄 추가 → sync | — | **sync 거부**: R2022a에서 load할 때 함수 핸들 경고(`PositionableComponent.m>adjustInnerSize...`). 원본 CaTx도 load 검사 FAIL (경고) | — |

## 결론 (실험별)

**A. `document.xml`만 수정**
- ② 명령창 실행은 `document.xml` 코드를 쓴다. **(측정)** A=1, X=1, M=마커 없음.
- ① App Designer Run, ③ 열고 저장한 뒤 남는 코드: **사람 확인 대기** (H2·H3·H4·H10). ③은 사람이 저장한 파일을 받아 `mlapp_check`로 어느 쪽 코드가 남았는지 판정한다.

**B. 두 곳 모두 수정**
- MATLAB `load` → 수정 → `save -struct -v7`로 쓴 파일은 MATLAB load와 App Designer 파일 리더(`appdesigner.internal.serialization.FileReader`) 모두 통과했다. **(측정)** R2019a 파일 두 개로 확인.
- 반대 시험: MATLAB 없이 다시 쓴 MAT은 **깨지는 것을 재현했다 (측정, R-stale)**. 오류 문구가 원 기록과 같다(`Cannot read file`). 직접 원인은 **헤더의 서브시스템 위치값이 낡은 것**이었다. `code` 길이가 바뀌면 뒤따르는 MCOS 서브시스템 블록의 위치가 밀린다. 위치값만 고치면 MATLAB load는 통과했다 (R-fixed). 하지만 이 결과는 MATLAB load만 통과한 것이다. App Designer가 여는지는 사람 확인 H13에 남겼고, 다른 릴리스나 다른 형식(문자 인코딩, 64자 필드명 등)은 미확인이다. **그래서 스킬은 계속 "MATLAB으로만 쓴다"를 권한다.** 원 레포 사고의 원인이 같았는지는 **추정**이다.
- 저장한 릴리스보다 옛 MATLAB에서 고치면 load 경고가 난다 (측정, R2023a 파일을 R2022a에서). 키트는 경고를 실패로 처리해서 쓰기 전에 멈춘다.

**C. `*` 유발 시나리오 재현과 조치**
- 재현 파일을 만들었다: S1(A), 모델만 수정(M), 양쪽 불일치(X), S4(N), S8(W).
- 조치: `mlapp_sync.py`(`document.xml` → `appModel.mat`) 후 다시 압축. 정적 일치와 MATLAB 읽기는 복구됐다 (측정, A-fixed·N-fixed·W-fixed).
- `*`가 실제로 사라지는지는 **사람 확인 대기** (H7·H8·H9). S5(B층, 직렬화 차이)는 공개 예제에서 재현할 방법을 찾지 못해 **미확인**이다.

**D. 공식 Toolkit 비교 (R2022a)**
- `matlab-agentic-toolkit`(커밋 `f4ea3b4`)의 `AppDesignerAgentInterface.p`는 R2022a에서 **로드는 되지만**, `open()`과 `create()` 모두 즉시 실패했다. **(측정)**
  `Unable to resolve the name 'appdesigner.internal.document.AppDocument.getAllOpenApps'.` (`MATLAB:undefinedVarOrClass`)
  R2022a에 없는 내부 API를 부른다.
- 결과: calculator.mlapp의 콜백 수정은 **불가**. 원본 파일은 바뀌지 않았다(SHA 동일). 다만 `open()`이 실패하기 전에 같은 폴더에 `calculator.mlapp.backup`을 남겼다.
- 툴킷 README의 "R2021a 이상"은 툴킷 전체(MCP 서버 등)의 조건이다. `matlab-build-app` 스킬의 앱 편집은 R2022a에서 동작하지 않았다. 어느 릴리스부터 되는지는 **미확인**이다(R2026b를 설치하면 대조 가능).
- 참고로 툴킷 문서도 `.mlapp`은 "바이너리라 손으로 고치지 말고 API로만 고친다"고 하며, 툴킷 `save()`는 실제 제품 로더로 다시 읽어 보는 게이트를 둔다. 이 키트의 MATLAB load 검사와 같은 발상이다.

**E. 다시 압축할 때**
- 항목 순서(원래·정렬·역순)와 압축 방식(DEFLATE·STORED)은 MATLAB load와 명령창 실행에 **영향이 없었다** (측정). App Designer 열기에는 영향이 없을 것으로 보지만 사람 확인 H11·H12가 남았다.
- 원본 ZIP의 항목 시각(1980-01-01 등)은 보존하지 않아도 load에 영향이 없었다 (측정).

## 사람 확인 목록 (`_work/human/`)

> 2026-12-05 갱신: 이 목록의 `*` 판정은 `mlapp_dirty_check.py`로 자동 측정했다(`05-dirty-check.md`). 이 파일들은 모두 R2019a 원본에서 나와 선언 순서 때문에 `*`였다. 순서를 고친 기준 파일로 만든 변형의 결과가 05에 있다. App Designer에서 저장한 뒤 남는 코드(H2·H3·H4·H10)는 여전히 사람 확인이 필요하다.

각 폴더의 `calculator.mlapp`(14번은 `redbutton.mlapp`)을 App Designer로 **하나씩** 연다. 클래스 이름이 같으니 다음 파일을 열기 전에 닫는다. 저장은 하지 않는다(H10만 예외).

| ID | 폴더 | 볼 것 |
|---|---|---|
| H0 | 00-original | 제목에 `*`가 있나 (대조군. R2019a 파일을 R2022a로 열 때 원래 뜨는지) |
| H1 | 01-B-dual | `*` 여부. Code View `startupFcn`에 `MLAPP_KIT_MARK=3` 줄이 보이나. Run 시 명령창에 `MARK=3`이 나오나 |
| H2 | 02-A-doc-only | `*` 여부. Code View `startupFcn`에 마커가 보이나(비었나). Run 시 명령창에 `MARK=1`이 나오나, 아무것도 안 나오나 |
| H3 | 03-M-model-only | `*` 여부. Code View에 `MARK=2`가 보이나. Run 시 `MARK=2`가 나오나 |
| H4 | 04-X-diverge | Code View에 1과 2 중 어느 것이 보이나. Run 시 1과 2 중 어느 것이 나오나. `*` 여부 |
| H5 | 05-N-classname | `*` 여부. 앱 이름이나 탭 이름이 `calculator_2`로 보이나 |
| H6 | 06-W-whitespace | `*` 여부 (줄 끝 공백 하나 차이만으로 뜨나) |
| H7 | 07-A-fixed | `*` 없음 기대. Code View에 `MARK=1` |
| H8 | 08-N-fixed | `*` 없음 기대 |
| H9 | 09-W-fixed | `*` 없음 기대 |
| H10 | 10-A-save-test | 열고 **Ctrl+S로 저장**한 뒤 닫는다. 그다음 에이전트가 `mlapp_check`로 어느 쪽 코드가 남았는지 판정 |
| H11 | 11-E-sorted | 열리나, `*` 여부 |
| H12 | 12-E-stored | 열리나, `*` 여부 |
| H13 | 13-R-rawwriter-fixed | 열리나 (MATLAB 없이 쓰고 위치값만 고친 파일), `*` 여부 |
| H14 | 14-redbutton-dual | `*` 여부. Code View `LAUNCHButtonPushed` 첫 줄에 `disp('MLAPP_KIT edit')` |

결과가 나오면 이 문서와 `01-knowhow.md`의 "미확인"을 갱신한다.
