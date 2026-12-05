# mlapp-agent-kit

MATLAB은 떠나기 어렵다.
수학 모델링이 편하고, 잘 만들어진 툴박스가 많다. 한번 쓰기 시작하면 다른 언어로 옮기기 힘들다.

문제는 UI다.
UI를 App Designer로 만들면 `.mlapp` 파일이 생긴다. 이건 사실 압축 파일이라서, 일반 IDE에서는 코드를 열어 볼 수조차 없다.

에이전트도 마찬가지다.
압축을 풀면 코드가 두 곳에 들어 있다. 이걸 모르고 한쪽만 고치면 App Designer에서 열 때 `*`가 뜨거나, 저장할 때 고친 내용이 사라진다. 다른 한쪽을 MATLAB 없이 다시 쓰면 아예 열리지 않는다.
나는 이걸 파악하는 데 토큰을 많이 태웠다. 규칙을 정하고 나서야 줄었다. 과제 6개를 새 세션에서 5번씩 다시 재 보니, 이 스킬이 있을 때 결과물 25개 중 24개가 `*` 없이 열렸다(없을 때 10개). 비용은 모든 과제에서 줄었고, 어려운 과제에서는 시간이 12~19분에서 3~4분으로 줄었다([측정](notes/03-tokens.md)).

MathWorks도 길을 냈다. R2026b부터는 앱을 텍스트로 저장할 수 있고, 에이전트용 도구도 무료로 내놓았다. 다만 그 도구는 내가 쓰는 R2022a에서는 앱을 열지도 못했다.
버전을 올리면 잘 되던 기능이 깨져서 옛 버전에 머무는 팀이 있다. 구독을 끊고 앱만 남는 팀도 있다. 나도 그렇다.

그래서 내가 겪은 시행착오를 스킬로 정리했다.
읽고 검사하는 건 MATLAB 없이 한다. 고치는 건 옛 버전 MATLAB으로 하되(R2022a에서 확인), 쓸 때마다 MATLAB이 실제로 읽는지 검사한다. App Designer가 `*`를 띄울지도 App Designer에게 직접 물어본다.

공식 도구가 아니다. 완벽한 리버스 엔지니어링도 아니다. 반드시 백업하고 써야 한다.
대신 `*`가 떴을 때 무엇부터 봐야 하는지는 정리해 두었다.

## 들어 있는 것

- `skills/mlapp/SKILL.md`: 에이전트가 읽는 스킬. 구조, 읽기, 고치기, `*` 수습, 하지 말 것, 한계
- `skills/mlapp/scripts/`: Python 표준 라이브러리 스크립트와 작은 MATLAB 함수들
- `notes/`: 노하우 정리(01), 공개 예제 실험(02), 토큰·시나리오 측정(03), 실제 앱 검증(04), `*` 자동 판정(05)
- `experiments/`: 실험 재현용 스크립트. `raw_mat_rewrite.py`는 "MATLAB 없이 쓰면 깨진다"를 보여 주는 **반대 시험 전용**이다
- `samples.md`: 실험에 쓴 공개 예제의 출처, 커밋, 해시, 라이선스. 파일 자체는 레포에 넣지 않는다
- `tests/`: 자동 테스트. 공개 예제를 고정 커밋으로 받아 SHA-256을 확인한 뒤 돈다. MATLAB 테스트는 `MLAPP_KIT_MATLAB`이 있을 때만 돈다

영어 안내는 [README.md](README.md)에 있다.

## 빠른 사용

```bash
python skills/mlapp/scripts/mlapp_check.py App.mlapp --list          # 읽기: 두 곳 일치 검사 (MATLAB 불필요)
python skills/mlapp/scripts/mlapp_unpack.py App.mlapp work/App       # work/App/code.m 로 코드 읽기
# 고치기: work/App/code.m 수정 후 (두 곳 반영 + 가드)
python skills/mlapp/scripts/mlapp_sync.py work/App --matlab "<matlab>"
python skills/mlapp/scripts/mlapp_pack.py work/App App.mlapp
python skills/mlapp/scripts/mlapp_matlab_check.py App.mlapp --matlab "<matlab>"
python skills/mlapp/scripts/mlapp_dirty_check.py App.mlapp --matlab "<matlab>"  # App Designer가 `*`를 띄우는지 (사본으로 확인)
```

확인한 환경: Windows 11, MATLAB R2022a Update 9, Python 3. 공개 예제는 R2019a·R2023a에서 저장된 파일이다.
