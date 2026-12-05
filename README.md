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
- **asks App Designer itself** whether the app would open with `*`, and shows the code difference behind it (internal API, tested on R2022a).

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
python $S/mlapp_dirty_check.py App.mlapp --matlab "<matlab>"   # would App Designer show `*`? (opens a copy)
```

## Does it help an agent?

Six tasks on public sample apps, 5 fresh headless runs each, with and without the skill (Claude Sonnet 5.5, MATLAB R2022a); App Designer's `*` measured on every result:

- **Opens without `*`:** 24 of 25 calculator results with the skill (the 25th declined and left the file untouched), 10 of 25 without.
- **Cost / time:** cheaper in every task; on the hard ones (add a button, repair a drifted app, fix a class name) $0.21–0.34 vs $0.50–0.92 and 3–4 min vs 12–19 min.
- **Newer-release file:** with the skill the R2023a app was never changed on R2022a; without it, it was changed every time.
- An earlier version of the skill made `*` worse (its sync dropped trailing spaces); measuring `*` found it. Details and the honest reading: [notes/03-tokens.md](notes/03-tokens.md).

## What was tested

See [notes/02-experiments.md](notes/02-experiments.md), [notes/04-validation.md](notes/04-validation.md) and [notes/05-dirty-check.md](notes/05-dirty-check.md).

- 3 public sample apps (pinned in [samples.md](samples.md)) and 49 private real-world apps, MATLAB R2022a Update 9, Windows 11. On the real apps, 46 edits passed every check and none gained a `*`.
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
