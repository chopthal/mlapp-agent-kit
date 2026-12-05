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
7. Ask App Designer itself whether it would show `*`:
   ```bash
   python scripts/mlapp_dirty_check.py App.mlapp --matlab "<…>"   # CLEAN (no `*`) | `*` + the differing lines
   ```
   It opens a **copy** in App Designer (a MATLAB window appears for ~30 s), reads the editor's dirty flag and quits without saving. Run it **before** editing too: if the app already shows `*`, your edit did not cause it. When it prints UNKNOWN (App Designer could not start, e.g. no desktop session), ask a person: "Open App.mlapp in App Designer. Is there a `*` in the title? Please do not save."

The scripts **refuse** (and change nothing) when:
- generated code changed: component properties (reordering them is allowed), `createComponents`, constructor/`delete`, or a callback's `function` line;
- a new function was put in the callbacks block (App Designer would drop it; put helpers in the editable section);
- `code.m` has edits that were not synced, or only one of the two copies changed;
- the copies still disagree, or MATLAB warns while loading the model.

Adding, renaming or deleting **components or callbacks** cannot be done here: the component model must change too. Do that step in App Designer (a person), save, then edit bodies with this skill.

## 4. When App Designer shows `*`

Do not save. How App Designer decides (R2022a, tested): on opening it regenerates the class code from `appModel.mat` and compares it with `document.xml` after removing comments, blank lines and indentation. **Any other difference gives `*`, including trailing spaces.** `mlapp_dirty_check.py` shows that difference; `mlapp_check.py` finds most of them without MATLAB.

| What `mlapp_dirty_check.py` / `mlapp_check.py` shows | Cause | Fix |
|---|---|---|
| a body or helper differs (`ERROR: … differs`) | one copy was edited without the other | if `document.xml` (what runs) is right: unpack, `mlapp_sync.py` with `code.m` untouched (copies from `document.xml`), `mlapp_pack.py --allow-model-only` |
| `ERROR: only trailing spaces differ` | same, whitespace only | same as above |
| `CAUSE: only the ORDER of the component declarations differs` | the app was saved by an older release, which orders the `properties (Access = public)` lines differently (tested: R2019a app in R2022a) | unpack, `mlapp_dirty_check.py App.mlapp --reorder-into work/App`, then sync and pack. Only the order changes; behavior does not |
| the same lines in another order in the declarations **and** in `createComponents` | the component tree order no longer matches the saved code (seen in 3 of 49 real apps, before any edit). In some apps the order changes **every time the app is opened**, so `*` appears with no edit at all (known from field use; not reproduced here) | not fixable here: creation order can matter, and saving may not make it stick. Tell the person the `*` was there before your edit; your body edits do not make it worse (tested) |
| a generated line differs, e.g. `ClickedFcn = createCallbackFcn(...)` vs a string | the app uses features of a newer release than this MATLAB (tested: R2023a app in R2022a) | open it with the release that saved it; do not save it in the older one |
| `no detail: … something other than the code` | component data, not code (seen on one R2019a sample; cause unconfirmed) | nothing to fix in code. A person may decide to save it once in App Designer (that re-saves it in the current release; untested whether it clears `*`) |

Not causes of `*` (tested on R2022a): blank-line or indentation differences (`WARN`), a `ClassName` in `appModel.mat` that differs from the file name (`WARN`; sync aligns it anyway), ZIP entry order or compression.

Never hand-edit `createComponents` to chase `*`. Change lost or app broken → restore the backup.

## 5. Do not

| Don't | Why |
|---|---|
| Edit `document.xml` (or `code.m`) and stop there | Running uses `document.xml` (tested), the editor uses `appModel.mat`: you get `*` or the change disappears on the next save |
| Write `appModel.mat` without MATLAB | MATLAB rejected such a file with `Cannot read file` (tested: the header's subsystem offset goes stale). Fixing the offset made it load, but App Designer opening is unconfirmed and other traps may exist |
| Put `function`/`end` in a callback body | duplicate or broken functions |
| Save in App Designer while `*` is shown | changes that only `document.xml` had are lost |
| Hand-edit `createComponents` to remove `*` | it is regenerated from the component model; find the real cause with `mlapp_dirty_check.py` |
| Keep an exported `.m` or an unpacked copy as a second source | the `.mlapp` is the only source of truth |
| Leave exported `.m`, temporary `.mlapp` or `*_backup.m` files in the app folder (MATLAB path) | name clashes, compiler picks them up; keep work folders off the path |
| Let two people/agents edit the same `.mlapp` at once | binary file, no merge: last writer wins |
| Edit with an older MATLAB than the one that saved the app | load warnings, newer-release data may be lost |

## 6. Limits

- **Not an official tool.** Built by observing undocumented internals; a MATLAB release may change them. Tested: edits with R2022a on apps saved by R2019a, R2022a and R2022b (2 public + 46 real-world apps, all round-trips passed the checks, and none gained a `*` from the edit); R2023a-saved apps were refused on R2022a, as intended. Other editing releases are untested.
- **Not a full reverse engineering.** `components` and `appData` are not interpreted; MATLAB loads and saves them untouched.
- **Editing needs MATLAB.** Reading and the static check do not.
- **`*` is checked through App Designer's internal API** (`mlapp_dirty_check.py`, tested on R2022a only). It needs a MATLAB desktop session; other releases may change that API, and then the check reports UNKNOWN and a person must look.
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
| `scripts/mlapp_dirty_check.py` + `mlapp_dirty_check.m` | opens a copy in App Designer: would it show `*`, and why; `--reorder-into` fixes declaration order | yes (desktop) |

MATLAB is found via `--matlab`, then `MLAPP_KIT_MATLAB`, then `matlab` on PATH. Pass `--matlab` when several releases are installed. Python 3.8+ standard library only (tested with 3.14).
