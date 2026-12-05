# 공개 예제 (파일은 `_samples/`에 있고, gitignore 대상)

받은 날: 2026-12-05. 받을 때 각 레포의 LICENSE를 해당 커밋 기준으로 다시 확인했다. 원본은 `_samples/orig/`에 읽기 전용으로 두었고, 실험은 `_work/`의 사본으로만 했다.

| 파일 | 출처 | 커밋 | 라이선스 | 저장 릴리스 | SHA-256 |
|---|---|---|---|---|---|
| `calculator.mlapp` | https://github.com/erkandem/mlAppKit/blob/02a80a591646523899f15ed70e48dda7341db28c/firstplugin/calculator.mlapp | `02a80a591646523899f15ed70e48dda7341db28c` | MIT (Copyright (c) 2019 Erkan Demiralay) | R2019a | `73fcb785eaceaf6fbd13d5943c3289de19c733647bb6ed4d71f40320ad6566b6` |
| `redbutton.mlapp` | https://github.com/erkandem/mlAppKit/blob/02a80a591646523899f15ed70e48dda7341db28c/firstplugin/redbutton.mlapp | 위와 같음 | MIT (위와 같음) | R2019a | `739273088f762200d07601c90acd9c0b8370dee56430416a0ed87b4267a7713d` |
| `CaTx.mlapp` | https://github.com/dotTHzTAG/CaTx/blob/8125e7ddb5956a43f27d9bc64ab292d8ec80fdbd/CaTx.mlapp | `8125e7ddb5956a43f27d9bc64ab292d8ec80fdbd` | MIT (Copyright (c) 2023 dotTHzTAG) | R2023a | `f2a658828401ad4df2d9da4538ba3c20bd0e2bdffa1fc0494ae3c05d755a8bc2` |

비교용 공식 도구 (`_vendor/`에 있고, gitignore 대상. 재배포하지 않음):

| 대상 | 출처 | 커밋 | 라이선스 |
|---|---|---|---|
| MATLAB Agentic Toolkit | https://github.com/matlab/matlab-agentic-toolkit | `f4ea3b4521cf9ff518468cdaa92fc80c6e47f4da` (2026-12-04) | MathWorks 라이선스(BSD 형식에 "MathWorks 제품과 함께 쓸 때만" 조건 추가). 핵심 API는 P-code(`.p`)로 배포된다 |

다시 받는 방법: `curl -LO https://raw.githubusercontent.com/<repo>/<commit>/<path>` 뒤 `sha256sum`으로 대조.
