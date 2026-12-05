#!/usr/bin/env python3
"""Pack a folder made by mlapp_unpack.py back into a .mlapp.

  python mlapp_pack.py work/App App.mlapp

Guards (refuses to write unless overridden):
  1. one-sided edit: only document.xml or only appModel.mat changed since unpack
       --allow-doc-only / --allow-model-only to override (experiments, re-sync)
  2. static mismatch: mlapp_check finds the two code copies disagree
       --allow-mismatch to override (experiments only)
  3. an existing output file is copied to <out>.bak-<timestamp> first

Packs exactly the entries recorded at unpack time, in the original order,
DEFLATE-compressed. code.m and the .mlapp-kit.* files are never packed.
Refuses if code.m holds edits that mlapp_sync.py has not applied yet.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mlapp_lib as L  # noqa: E402


def check_sides(work: Path, state: dict, allow_doc_only: bool, allow_model_only: bool) -> list:
    msgs = []
    doc_changed = L.sha256_file(work / L.DOC) != state["sha256"][L.DOC]
    mat_changed = L.sha256_file(work / L.MODEL) != state["sha256"][L.MODEL]
    if doc_changed and not mat_changed and not allow_doc_only:
        raise SystemExit("REFUSED: only document.xml changed. App Designer reads appModel.mat; "
                         "update it too (mlapp_sync_model.m) or pass --allow-doc-only.")
    if mat_changed and not doc_changed and not allow_model_only:
        raise SystemExit("REFUSED: only appModel.mat changed. Pass --allow-model-only if that is intended "
                         "(e.g. a re-sync of an already-correct document.xml).")
    if not doc_changed and not mat_changed:
        msgs.append("note: nothing changed since unpack")
    return msgs


def pack(work: Path, out: Path, entries: list, order: str = "original", compression: int = zipfile.ZIP_DEFLATED) -> None:
    names = [e["name"] for e in entries]
    if order == "sorted":
        names = sorted(names)
    elif order == "reversed":
        names = list(reversed(names))
    tmp = out.with_name(out.name + ".tmp")
    with zipfile.ZipFile(tmp, "w", compression=compression) as zf:
        for name in names:
            src = work / name
            if not src.is_file():
                tmp.unlink(missing_ok=True)
                raise SystemExit(f"missing entry in work folder: {name}")
            zf.write(src, name)
    if out.exists():
        bak = out.with_name(f"{out.name}.bak-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(out, bak)
        print(f"backup: {bak}")
    tmp.replace(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work_dir", type=Path)
    ap.add_argument("out_mlapp", type=Path)
    ap.add_argument("--allow-doc-only", action="store_true")
    ap.add_argument("--allow-model-only", action="store_true")
    ap.add_argument("--allow-mismatch", action="store_true")
    ap.add_argument("--order", choices=["original", "sorted", "reversed"], default="original",
                    help="ZIP entry order (experiments)")
    ap.add_argument("--store", action="store_true", help="no compression (experiments)")
    args = ap.parse_args(argv)

    work = args.work_dir
    state_path = work / L.STATE_FILE
    if not state_path.is_file():
        raise SystemExit(f"no {L.STATE_FILE} in {work}; unpack with mlapp_unpack.py first")
    state = json.loads(state_path.read_text(encoding="utf-8"))

    for m in check_sides(work, state, args.allow_doc_only, args.allow_model_only):
        print(m)

    code = L.code_from_document((work / L.DOC).read_bytes())
    edit = work / L.EDIT_COPY
    if edit.is_file() and edit.read_text(encoding="utf-8").replace("\r\n", "\n") != code:
        raise SystemExit("REFUSED: code.m has edits that are not in the app yet. Run mlapp_sync.py first "
                         "(or delete code.m to discard them).")
    model = L.model_code_from_mat((work / L.MODEL).read_bytes())
    findings = L.compare(code, model, args.out_mlapp.stem)
    errors = [f for f in findings if f.level == "ERROR"]
    for f in findings:
        print(f"{f.level}: {f.where}: {f.message}")
    if errors and not args.allow_mismatch:
        raise SystemExit("REFUSED: the two code copies disagree (see above). Fix them or pass --allow-mismatch.")

    pack(work, args.out_mlapp, state["entries"], args.order,
         zipfile.ZIP_STORED if args.store else zipfile.ZIP_DEFLATED)
    print(f"packed {args.out_mlapp} ({args.out_mlapp.stat().st_size} bytes)")
    print("next: python mlapp_matlab_check.py " + str(args.out_mlapp))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
