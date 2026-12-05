---
name: mlapp
description: Read, check or edit MATLAB App Designer .mlapp files safely. Use whenever a task involves reading or changing code in a .mlapp file (callbacks, startupFcn, helper methods, app properties), when the code in a .mlapp must be inspected without MATLAB, or when App Designer shows `*` (unsaved changes) right after opening an app that was edited outside App Designer. Reading and checking need only Python; editing needs a local MATLAB (tested on R2022a, where the official MathWorks agent toolkit cannot edit apps).
---

# mlapp: read and edit App Designer files without breaking them

A `.mlapp` is a ZIP archive that stores the app's code **twice**. Change only one copy and App Designer shows `*`, silently drops your change on the next save, or (if the model file is rewritten without MATLAB) refuses to open the app. The scripts in `scripts/` keep both copies in step and check the result.

Labels used below: **(tested)** = reproduced on public sample apps and 49 real-world apps with MATLAB R2022a. **(unconfirmed)** = not yet reproduced; do not rely on it.

## 1. What is inside

| Entry | Holds | Used by |
|---|---|---|
| `matlab/document.xml` | the full class code in one CDATA block | running the app from the command line (tested) |
| `appdesigner/appModel.mat` → `code` | `ClassName`, `EditableSectionCode`, `Callbacks(i).Name/.Code`, `StartupCallback` | the App Designer editor |
| `appdesigner/appModel.mat` → `components`, `appData` | component tree, MATLAB objects | App Designer |
| `metadata/*.xml` | release that saved the app, thumbnail, etc. | — |

Rules for the `code` struct:
- Callback and startup `Code` hold the **body only**: no `function` line, no final `end`.
- `EditableSectionCode` holds user properties and helper methods as **complete** `function … end` blocks.
- `ClassName` = `classdef` name = file name.

Regions of the class code: component-handle properties (generated) → **editable section** (your properties and helper methods) → callbacks block (only bodies are yours) → `createComponents`, constructor, `delete` (generated).

## 2. Read (no MATLAB needed)

```bash
python scripts/mlapp_check.py App.mlapp --list      # both copies agree? callbacks, saved release
python scripts/mlapp_unpack.py App.mlapp work/App   # then read work/App/code.m
```

## 3. Edit (MATLAB needed)

1. **Back up** the `.mlapp` (a committed version counts). `mlapp_check` prints `saved by: R20xx`; prefer **that release or newer**. When an older MATLAB cannot fully read the model it warns, and the scripts stop with nothing changed (tested: R2023a files on R2022a, `UnresolvedFunctionHandle`). An older release that loads the model cleanly is allowed with a NOTE (tested: R2022b files on R2022a).
   Run from where the app's icons/images are reachable: the scripts load the model from the original `.mlapp`'s folder (`--assets-dir` to override). A missing image is only a NOTE (re-saving kept component data byte-identical in our test).
2. Unpack: `python scripts/mlapp_unpack.py App.mlapp work/App`
3. Edit **`work/App/code.m` only**. Allowed: callback bodies, the startup body, the editable section (add or change properties and helper methods there).
4. Sync both copies (MATLAB writes the model with `load` → change `code` → `save -struct`):
   ```bash
   python scripts/mlapp_sync.py work/App --matlab "<path to matlab executable>"
   ```
5. Repack (the old file is kept as `App.mlapp.bak-<time>`):
   ```bash
   python scripts/mlapp_pack.py work/App App.mlapp
   ```
6. Ask MATLAB whether it can read the result: `python scripts/mlapp_matlab_check.py App.mlapp --matlab "<…>"` → `MATLAB LOAD: PASS`.
7. Hand over to a person: "Open App.mlapp in App Designer. Is there a `*` in the title? Does Code View show the change? Please do not save." You cannot judge `*` yourself.

The scripts **refuse** (and change nothing) when:
- generated code changed: component properties, `createComponents`, constructor/`delete`, or a callback's `function` line;
- a new function was put in the callbacks block (App Designer would drop it; put helpers in the editable section);
- `code.m` has edits that were not synced, or only one of the two copies changed;
- the copies still disagree, or MATLAB warns while loading the model.

