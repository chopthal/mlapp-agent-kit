# 04. Validation on real-world apps

Date: 2026-12-05. MATLAB R2022a Update 9, Windows 11, Python 3.14.

## Material

49 private App Designer apps from one production code base (copies only, outside this repo; originals never opened for writing; copies deleted afterwards). App names and code are not recorded here: `experiments/roundtrip.py` prints anonymous ids only.

| Saved by | Apps |
|---|---|
| R2022a | 42 |
| R2022b | 4 |
| R2023a | 3 |

## 1. Static check (`mlapp_check.py`, no MATLAB)

| Version of the checker | Consistent | Notes |
|---|---|---|
| first draft | 40 / 49 | 9 false alarms: callbacks containing **nested functions** were flagged; 1 app without App Designer's section comments could not be parsed |
| final | **49 / 49** | 2 apps carry a WARN: only blank lines differ between the copies |

Fixes that came from this: a body may contain nested functions (only its first line must not be `function`); regions are found from the code's block structure, not from comments; whitespace-only differences are warnings.

## 2. Edit round trip (`roundtrip.py`)

Per app: unpack → add one comment line to `code.m` (first callback body, or the editable section when the app has no callbacks) → `mlapp_sync.py` → `mlapp_pack.py` → `mlapp_check.py` → `mlapp_matlab_check.py`.

| Run | Edited | Refused (correctly) | Failed |
|---|---|---|---|
| icons next to the apps (normal use) | **46** (sync, pack, static check, line present in both copies, MATLAB load: all pass) | 3 (all R2023a: `UnresolvedFunctionHandle` on R2022a) | 0 |
| icons removed (worst case) | 46, of which 5 printed the harmless missing-image NOTE | 3 (R2023a) | 0 |

Edit targets: 45 callback bodies, 4 editable sections.

## 3. App Designer `*` before and after the edit (`roundtrip.py --dirty`)

Same 49 copies, same edit, plus `mlapp_dirty_check.py` on the original copy and on the edited result (see `05-dirty-check.md`). Run after the trailing-space fix in `mlapp_sync.py`.

| | Apps |
|---|---|
| edited (sync, pack, static check, MATLAB load all pass) | 45 + 1 rerun (see below) |
| refused, saved by R2023a | 3 |
| **edit introduced a new `*`** | **0** of 46 |
| already `*` before the edit, same verdict after | 11 |
| — only the order of component declarations differs | 1 (fixable with `--reorder-into`) |
| — the same lines in another order in the declarations **and** in `createComponents` | 3 (component tree order differs from the saved code; not fixed by the skill) |
| — no code difference (hashes equal) | 7 (cause outside the code, unconfirmed) |
| clean before and after | 34 + 1 rerun |

One app failed in the first pass because MATLAB itself crashed (`fatal error`, access violation) while other MATLAB sessions were running in parallel; run alone it passed and stayed clean. A similar crash happened once while building variants; both looked like transient MATLAB faults, not a skill problem.

The R2023a apps were clean before editing (they use no newer-release feature), but `mlapp_sync.py` still refuses them because MATLAB warns while loading their model.

## Bugs found by this validation (fixed)

1. Nested functions flagged as errors (false alarm, 9 apps).
2. Apps without section comments not parsed (1 app).
3. Missing icon files made MATLAB warn, so 5 R2022a apps were refused while their icons were absent. Fix: load from the app's folder; treat `MATLAB:ui:*:invalidIconNotInPath` as a NOTE. A re-save without icons kept the `components` bytes identical (1 app).
4. A first fix captured warnings with `evalc`, which **does not see** `UnresolvedFunctionHandle`, so R2023a files slipped through for one run. Fix: `lastwarn`, switching off harmless ids one by one and loading again. A MATLAB test now pins this behavior.

## Not covered

- `*` on releases other than R2022a (the check uses internal APIs).
- Editing with releases other than R2022a; macOS/Linux.
- Adding components or callbacks (out of scope by design).
