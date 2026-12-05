#!/usr/bin/env python3
"""Apply your edit to BOTH code copies: document.xml and (through MATLAB) appModel.mat.

  python mlapp_sync.py work/App [--matlab <matlab exe>] [--dry-run]

Edit work/App/code.m (made by mlapp_unpack.py), then run this. It
  1. checks the edit only touches code App Designer lets you edit:
     callback bodies, the startup body, the editable section
     (user properties and helper methods). Generated code (component
     properties, createComponents, constructor, callback signatures) must not change.
  2. builds a plan and has MATLAB (mlapp_sync_model.m) load appModel.mat,
     set ClassName / EditableSectionCode / callback and startup bodies,
     save -struct, and read it back
  3. only then writes code.m into matlab/document.xml (CDATA), keeping its line endings
  4. re-runs the static comparison

If code.m is unchanged it uses matlab/document.xml as the source instead
(useful to repair an app whose two copies drifted apart).

It cannot add, rename or delete callbacks or components: those are wired in
the component model as well. Do that in App Designer, then edit bodies here.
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


def read_text(p: Path) -> str:
    return p.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")


def choose_source(work: Path) -> tuple[str, str]:
    """Return (code, origin). Refuse if code.m and document.xml were both edited differently."""
    doc_code = L.code_from_document((work / L.DOC).read_bytes())
    edit = work / L.EDIT_COPY
    if not edit.is_file():
        return doc_code, "document.xml"
    edit_code = read_text(edit)
    if edit_code == doc_code:
        return doc_code, "document.xml"
    base = work / L.BASELINE_CODE
    base_code = read_text(base) if base.is_file() else None
    if edit_code == base_code:  # code.m untouched, document.xml edited directly
        return doc_code, "document.xml"
    if base_code is not None and doc_code != base_code:
        raise SystemExit("REFUSED: both code.m and matlab/document.xml were edited and they differ. "
                         "Keep one: put the final code in code.m (or delete code.m to use document.xml).")
    return edit_code, "code.m"


def check_generated(work: Path, code: str, fn_names) -> None:
    base = work / L.BASELINE_CODE
    if not base.is_file():
        print("WARN: no baseline (.mlapp-kit.orig.m); generated-code guard skipped")
        return
    old = dict(L.generated_parts(read_text(base).split("\n"), fn_names))
    new = dict(L.generated_parts(code.split("\n"), fn_names))
    changed = [k for k in old if [l.rstrip() for l in old[k]] != [l.rstrip() for l in new.get(k, [])]]
    changed += [k for k in new if k not in old]
    if "component properties" in changed and L.same_lines_reordered(old["component properties"],
                                                                      new.get("component properties", [])):
        # Only the order of the component-handle declarations changed. Class property order
        # does not affect behavior, and appModel.mat does not store it: App Designer derives it
        # from the component tree. Allowed so a release-order mismatch (`*`) can be fixed.
        changed.remove("component properties")
        print("NOTE: component property declarations were only reordered (allowed)")
    if changed:
        raise SystemExit("REFUSED: generated code changed (" + "; ".join(changed) + "). App Designer rebuilds it "
                         "from the component model, so the change would show `*` or be lost. Make UI, "
                         "component and callback-name changes in App Designer; edit only bodies, "
                         "user properties and helper methods here.")


def build_plan(code: str, model: L.ModelCode) -> dict:
    lines = code.split("\n")
    fn_names = L.model_function_names(model)
    plan = {"ClassName": L.class_name_from_code(code), "Callbacks": {}}
    region = L.editable_region(lines, fn_names)
    if region is None:
        raise SystemExit("cannot locate the editable section; refusing to guess")
    # stored without surrounding blank lines; trailing spaces are KEPT: App Designer's
    # load-time comparison counts them, so dropping them in one copy gives `*` (measured)
    plan["EditableSectionCode"] = L._trim_blank(region)
    if model.startup is not None:
        body = L.function_body(lines, model.startup[0])
        if body is None:
            raise SystemExit(f"{model.startup[0]} not found in the code")
        plan["Startup"] = body
    for name in model.callbacks:
        body = L.function_body(lines, name)
        if body is None:
            raise SystemExit(f"callback {name} is in appModel.mat but not in the code "
                             "(renamed or deleted?) - do that in App Designer")
        if L.first_code_line(body).startswith("function "):
            raise SystemExit(f"callback {name}: body starts with a 'function' line")
        plan["Callbacks"][name] = body
    for b in L.callback_blocks(lines, fn_names):
        for _, n in L.method_level_functions(lines, b):
            if n not in fn_names:
                raise SystemExit(f"REFUSED: function {n} sits in the callbacks block but App Designer does not "
                                 "know it as a callback; it would be dropped on the next save. Put helper "
                                 "functions in the editable section (a separate methods block), or add the "
                                 "callback in App Designer.")
    return plan


def write_document(work: Path, code: str) -> None:
    p = work / L.DOC
    xml = p.read_bytes()
    m = L._CDATA_RE.search(xml)
    eol = "\r\n" if m and b"\r\n" in m.group(1) else "\n"
    p.write_bytes(L.replace_document_code(xml, code.replace("\n", eol)))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work_dir", type=Path)
    ap.add_argument("--matlab")
    ap.add_argument("--dry-run", action="store_true", help="run the checks and write the plan only")
    ap.add_argument("--assets-dir", type=Path,
                    help="folder with the app's icons/images (default: folder of the unpacked .mlapp)")
    args = ap.parse_args(argv)
    work = args.work_dir
    if not (work / L.DOC).is_file():
        raise SystemExit(f"{work} is not a folder made by mlapp_unpack.py")

    code, origin = choose_source(work)
    model = L.model_code_from_mat((work / L.MODEL).read_bytes())
    plan = build_plan(code, model)
    check_generated(work, code, L.model_function_names(model))
    print(f"source: {origin}; plan: {len(plan['Callbacks'])} callbacks"
          f"{', startup' if 'Startup' in plan else ''}, editable section {len(plan['EditableSectionCode'])} lines")
    if args.dry_run:
        (work / PLAN).write_text(json.dumps(plan, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"dry run: plan written to {work / PLAN}; nothing else changed")
        return 0

    matlab = find_matlab(args.matlab)
    plan_path = work / PLAN
    plan_path.write_text(json.dumps(plan, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    assets = args.assets_dir
    if assets is None:
        state = work / L.STATE_FILE
        src = json.loads(state.read_text(encoding="utf-8")).get("source") if state.is_file() else None
        assets = Path(src).parent if src else work
    rc, out = run_batch(matlab, f"mlapp_sync_model({mq(work)}, {mq(plan_path)}, {mq(assets)});")
    plan_path.unlink(missing_ok=True)
    print(out.strip())
    saved = L.saved_release({n: (work / n).read_bytes() for n in
                             ("metadata/mwcorePropertiesReleaseInfo.xml", "metadata/mwcoreProperties.xml")
                             if (work / n).is_file()})
    running = next((l.split("=", 1)[1].strip() for l in out.splitlines() if l.startswith("MATLAB_RELEASE=")), None)
    if saved and running and running < saved:
        print(f"NOTE: the app was saved by {saved}, this MATLAB is {running}. It loaded without warnings, "
              "but prefer the same or a newer release; ask a person to check the app in App Designer.")
    if rc != 0 or "MLAPP_KIT_SYNC_OK" not in out:
        print("SYNC: FAIL (nothing changed)")
        return 1
    # document.xml only after MATLAB succeeded, so a failure never leaves one side edited
    if origin == "code.m":
        write_document(work, code)
        print("document.xml: updated from code.m")
    model = L.model_code_from_mat((work / L.MODEL).read_bytes())
    final = L.code_from_document((work / L.DOC).read_bytes())
    (work / L.EDIT_COPY).write_text(final, encoding="utf-8", newline="\n")
    errors = [f for f in L.compare(final, model) if f.level == "ERROR"]
    for f in errors:
        print(f"{f.level}: {f.where}: {f.message}")
    print("SYNC: OK" if not errors else "SYNC: wrote appModel.mat but the copies still differ")
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
