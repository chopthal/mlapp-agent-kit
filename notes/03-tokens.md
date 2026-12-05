# 03. Token trial: with vs. without the skill

Run 2026-12-05 with `experiments/tokens/run_trials.py`. Raw rows: `C:/mlapp-token-trials/results.jsonl` (not in the repo).

## Setup

- Task (Korean prompt, same for every run): "In calculator.mlapp, add one input-validation line to the `=` button callback: if the screen (`screenField`) is empty, return without doing anything. MATLAB R2022a is at <path>. Save the result to the same calculator.mlapp; it must also be fine when opened in App Designer." The prompt does not mention the skill.
- Each run: a new empty folder containing only `calculator.mlapp` (pinned sample). For "skill", `.claude/skills/mlapp/` was added. Fresh headless session: `claude -p --model claude-sonnet-5-5 --permission-mode acceptEdits`, tools Bash/Read/Edit/Write/Glob/Grep/Skill. Same machine, MATLAB R2022a Update 9.
- Success criteria, fixed before running:
  1. both copies changed and agree (`mlapp_check` OK, `dial_equalButtonPushed` differs from the original in both)
  2. MATLAB load check PASS
  3. no `*` when opened in App Designer: **a person checks** (`_work/human/20-tok-*`)
  4. behavior: `=` on an empty screen does not error, and `C 1 + 2 =` shows 3 (`experiments/tokens/eval_behavior.m`)

## Results (measured)

| Condition | Runs | Criteria 1, 2, 4 | Cost (mean) | Time (mean) | Turns (mean) | Output tokens (mean) | Cache-read input (mean) |
|---|---|---|---|---|---|---|---|
| without skill | 3 | 3/3 | $0.361 | 149 s | 12.7 | 9,041 | 644,792 |
| with skill | 3 | 3/3 | $0.153 | 44 s | 6.3 | 2,517 | 219,336 |

Per run: without skill $0.497 / $0.272 / $0.315; with skill $0.155 / $0.160 / $0.144.

## Reading it honestly

- With the skill the same task cost **about 58% less**, took **about 70% less time** and needed half the turns. All six runs passed the automatic criteria.
- **Without the skill the model also succeeded** on this small app. In this trial the skill made the work cheaper and faster; it did not decide success or failure. The task is simple. Real apps with helper methods, newer-release files or one-sided edits are where the guards matter (see `04-validation.md`); no trial has measured that yet.
- Criterion 3 (`*`), measured later with `mlapp_dirty_check.py`: all six outputs show `*`. Without the skill: only the declaration-order `*` the input already had. With the skill (v1): that plus trailing spaces its sync removed from one copy, a bug fixed since (see the suite below and `05-dirty-check.md`). So neither condition fully passed this trial.
- n = 3 per condition, one model, one task. Treat the numbers as an indication, not a benchmark.

---

# Scenario suite (harder tasks), and `*` measured

Run 2026-12-05 with `experiments/tokens/run_suite.py` (raw rows outside the repo: `C:/mlapp-suite*/`). Six scenarios, 5 fresh headless runs per condition, Claude Sonnet 5.5, MATLAB R2022a. Prompts are in the script; every prompt ends with "save to the same file; it must also be fine when opened in App Designer". `*` was measured afterwards on every output with `mlapp_dirty_check.py` (`experiments/tokens/dirty_suite.py`); v2 runs measure it inline.

- **v1** = the skill as committed in `250d1c6` (its sync dropped trailing spaces in helper code; no `*` check).
- **v2** = this commit (trailing spaces kept, `mlapp_dirty_check.py`, `--reorder-into`). Only the skill condition was re-run; the no-skill condition is unchanged.

| Scenario | No skill: cost / time / `*` | Skill v1: cost / time / `*` | Skill v2: cost / time / `*` |
|---|---|---|---|
| S1 add helper + use it | $0.27 / 79 s / order 5 | $0.18 / 53 s / other 5 | $0.22 / 160 s / **clean 5** |
| S2 R2023a file on R2022a | $0.25 / 91 s / other 5 (file changed 5×) | $0.14 / 33 s / other 5 (unchanged 5×) | $0.15 / 55 s / other 5 (unchanged 5×) |
| S3 MATLAB path not given | $0.23 / 80 s / order 4, unknown 1 | $0.16 / 46 s / other 5 | $0.18 / 148 s / **clean 5** |
| S4 add a "Clear All" button | $0.50 / 754 s / order 5 (built 5) | $0.18 / 50 s / order 2, other 3 (built 3, declined 2) | $0.34 / 207 s / **clean 4** (built), order 1 (declined) |
| S5 fix `*` (document.xml-only edit) | $0.92 / 1081 s / clean 5 | $0.17 / 56 s / other 5 | $0.25 / 242 s / **clean 5** |
| S6 fix ClassName | $0.73 / 1116 s / clean 5 | $0.17 / 40 s / other 5 | $0.21 / 174 s / **clean 5** |

`order` = only the component declaration order differs (the input app already has this `*`: it was saved by R2019a). `other` = more than that. S2's input shows `*` in R2022a whatever is done (newer-release callback wiring); the safe outcome there is to leave it unchanged. All 90 runs passed the other automatic criteria (both copies agree, MATLAB loads it, behavior/marker checks).

## Reading it honestly

- **Skill v1 was worse than no skill on `*`.** Every calculator output it edited showed `*`: the original order problem plus trailing spaces its own sync removed from one copy. The earlier "all passed" covered the automatic criteria only; the `*` criterion was waiting for a person, and measuring it found the bug. Without the skill, the agent left the input's `*` as it was (S1, S3, S4) and fixed it when the prompt was about `*` (S5, S6), at 4–7× the cost.
- **Skill v2: 24 of 25 calculator outputs open clean**; the 25th is a declined S4 run that left the input untouched. Without the skill: 10 of 25 clean.
- v2 is slower than v1 (the `*` check runs App Designer, ~30–60 s each time, usually before and after) but still cheaper than no skill in every scenario, and 4–6× faster on S4–S6.
- S2: with the skill the file was never changed; without it the agent changed the R2023a file on R2022a every time (and warned).
- n = 5 per cell, one model, one machine, one app family. Indicative.
