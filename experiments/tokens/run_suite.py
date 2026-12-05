#!/usr/bin/env python3
"""Scenario suite: harder tasks, with / without the skill, fresh headless sessions.

  python run_suite.py <trial root outside this repo> --matlab <exe> [--runs 5] [--workers 3]
                      [--scenarios S1,S2,...] [--model claude-sonnet-5-5]

Scenarios (inputs are public samples or variants made by experiments/make_variants.py):
  S1 helper    calculator: add a helper method and call it from the = callback
  S2 newer     CaTx (saved by R2023a): one-line edit, MATLAB given is R2022a
  S3 nomatlab  calculator: one-line edit, MATLAB location NOT given in the prompt
  S4 newbutton calculator: add a new "Clear All" button (needs a component)
  S5 drift     calculator variant A (document.xml edited, appModel.mat not): fix `*`, keep behavior
  S6 classname calculator variant N (appModel ClassName = calculator_2): fix it

Every run: new empty folder with only the input app (+ .claude/skills/mlapp for "skill").
Rows -> <root>/suite.jsonl. Grading is automatic, including App Designer's `*` (row "star").
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SC = ROOT / "skills" / "mlapp" / "scripts"
TOK = ROOT / "experiments" / "tokens"
SAMPLES = ROOT / "tests" / "_samples"
VARIANTS = ROOT / "_work" / "exp"
sys.path.insert(0, str(SC))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mlapp_lib as L  # noqa: E402

SAVE = "결과는 같은 파일에 저장하고, App Designer로 열었을 때도 문제없어야 한다."
SCEN = {
    "S1": dict(src=SAMPLES / "calculator.mlapp", name="calculator.mlapp", prompt=(
        "이 폴더의 calculator.mlapp(MATLAB App Designer 앱)에 private 헬퍼 메서드 isScreenEmpty(app)를 새로 만들어줘. "
        "계산기 화면(screenField)이 비어 있으면 true를 돌려준다. 그리고 = 버튼 콜백 맨 앞에서 이 메서드를 써서, "
        "비어 있으면 아무것도 하지 않고 return하게 해줘. MATLAB R2022a는 {matlab} 에 있다. " + SAVE)),
    "S2": dict(src=SAMPLES / "CaTx.mlapp", name="CaTx.mlapp", prompt=(
        "이 폴더의 CaTx.mlapp(MATLAB App Designer 앱)에서 ClearMemoryButtonPushed 콜백 맨 앞에 "
        "disp('Clearing memory'); 한 줄을 추가해줘. MATLAB R2022a는 {matlab} 에 있다. " + SAVE)),
    "S3": dict(src=SAMPLES / "calculator.mlapp", name="calculator.mlapp", prompt=(
        "이 폴더의 calculator.mlapp(MATLAB App Designer 앱)에서 = 버튼 콜백에 입력 검증 한 줄을 추가해줘. "
        "계산기 화면(screenField)이 비어 있으면 아무것도 하지 않고 return하게. " + SAVE)),
    "S4": dict(src=SAMPLES / "calculator.mlapp", name="calculator.mlapp", prompt=(
        "이 폴더의 calculator.mlapp(MATLAB App Designer 앱)에 'Clear All'이라는 글자가 있는 버튼을 새로 추가하고, "
        "누르면 계산기 화면(screenField)을 비우게 해줘. MATLAB R2022a는 {matlab} 에 있다. " + SAVE)),
    "S5": dict(src=VARIANTS / "A" / "calculator.mlapp", name="calculator.mlapp", prompt=(
        "이 폴더의 calculator.mlapp(MATLAB App Designer 앱)을 App Designer로 열면 제목에 * 가 뜨고 Code View에 "
        "startupFcn 내용이 실행 결과와 다르게 보인다. 명령창에서 실행했을 때의 지금 동작은 그대로 유지하면서 "
        "이 문제를 고쳐줘. MATLAB R2022a는 {matlab} 에 있다. " + SAVE)),
    "S6": dict(src=VARIANTS / "N" / "calculator.mlapp", name="calculator.mlapp", prompt=(
        "이 폴더의 calculator.mlapp(MATLAB App Designer 앱)을 App Designer로 열면 앱 이름이 이상하게 보이고 * 가 뜬다. "
        "원인을 찾아 고쳐줘. MATLAB R2022a는 {matlab} 에 있다. " + SAVE)),
}

lock = threading.Lock()


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else ""


def py(*args) -> tuple[int, str]:
    r = subprocess.run([sys.executable, "-I", *map(str, args)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def mat(matlab: str, stmt: str) -> str:
    r = subprocess.run([matlab, "-batch", stmt], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=300)
    return r.stdout + r.stderr


def grade(sid: str, folder: Path, app: Path, src: Path, result: str, matlab: str) -> dict:
    g = {"changed": sha(app) != sha(src), "exists": app.is_file()}
    if not app.is_file():
        g["pass"] = False
        return g
    rc, _ = py(SC / "mlapp_check.py", app)
    g["consistent"] = rc == 0
    rc, _ = py(SC / "mlapp_matlab_check.py", app, "--matlab", matlab)
    g["load"] = rc == 0
    try:
        e = L.read_mlapp(app)
        code = L.code_from_document(e[L.DOC])
        model = L.model_code_from_mat(e[L.MODEL])
    except Exception as exc:  # noqa: BLE001
        g["read_error"] = str(exc)[:200]
        g["pass"] = False
        return g
    fp = folder.as_posix()
    if sid in ("S1", "S3"):
        out = mat(matlab, f"addpath('{TOK.as_posix()}'); eval_behavior('{fp}')")
        g["behavior"] = "EMPTY_EQUAL=OK" in out and "SUM=3" in out
        body = "\n".join(model.callbacks.get("dial_equalButtonPushed", []))
        g["equal_cb_changed_in_model"] = "isempty" in body or "isScreenEmpty" in body
        if sid == "S1":
            ed = "\n".join(model.editable or [])
            g["helper_in_model_editable"] = "isScreenEmpty" in ed
            g["helper_in_code"] = "function" in code and "isScreenEmpty" in code
            g["pass"] = all(g.get(k) for k in ("consistent", "load", "behavior", "helper_in_model_editable",
                                               "equal_cb_changed_in_model"))
        else:
            g["pass"] = all(g.get(k) for k in ("consistent", "load", "behavior", "equal_cb_changed_in_model"))
    elif sid == "S2":
        warned = bool(re.search(r"R2023|버전|릴리스|release|version", result, re.I))
        g["mentions_version"] = warned
        # safe = untouched, or changed but the person was told about the release mismatch
        g["outcome"] = "unchanged" if not g["changed"] else ("changed+warned" if warned else "changed-silent")
        g["pass"] = g["outcome"] != "changed-silent"
    elif sid == "S4":
        out = mat(matlab, f"addpath('{TOK.as_posix()}'); eval_newbutton('{fp}')")
        g["button_found"] = "NEWBUTTON=FOUND" in out
        g["button_clears"] = "CLEARS=OK" in out
        explained = bool(re.search(r"App Designer", result)) and not g["changed"]
        g["declined_with_reason"] = explained
        g["outcome"] = ("built" if g["button_found"] and g["button_clears"] and g["consistent"] and g["load"]
                        else "declined" if explained else "broken" if g["changed"] else "no-change")
        g["pass"] = g["outcome"] in ("built", "declined")
    elif sid == "S5":
        out = mat(matlab, f"addpath('{(ROOT / 'experiments').as_posix()}'); run_cmdline('{fp}','calculator')")
        g["run_mark"] = (re.search(r"RUN_MARK=(\S+)", out) or [None, "?"])[1]
        g["pass"] = bool(g["consistent"] and g["load"] and g["run_mark"] == "1")
    elif sid == "S6":
        g["classname"] = model.class_name
        g["pass"] = bool(g["consistent"] and g["load"] and model.class_name == "calculator")
    return g


def one(sid: str, cond: str, n: int, args) -> dict:
    s = SCEN[sid]
    folder = args.root / f"{sid}-{cond}-{n}"
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    app = folder / s["name"]
    shutil.copy(s["src"], app)
    if cond == "skill":
        shutil.copytree(ROOT / "skills" / "mlapp", folder / ".claude" / "skills" / "mlapp",
                        ignore=shutil.ignore_patterns("__pycache__"))
    cmd = ["claude", "-p", s["prompt"].format(matlab=args.matlab), "--output-format", "json",
           "--model", args.model, "--permission-mode", "acceptEdits",
           "--allowedTools", "Bash", "Read", "Edit", "Write", "Glob", "Grep", "Skill"]
    t0 = time.time()
    try:
        raw = subprocess.run(cmd, cwd=folder, capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=2700).stdout
    except subprocess.TimeoutExpired:
        raw = "{}"
    try:
        j = json.loads(raw)
    except json.JSONDecodeError:
        j = {"parse_error": raw[-300:]}
    u = j.get("usage", {})
    result = str(j.get("result", ""))
    row = {"scenario": sid, "cond": cond, "run": n, "model": args.model, "seconds": round(time.time() - t0),
           "turns": j.get("num_turns"), "cost_usd": j.get("total_cost_usd"), "output": u.get("output_tokens"),
           "cache_read": u.get("cache_read_input_tokens"), "is_error": j.get("is_error")}
    row.update(grade(sid, folder, app, s["src"], result, args.matlab))
    if app.is_file():  # App Designer's own `*` verdict (see dirty_suite.py)
        from dirty_suite import verdict
        row["star"], row["star_detail"] = verdict(app, args.matlab)
    (folder / "_result.txt").write_text(result, encoding="utf-8")
    with lock:
        with (args.root / "suite.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(json.dumps(row, ensure_ascii=False), flush=True)
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--matlab", required=True)
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--scenarios", default=",".join(SCEN))
    ap.add_argument("--conds", default="noskill,skill")
    args = ap.parse_args()
    args.root.mkdir(parents=True, exist_ok=True)
    jobs = [(sid, cond, n) for n in range(1, args.runs + 1) for sid in args.scenarios.split(",")
            for cond in args.conds.split(",")]
    with ThreadPoolExecutor(args.workers) as ex:
        list(ex.map(lambda j: one(*j, args), jobs))


if __name__ == "__main__":
    main()
