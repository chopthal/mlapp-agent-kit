#!/usr/bin/env python3
"""Copy code from matlab/document.xml into appModel.mat (through MATLAB).

  python mlapp_sync.py work/App [--matlab <matlab exe>] [--dry-run]

Use after editing matlab/document.xml in a folder made by mlapp_unpack.py.
Python reads document.xml and writes a plan (.mlapp-kit-plan.json); MATLAB
(mlapp_sync_model.m) applies it with load -> change `code` -> save -struct.

What it syncs: ClassName, the editable section, the startup body and the
body of every callback that already exists in appModel.mat.
What it cannot do: add/rename/remove callbacks or components. Those live in
the component model too; do them in App Designer.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mlapp_lib as L  # noqa: E402
from matlab_runner import find_matlab, mq, run_batch  # noqa: E402

PLAN = ".mlapp-kit-plan.json"


def build_plan(work: Path) -> tuple[dict, list]:
    code = L.code_from_document((work / L.DOC).read_bytes())
    model = L.model_code_from_mat((work / L.MODEL).read_bytes())
    lines = code.split("\n")
    notes = []
    plan = {"ClassName": L.class_name_from_code(code), "Callbacks": {}}
    region = L.editable_region(lines)
    if region is None:
        raise SystemExit("cannot locate the editable section in document.xml; refusing to guess")
    # App Designer keeps the editable block without surrounding blank lines
    plan["EditableSectionCode"] = L.normalize_block(region)
    if model.startup is not None:
        body = L.function_body(lines, model.startup[0])
        if body is None:
            raise SystemExit(f"{model.startup[0]} not found in document.xml")
        plan["Startup"] = body
    for name in model.callbacks:
        body = L.function_body(lines, name)
        if body is None:
            raise SystemExit(f"callback {name} is in appModel.mat but not in document.xml "
                             "(renamed or deleted?) - do that in App Designer")
        bad = [l for l in body if l.strip().startswith("function ")]
        if bad:
            raise SystemExit(f"callback {name}: nested 'function' line in body: {bad[0].strip()}")
        plan["Callbacks"][name] = body
    # functions in the callbacks block that the model does not know
    try:
        a = next(i for i, l in enumerate(lines) if l.strip() == L.CALLBACK_MARKER)
        b = next(i for i, l in enumerate(lines) if l.strip() == L.COMPONENT_INIT_MARKER)
        import re
        for l in lines[a:b]:
            m = re.match(r"^\s*function\s+(?:\[[^\]]*\]\s*=\s*|\w+\s*=\s*)?(\w+)\s*\(", l)
            if m and m.group(1) not in model.callbacks and (not model.startup or m.group(1) != model.startup[0]):
                notes.append(f"WARN: {m.group(1)} is in the callbacks block of document.xml but not in "
                             "appModel.mat; App Designer will not know it. Add callbacks in App Designer.")
    except StopIteration:
        pass
    return plan, notes


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work_dir", type=Path)
    ap.add_argument("--matlab")
    ap.add_argument("--dry-run", action="store_true", help="write the plan, do not start MATLAB")
    args = ap.parse_args(argv)
    work = args.work_dir
    plan, notes = build_plan(work)
    for n in notes:
        print(n)
    plan_path = work / PLAN
    plan_path.write_text(json.dumps(plan, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"plan: {plan_path} ({len(plan['Callbacks'])} callbacks)")
    if args.dry_run:
        return 0
    rc, out = run_batch(find_matlab(args.matlab), f"mlapp_sync_model({mq(work)}, {mq(plan_path)});")
    print(out.strip())
    plan_path.unlink(missing_ok=True)
    if rc != 0 or "MLAPP_KIT_SYNC_OK" not in out:
        print("SYNC: FAIL")
        return 1
    code = L.code_from_document((work / L.DOC).read_bytes())
    model = L.model_code_from_mat((work / L.MODEL).read_bytes())
    errors = [f for f in L.compare(code, model) if f.level == "ERROR"]
    for f in errors:
        print(f"{f.level}: {f.where}: {f.message}")
    print("SYNC: OK" if not errors else "SYNC: wrote appModel.mat but copies still differ")
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
