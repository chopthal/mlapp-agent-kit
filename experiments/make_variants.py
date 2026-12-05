#!/usr/bin/env python3
"""Build experiment variants of a sample .mlapp (calculator) under _work/exp/.

Each variant lives in its own folder and keeps the file name calculator.mlapp,
because the class name must equal the file name for MATLAB to run it.

Marker: the startup body prints and records MLAPP_KIT_MARK. The value tells
which copy of the code ran:
  1 = came from matlab/document.xml
  2 = came from appdesigner/appModel.mat
  3 = both copies carry the same edit (proper dual patch)

Variants:
  A   document.xml only = 1, appModel.mat untouched (startup empty)
  M   appModel.mat only = 2 (written by MATLAB), document.xml untouched
  X   document.xml = 1, appModel.mat = 2
  B   both = 3 (document.xml edited, then mlapp_sync.py)
  E-sorted / E-reversed / E-stored   = B packed with other entry order / no compression
  N   ClassName in appModel.mat changed to calculator_2 (MATLAB), code untouched
  W   whitespace-only difference: one trailing space added to a callback line in appModel.mat
  WI  indentation-only difference: two extra leading spaces on that line in appModel.mat
  WB  blank-line-only difference: a blank line added inside that callback body in appModel.mat

  python make_variants.py [--src calculator.mlapp] [--out _work/exp]
(--src: e.g. a copy whose component declarations were put in this release's order
with mlapp_dirty_check.py --reorder-into, so that difference does not mask others)
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "mlapp" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import mlapp_lib as L  # noqa: E402
from matlab_runner import find_matlab, mq, run_batch  # noqa: E402

SRC = ROOT / "_samples" / "orig" / "calculator.mlapp"
EXP = ROOT / "_work" / "exp"
PY = [sys.executable, "-I"]


def marker_body(value: int, where: str) -> list:
    return [
        f"            fprintf('MLAPP_KIT_MARK={value} ({where})\\n');",
        f"            setappdata(groot, 'MLAPP_KIT_MARK', {value});",
    ]


def sh(*args):
    r = subprocess.run([*PY, *map(str, args)], capture_output=True, text=True)
    print(r.stdout.strip())
    if r.returncode != 0:
        print(r.stderr.strip())
        raise SystemExit(f"failed: {args}")


def fresh(name: str) -> Path:
    d = EXP / name
    if d.exists():
        shutil.rmtree(d)
    (d / "unpacked").mkdir(parents=True)
    sh(SCRIPTS / "mlapp_unpack.py", SRC, d / "unpacked", "--force")
    # variants edit document.xml / appModel.mat directly on purpose; no code.m
    (d / "unpacked" / L.EDIT_COPY).unlink()
    return d


def set_doc_startup(work: Path, body: list) -> None:
    p = work / L.DOC
    xml = p.read_bytes()
    code = L.code_from_document(xml)
    lines = code.split("\n")
    i, j = L.find_function(lines, "startupFcn")
    lines[i + 1:j] = body
    # keep the original line endings style of the CDATA (LF in these samples)
    p.write_bytes(L.replace_document_code(xml, "\n".join(lines)))


def matlab_set_model(work: Path, plan: dict, matlab: str) -> None:
    plan_path = work / ".plan.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    rc, out = run_batch(matlab, f"mlapp_sync_model({mq(work)}, {mq(plan_path)});")
    plan_path.unlink()
    print(out.strip().splitlines()[-1] if out.strip() else "")
    if rc != 0:
        raise SystemExit(out)


def matlab_eval(statement: str, matlab: str) -> None:
    rc, out = run_batch(matlab, statement)
    if rc != 0:
        raise SystemExit(out)


def pack(d: Path, *flags, out_name="calculator.mlapp"):
    sh(SCRIPTS / "mlapp_pack.py", d / "unpacked", d / out_name, *flags)


def main():
    global SRC, EXP
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, default=SRC)
    ap.add_argument("--out", type=Path, default=EXP)
    a = ap.parse_args()
    SRC, EXP = a.src.resolve(), a.out.resolve()
    matlab = find_matlab(None)
    EXP.mkdir(parents=True, exist_ok=True)

    d = fresh("A")
    set_doc_startup(d / "unpacked", marker_body(1, "document.xml"))
    pack(d, "--allow-doc-only", "--allow-mismatch")

    d = fresh("M")
    matlab_set_model(d / "unpacked", {"Startup": marker_body(2, "appModel.mat")}, matlab)
    pack(d, "--allow-model-only", "--allow-mismatch")

    d = fresh("X")
    set_doc_startup(d / "unpacked", marker_body(1, "document.xml"))
    matlab_set_model(d / "unpacked", {"Startup": marker_body(2, "appModel.mat")}, matlab)
    pack(d, "--allow-mismatch")

    d = fresh("B")
    set_doc_startup(d / "unpacked", marker_body(3, "both"))
    sh(SCRIPTS / "mlapp_sync.py", d / "unpacked", "--matlab", matlab)
    pack(d)
    for name, flags in (("E-sorted", ["--order", "sorted"]), ("E-reversed", ["--order", "reversed"]),
                        ("E-stored", ["--store"])):
        e = EXP / name
        if e.exists():
            shutil.rmtree(e)
        e.mkdir()
        # pack from B's unpacked folder into E's folder
        sh(SCRIPTS / "mlapp_pack.py", d / "unpacked", e / "calculator.mlapp", *flags)

    d = fresh("N")
    matlab_eval("S = load(" + mq(d / "unpacked" / L.MODEL) + "); S.code.ClassName = 'calculator_2'; "
                "save(" + mq(d / "unpacked" / L.MODEL) + ", '-struct', 'S', '-v7');", matlab)
    pack(d, "--allow-model-only", "--allow-mismatch")

    d = fresh("W")
    matlab_eval("S = load(" + mq(d / "unpacked" / L.MODEL) + "); "
                "i = find(strcmp({S.code.Callbacks.Name}, 'dial_equalButtonPushed')); "
                "S.code.Callbacks(i).Code{1} = [S.code.Callbacks(i).Code{1} ' ']; "
                "save(" + mq(d / "unpacked" / L.MODEL) + ", '-struct', 'S', '-v7');", matlab)
    pack(d, "--allow-model-only", "--allow-mismatch")

    for name, edit in (("WI", "S.code.Callbacks(i).Code{1} = ['  ' S.code.Callbacks(i).Code{1}];"),
                       ("WB", "S.code.Callbacks(i).Code = [S.code.Callbacks(i).Code(:); {''}];")):
        d = fresh(name)
        matlab_eval("S = load(" + mq(d / "unpacked" / L.MODEL) + "); "
                    "i = find(strcmp({S.code.Callbacks.Name}, 'dial_equalButtonPushed')); " + edit +
                    " save(" + mq(d / "unpacked" / L.MODEL) + ", '-struct', 'S', '-v7');", matlab)
        pack(d, "--allow-model-only", "--allow-mismatch")

    print("variants written under", EXP)


if __name__ == "__main__":
    main()
