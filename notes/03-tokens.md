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
- Criterion 3 (`*`) is pending a person; until then neither condition is a full pass.
- n = 3 per condition, one model, one task. Treat the numbers as an indication, not a benchmark.