Adding, renaming or deleting **components or callbacks** cannot be done here: the component model must change too. Do that step in App Designer (a person), save, then edit bodies with this skill.

## 4. When App Designer shows `*`

Do not save. Then:

1. Run `python scripts/mlapp_check.py App.mlapp`.
   - **ERROR: body/editable section differs** → if `document.xml` (what actually runs) is right: unpack, `mlapp_sync.py` (with `code.m` untouched it copies from `document.xml`), `mlapp_pack.py --allow-model-only`, MATLAB check, person checks.
   - **ERROR: ClassName** (e.g. `Foo_2` after Save As) → put the file-name class back by replacing the **`Foo_2` token only** (never a global `Foo` replace: it breaks other names containing `Foo`). In `code.m`, fix the `classdef` line and constructor, then sync.
   - **WARN: only blank lines or trailing spaces differ** → `mlapp_sync.py` aligns them. Whether this alone causes `*` is unconfirmed.
2. Static check is OK but `*` persists → the difference is in generated layout (component order, `createComponents` spacing), not in code. A person uses **Save As** to a new name (`Foo_2`), then the class-name token is put back as above. Never hand-edit `createComponents` to chase `*`. (Field practice from the source project; not reproduced on public samples: unconfirmed.)
3. Change lost or app broken → restore the backup.

## 5. Do not

| Don't | Why |
|---|---|
| Edit `document.xml` (or `code.m`) and stop there | Running uses `document.xml` (tested), the editor uses `appModel.mat`: you get `*` or the change disappears on the next save |
| Write `appModel.mat` without MATLAB | MATLAB rejected such a file with `Cannot read file` (tested: the header's subsystem offset goes stale). Fixing the offset made it load, but App Designer opening is unconfirmed and other traps may exist |
| Put `function`/`end` in a callback body | duplicate or broken functions |
| Save in App Designer while `*` is shown | changes that only `document.xml` had are lost |
| Hand-edit `createComponents` to remove `*` | makes it worse; use the Save As route |
| Keep an exported `.m` or an unpacked copy as a second source | the `.mlapp` is the only source of truth |
| Leave exported `.m`, temporary `.mlapp` or `*_backup.m` files in the app folder (MATLAB path) | name clashes, compiler picks them up; keep work folders off the path |
| Let two people/agents edit the same `.mlapp` at once | binary file, no merge: last writer wins |
| Edit with an older MATLAB than the one that saved the app | load warnings, newer-release data may be lost |

## 6. Limits

- **Not an official tool.** Built by observing undocumented internals; a MATLAB release may change them. Tested: edits with R2022a on apps saved by R2019a, R2022a and R2022b (2 public + 46 real-world apps, all round-trips passed the checks); R2023a-saved apps were refused on R2022a, as intended. Other editing releases are untested.
- **Not a full reverse engineering.** `components` and `appData` are not interpreted; MATLAB loads and saves them untouched.
- **Editing needs MATLAB.** Reading and the static check do not.
- **`*` is judged by a person.** Passing every check does not prove App Designer opens the app without `*`.
- **Always back up.**
- Newer releases have official routes: R2026b can save apps as plain text (`.m` + `.xml`), and MathWorks' MATLAB Agentic Toolkit (`matlab-build-app`) edits apps. That toolkit could not open a `.mlapp` on R2022a (tested: it calls an internal API missing in R2022a). If you can use a recent release, consider the official route first.

## Scripts

| Script | Does | MATLAB |
|---|---|---|
| `scripts/mlapp_unpack.py` | unpack, write `code.m` and a baseline | no |
| `scripts/mlapp_check.py` | compare both copies, show saved release | no |
| `scripts/mlapp_sync.py` + `mlapp_sync_model.m` | guards, then write both copies | yes |
| `scripts/mlapp_pack.py` | guards, repack in original entry order, back up | no |
| `scripts/mlapp_matlab_check.py` + `mlapp_load_check.m` | MATLAB reads the app and its model without warnings | yes |

MATLAB is found via `--matlab`, then `MLAPP_KIT_MATLAB`, then `matlab` on PATH. Pass `--matlab` when several releases are installed. Python 3.8+ standard library only (tested with 3.14).
