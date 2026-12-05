# 05. Measuring `*` without a person

Date: 2026-12-05. MATLAB R2022a Update 9, Windows 11.

Until now, whether App Designer shows `*` (unsaved changes) after opening an app was a human check (list H0–H14 in `02-experiments.md`). Agents in the scenario suite (`03-tokens.md`) that ran without the skill found that App Designer can be driven from MATLAB code, so this is now measured by a script: `skills/mlapp/scripts/mlapp_dirty_check.py`.

## How App Designer decides (measured)

On opening, App Designer (R2022a) regenerates the class code from `appModel.mat` in its web client and hashes it with `appdesigner.internal.codegeneration.createFileHash`. That function first removes non-executing code (comments, blank lines, indentation), then takes SHA-1. The file's code (`matlab/document.xml`) is hashed the same way. Different hashes → the app is marked dirty → `*`.

Consequences, all measured below:
- comments, blank lines and indentation never cause `*`;
- **trailing spaces do** (they survive the stripping);
- the order of the component-handle declarations does, and that order differs between releases.

## The check

`mlapp_dirty_check.py App.mlapp`:
1. copies the app (same file name) to a scratch folder, so App Designer never sees the original;
2. starts MATLAB with its desktop (`-r`, not `-batch`: App Designer needs its web window);
3. `mlapp_dirty_check.m` puts a probe in front of `createFileHash` that records each code text App Designer hashes. The probe is used only if it reproduces the product's hash for this app; otherwise the verdict is still given, without detail;
4. opens the copy with `appdesigner(file)`, waits until `AppModel.IsDirty` is set and steady for 15 s, records it, and exits with `exit force` (no save);
5. prints CLEAN / `*`, the differing executable lines, and a CAUSE line when only the declaration order differs.

About 30 s per app. A MATLAB window appears while it runs.

Internal APIs used (undocumented; may change in other releases): `appdesigner.internal.application.getAppDesignEnvironment`, `AppDesignerModel.Children(k).IsDirty/FullFileName`, `appdesigner.internal.codegeneration.getAppFileCode/createFileHash/removeNonExecutingCode`.

## Results (public samples and variants)

Control: a MathWorks example app saved by R2022a → CLEAN.

| App | Expected | `*`? | Difference shown |
|---|---|---|---|
| calculator, original (saved by R2019a) | ? | `*` | only the order of the 21 component declarations |
| same, declarations reordered (`--reorder-into`, sync, pack) | clean | **CLEAN** | — |
| reordered base + helper method + callback edit via the skill (unpack → code.m → sync → pack) | clean | **CLEAN** | — |

Variants rebuilt on the reordered base (`experiments/make_variants.py --src`):

| Variant | `*`? | Difference shown |
|---|---|---|
| B: both copies edited (sync) | CLEAN | — |
| E-sorted / E-reversed / E-stored: B with other ZIP order / no compression | CLEAN | — |
| A: document.xml only | `*` | startup lines missing in the regenerated code |
| M: appModel.mat only | `*` | startup lines only in the regenerated code |
| X: both, different | `*` | both sets of lines |
| W: one trailing space added in appModel.mat | `*` | that line, with the space |
| WI: two leading spaces added in appModel.mat | CLEAN | — |
| WB: a blank line added in appModel.mat | CLEAN | — |
| N: appModel.mat ClassName = `calculator_2` | **CLEAN** | — (App Designer takes the class name from the file name) |

Other public samples:

| App | `*`? | Difference shown |
|---|---|---|
| CaTx (saved by R2023a) opened in R2022a | `*` | generated lines: R2023a `ClickedFcn = createCallbackFcn(...)` vs R2022a's form |
| redbutton (saved by R2019a), untouched | `*` | none in code: hashes match. Cause outside the code (component data?), unconfirmed |

The earlier human-check files (`_work/human/*`, all derived from the R2019a calculator) all show `*` because of the declaration order; that masked every other effect. Removing it is what made the variant table above readable.

## Bug found: sync stripped trailing spaces

`mlapp_sync.py` wrote the editable section (helper methods) into `appModel.mat` with trailing spaces removed, while `document.xml` kept them. In apps whose helper code has trailing spaces this alone gives `*`. Seen in every file the skill had edited for the token trials (`20-tok-skill-*`, `07-A-fixed`, `11-E-sorted`): their only differences besides declaration order were 6 lines with trailing spaces. Fixed: the section is stored as is (blank lines at both ends dropped, as App Designer does). The static check now reports trailing-space differences as ERROR (they give `*`) and blank-line/indentation differences as WARN (they do not).

## Changes in the skill

- `mlapp_dirty_check.py` / `.m` added; SKILL.md step 7 uses it instead of asking a person (a person is asked only when it prints UNKNOWN).
- `mlapp_sync.py` allows the component declarations to be **reordered** (same lines, other order); any other change there is still refused.
- `--reorder-into WORK` rewrites `code.m` in the order App Designer expects when that is the only difference.
- `mlapp_check.py`: trailing spaces → ERROR; ClassName in appModel.mat only → WARN.
- SKILL.md §4 rewritten as a table of measured causes.

## Not covered

- Releases other than R2022a. The probe and the API may differ; the check then says UNKNOWN or gives no detail.
- The redbutton `*` (no code difference).
- Whether saving in App Designer is safe after the fixes (no save is ever done by the check).
