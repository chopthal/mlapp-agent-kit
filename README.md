# mlapp-agent-kit

An agent skill (and small scripts) for reading and editing **MATLAB App Designer `.mlapp` files** without breaking them — built for people who stay on an older MATLAB release.

[한국어 README](README.ko.md)

## Why

A `.mlapp` is a ZIP archive, so an ordinary editor — or a coding agent — cannot even see the code. Unzip it and the code is stored **twice**:

- `matlab/document.xml` — the code MATLAB runs
- `appdesigner/appModel.mat` — the code the App Designer editor shows

Change one copy and App Designer shows `*`, or quietly throws your change away on the next save. Rewrite the `.mat` file without MATLAB and the app no longer opens.

MathWorks now offers official routes — plain-text apps from R2026b and an agent toolkit — but in our test the toolkit could not even open a `.mlapp` on R2022a. Teams that stay on an older release (because upgrades break things, or the subscription ended and only the apps remain) still need a way.

This kit:
- **reads and checks without MATLAB** (Python standard library only);
- **edits with your existing MATLAB** (tested on R2022a): you edit one plain `code.m`, the scripts write both copies, MATLAB writes the `.mat` file, and MATLAB must read the result back before you are done;
- **refuses** edits it cannot make safely (generated code, new callbacks, older MATLAB than the file, one-sided changes).

Not an official tool, not a full reverse engineering. Always keep a backup.

## Install

Copy `skills/mlapp/` into your agent's skills folder, e.g. `.claude/skills/mlapp/` in a project or `~/.claude/skills/mlapp/` for all projects (Claude Code). Other agents can be pointed at `skills/mlapp/SKILL.md`.

Requirements: Python 3.8+; for editing, a local MATLAB (found via `--matlab`, `MLAPP_KIT_MATLAB` or `PATH`).

## Use without an agent

```bash
S=skills/mlapp/scripts
python $S/mlapp_check.py App.mlapp --list            # both copies agree? (no MATLAB)
python $S/mlapp_unpack.py App.mlapp work/App         # read/edit work/App/code.m
python $S/mlapp_sync.py work/App --matlab "<matlab>" # guards, then write both copies
python $S/mlapp_pack.py work/App App.mlapp           # repack (old file kept as .bak-<time>)
python $S/mlapp_matlab_check.py App.mlapp --matlab "<matlab>"
# finally: open in App Designer, confirm there is no `*`, do not save
```

## Does it help an agent?

Same task, fresh headless sessions, 3 runs each (Claude Sonnet 5.5): with the skill the agent spent **~58% less** ($0.15 vs $0.36 per task) and finished **~70% faster** (44 s vs 149 s). On this small sample app the agent also succeeded without the skill; the skill made it cheaper and added guards rather than deciding success. Details: [notes/03-tokens.md](notes/03-tokens.md).

## What was tested

See [notes/02-experiments.md](notes/02-experiments.md) and [notes/04-validation.md](notes/04-validation.md).

- 3 public sample apps (pinned in [samples.md](samples.md)) and 49 private real-world apps, MATLAB R2022a Update 9, Windows 11.
- Automated tests: `python -m unittest discover -s tests` (MATLAB tests run when `MLAPP_KIT_MATLAB` is set).

## Repository layout

| Path | |
|---|---|
| `skills/mlapp/` | the skill: `SKILL.md` + `scripts/` |
| `tests/` | unit and MATLAB tests (samples downloaded and hash-checked) |
| `notes/` | know-how (Korean), experiments, validation, token trial |
| `experiments/` | scripts that reproduce the experiments; `raw_mat_rewrite.py` is a **negative test only** |

## License

MIT. Sample apps are not redistributed; see `samples.md` for their sources and licenses.
