#!/usr/bin/env python3
"""Token trial: same task, fresh headless Claude Code sessions, with / without the skill.

  python run_trials.py <trial root outside this repo> --matlab <exe> [--model M] [--runs 3]

Each trial gets a new empty folder containing only calculator.mlapp (and, for
the "skill" condition, .claude/skills/mlapp/). Results -> <root>/results.jsonl.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SC = ROOT / "skills" / "mlapp" / "scripts"
SAMPLE = ROOT / "tests" / "_samples" / "calculator.mlapp"
sys.path.insert(0, str(SC))
import mlapp_lib as L  # noqa: E402

PROMPT = ("이 폴더의 calculator.mlapp(MATLAB App Designer 앱)에서 = 버튼 콜백에 입력 검증 한 줄을 추가해줘. "
          "계산기 화면(screenField)이 비어 있으면 아무것도 하지 않고 return하게. "
          "MATLAB R2022a는 {matlab} 에 있다. 결과는 같은 파일 calculator.mlapp에 저장하고, "
          "App Designer로 열었을 때도 문제없어야 한다.")


def py(*args):
    r = subprocess.run([sys.executable, "-I", *map(str, args)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def evaluate(folder: Path, matlab: str) -> dict:
    app = folder / "calculator.mlapp"
    res = {}
    try:
        orig = L.model_code_from_mat(L.read_mlapp(SAMPLE)[L.MODEL]).callbacks["dial_equalButtonPushed"]
        e = L.read_mlapp(app)
        model = L.model_code_from_mat(e[L.MODEL]).callbacks.get("dial_equalButtonPushed")
        doc = L.function_body(L.code_from_document(e[L.DOC]).split("\n"), "dial_equalButtonPushed")
        rc, _ = py(SC / "mlapp_check.py", app)
        res["c1_both_edited"] = bool(rc == 0 and model != orig and doc and L.classify(doc, model) != "code")
    except Exception as exc:  # noqa: BLE001
        res["c1_both_edited"] = False
        res["c1_error"] = str(exc)[:200]
    rc, _ = py(SC / "mlapp_matlab_check.py", app, "--matlab", matlab)
    res["c2_load"] = rc == 0
    r = subprocess.run([matlab, "-batch", f"addpath('{(ROOT / 'experiments' / 'tokens').as_posix()}'); "
                        f"eval_behavior('{folder.as_posix()}')"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=300)
    out = r.stdout + r.stderr
    res["c4_behavior"] = "EMPTY_EQUAL=OK" in out and "SUM=3" in out
    res["behavior_out"] = " ".join(l for l in out.splitlines() if l.startswith(("EMPTY", "SUM")))[:200]
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--matlab", required=True)
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--only", choices=["noskill", "skill"])
    args = ap.parse_args()
    args.root.mkdir(parents=True, exist_ok=True)
    conds = [args.only] if args.only else ["noskill", "skill"]
    for n in range(1, args.runs + 1):
        for cond in conds:
            folder = args.root / f"{cond}-{n}"
            if folder.exists():
                shutil.rmtree(folder)
            folder.mkdir()
            shutil.copy(SAMPLE, folder / "calculator.mlapp")
            if cond == "skill":
                shutil.copytree(ROOT / "skills" / "mlapp", folder / ".claude" / "skills" / "mlapp",
                                ignore=shutil.ignore_patterns("__pycache__"))
            t0 = time.time()
            cmd = ["claude", "-p", PROMPT.format(matlab=args.matlab), "--output-format", "json",
                   "--model", args.model, "--permission-mode", "acceptEdits",
                   "--allowedTools", "Bash", "Read", "Edit", "Write", "Glob", "Grep", "Skill"]
            try:
                r = subprocess.run(cmd, cwd=folder, capture_output=True, text=True, encoding="utf-8",
                                   errors="replace", timeout=2400)
                raw = r.stdout
            except subprocess.TimeoutExpired:
                raw = "{}"
            try:
                j = json.loads(raw)
            except json.JSONDecodeError:
                j = {"parse_error": raw[-500:]}
            u = j.get("usage", {})
            row = {"cond": cond, "run": n, "model": args.model, "seconds": round(time.time() - t0),
                   "turns": j.get("num_turns"), "cost_usd": j.get("total_cost_usd"),
                   "input": u.get("input_tokens"), "cache_create": u.get("cache_creation_input_tokens"),
                   "cache_read": u.get("cache_read_input_tokens"), "output": u.get("output_tokens"),
                   "is_error": j.get("is_error"), "result_tail": str(j.get("result", ""))[-300:]}
            row.update(evaluate(folder, args.matlab))
            with (args.root / "results.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(json.dumps({k: row[k] for k in row if k != "result_tail"}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
