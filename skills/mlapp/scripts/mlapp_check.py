#!/usr/bin/env python3
"""Check that the two code copies inside a .mlapp agree. No MATLAB needed.

  python mlapp_check.py App.mlapp            # a packed app
  python mlapp_check.py work/App             # an unpacked folder
  python mlapp_check.py App.mlapp --list     # also list callbacks found

Compares matlab/document.xml (the class code) with the `code` struct in
appdesigner/appModel.mat: class name, every callback body, the startup body
and the editable section (user properties + helper methods).

Exit code: 0 = consistent, 1 = mismatch found, 2 = could not read.
This is a static check. It does not prove MATLAB can load the file; use
mlapp_matlab_check.py for that.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mlapp_lib as L  # noqa: E402


def load_parts(target: Path):
    if target.is_dir():
        doc = (target / L.DOC).read_bytes()
        mat = (target / L.MODEL).read_bytes()
        stem = None
        rel = None
        meta = {n: (target / n).read_bytes() for n in ("metadata/mwcorePropertiesReleaseInfo.xml",
                                                       "metadata/mwcoreProperties.xml") if (target / n).is_file()}
        rel = L.saved_release(meta)
        state = target / L.STATE_FILE
        if state.is_file():
            import json
            stem = json.loads(state.read_text(encoding="utf-8")).get("source_stem")
        return doc, mat, stem, rel
    entries = L.read_mlapp(target)
    return entries[L.DOC], entries[L.MODEL], target.stem, L.saved_release(entries)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", type=Path)
    ap.add_argument("--list", action="store_true", help="list callbacks found in appModel.mat")
    args = ap.parse_args(argv)
    try:
        doc, mat, stem, rel = load_parts(args.target)
        code = L.code_from_document(doc)
        model = L.model_code_from_mat(mat)
    except Exception as exc:  # noqa: BLE001
        print(f"CANNOT READ: {exc}")
        return 2

    print(f"saved by: {rel or 'unknown'} (edit only with this release or newer)")
    if args.list:
        print(f"ClassName: {model.class_name}")
        print(f"code fields: {', '.join(model.field_names)}")
        for name, body in model.callbacks.items():
            print(f"  callback {name} ({len(body or [])} lines)")
        if model.startup:
            print(f"  startup {model.startup[0]} ({len(model.startup[1] or [])} lines)")

    findings = L.compare(code, model, stem)
    lines = code.split("\n")
    for f in findings:
        extra = ""
        if f.where.startswith("callback ") and f.level == "ERROR" and "differs" in f.message:
            name = f.where.split(" ", 1)[1]
            extra = " | " + L.first_difference(L.function_body(lines, name), model.callbacks[name])
        elif f.where == "startup" and f.level == "ERROR" and "differs" in f.message:
            extra = " | " + L.first_difference(L.function_body(lines, model.startup[0]), model.startup[1])
        elif f.where == "editable section" and f.level == "ERROR" and "differs" in f.message:
            extra = " | " + L.first_difference(L.editable_region(lines, L.model_function_names(model)), model.editable)
        print(f"{f.level}: {f.where}: {f.message}{extra}")
    errors = [f for f in findings if f.level == "ERROR"]
    if errors:
        print(f"MISMATCH ({len(errors)} error(s))")
        return 1
    print(f"OK: document.xml and appModel.mat agree ({len(model.callbacks)} callbacks"
          f"{', startup' if model.startup else ''}, editable section)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
