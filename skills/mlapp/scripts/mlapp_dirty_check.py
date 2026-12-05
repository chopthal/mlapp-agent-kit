#!/usr/bin/env python3
"""Would App Designer show `*` (unsaved changes) right after opening this app?

  python mlapp_dirty_check.py App.mlapp [--matlab <exe>] [--assets-dir DIR] [--keep DIR]

Copies the app to a scratch folder (same file name, so the class-name check
still applies), starts MATLAB with its desktop hidden, opens the copy in App
Designer, reads the editor's own dirty flag and closes MATLAB without saving.
Your file is never opened by App Designer.

App Designer (R2022a) regenerates the class code from appModel.mat and compares
it with matlab/document.xml after stripping comments and formatting; any
difference in executable code gives `*`. When `*` is reported, the first
differing lines are printed (full files with --keep).

Exit: 0 clean, 1 `*`, 2 could not decide. A window may flash on screen.
Needs a MATLAB with App Designer (not -batch). Takes about 1-2 minutes.
"""

from __future__ import annotations

import argparse
import difflib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mlapp_lib as L  # noqa: E402
from matlab_runner import SCRIPTS, find_matlab, mq  # noqa: E402


def read_lines(p: Path) -> list[str]:
    return p.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").split("\n")


def regenerated_code(out: Path, probe: bool):
    """(file code, regenerated code) as App Designer hashed them, or None without the probe."""
    file_code = out / "file_code.m"
    if not probe or not file_code.is_file():
        return None
    a = read_lines(file_code)
    others = [p for p in sorted(out.glob("hash_*.m")) if read_lines(p) != a]
    return a, (read_lines(others[-1]) if others else None)


def component_decls(lines: list):
    """Declaration lines of the first `properties (Access = public)` block of stripped code."""
    try:
        i = next(k for k, l in enumerate(lines) if l.strip().startswith("properties (Access = public)"))
        j = next(k for k in range(i + 1, len(lines)) if lines[k].strip() == "end")
    except StopIteration:
        return None, None
    return (i, j), lines[i + 1:j]


def order_only(a: list, b: list) -> bool:
    """True if a and b differ only in the order of component declarations."""
    (ra, da), (rb, db) = component_decls(a), component_decls(b)
    if ra is None or rb is None or ra != rb or da == db or sorted(da) != sorted(db):
        return False
    return a[:ra[0] + 1] + a[ra[1]:] == b[:rb[0] + 1] + b[rb[1]:]


def show_difference(a: list, b: list) -> None:
    diff = list(difflib.unified_diff(a, b, "document.xml (what runs)",
                                     "regenerated from appModel.mat (what the editor expects)", n=1, lineterm=""))
    print("  executable code differs (comments/blank lines/indentation ignored, as App Designer does):")
    for line in diff[:40]:
        print("  " + line)
    if len(diff) > 40:
        print(f"  ... {len(diff) - 40} more diff lines (use --keep)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mlapp", type=Path)
    ap.add_argument("--matlab")
    ap.add_argument("--assets-dir", type=Path, help="folder with the app's icons (default: the app's folder)")
    ap.add_argument("--keep", type=Path, help="save result.txt, file_code.m and regenerated.m here")
    ap.add_argument("--reorder-into", type=Path, metavar="WORK",
                    help="if the only difference is the ORDER of component declarations, rewrite "
                         "WORK/code.m (from mlapp_unpack.py) in App Designer's order; then sync and pack")
    ap.add_argument("--timeout", type=int, default=420)
    args = ap.parse_args(argv)
    app = args.mlapp.resolve()
    if not app.is_file():
        raise SystemExit(f"not found: {app}")
    matlab = find_matlab(args.matlab)
    assets = (args.assets_dir or app.parent).resolve()

    with tempfile.TemporaryDirectory(prefix="mlapp-dirty-", ignore_cleanup_errors=True) as tmp:
        tmp = Path(tmp)
        (tmp / "app").mkdir()
        (tmp / "out").mkdir()
        copy = tmp / "app" / app.name
        shutil.copy2(app, copy)
        stmt = (f"addpath({mq(SCRIPTS)}); mlapp_dirty_check({mq(copy)}, {mq(tmp / 'out')}, "
                f"{mq(assets)}, {max(60, args.timeout - 120)})")
        cmd = [matlab, "-nosplash", "-r", stmt]
        if sys.platform == "win32":
            cmd[1:1] = ["-wait"]
        proc = subprocess.Popen(cmd, cwd=tmp, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            proc.wait(timeout=args.timeout)
        except subprocess.TimeoutExpired:
            print("NOTE: MATLAB did not exit in time; stopping it")
            if sys.platform == "win32":  # the launcher starts MATLAB as a child: stop the whole tree
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
            else:
                proc.kill()
            proc.wait()
        res = tmp / "out" / "result.txt"
        text = res.read_text(encoding="utf-8", errors="replace") if res.is_file() else ""
        vals = dict(l.split("=", 1) for l in text.splitlines() if "=" in l)
        codes = regenerated_code(tmp / "out", vals.get("PROBE", "").strip() == "1")
        if args.keep:
            args.keep.mkdir(parents=True, exist_ok=True)
            for f in ("result.txt", "file_code.m"):
                if (tmp / "out" / f).is_file():
                    shutil.copy2(tmp / "out" / f, args.keep / f)
            if codes and codes[1]:
                (args.keep / "regenerated.m").write_text("\n".join(codes[1]), encoding="utf-8")
    if "MLAPP_KIT_DIRTY" not in vals:
        print("DIRTY CHECK: UNKNOWN (" + vals.get("MLAPP_KIT_DIRTY_ERROR", "no result from MATLAB") + ")")
        return 2
    dirty = vals["MLAPP_KIT_DIRTY"].strip() == "1"
    print(f"MATLAB {vals.get('MATLAB_RELEASE', '?')}")
    rc = 1 if dirty else 0
    if dirty:
        if codes is None:
            print("  (no detail: the hash probe is not available in this release)")
        elif codes[1] is None:
            print("  (no detail: App Designer hashed no code that differs from the file;"
                  " the `*` comes from something other than the code)")
        else:
            show_difference(*codes)
            if order_only(*codes):
                print("  CAUSE: only the ORDER of the component declarations differs (this release "
                      "orders them differently from the one that saved the app). Fix: --reorder-into WORK.")
                if args.reorder_into:
                    rc = reorder(args.reorder_into, component_decls(codes[1])[1])
    print("DIRTY CHECK: " + ("`*` (App Designer sees unsaved changes)" if dirty else "CLEAN (no `*`)"))
    return rc


def reorder(work: Path, wanted: list) -> int:
    edit = work / L.EDIT_COPY
    if not edit.is_file():
        print(f"  cannot reorder: {edit} not found (run mlapp_unpack.py first)")
        return 1
    code = edit.read_text(encoding="utf-8").replace("\r\n", "\n")
    try:
        new, moved = L.reorder_component_properties(code, wanted)
    except ValueError as exc:
        print(f"  cannot reorder: {exc}")
        return 1
    edit.write_text(new, encoding="utf-8", newline="\n")
    print(f"  REORDERED: {moved} declaration lines moved in {edit}. Next: mlapp_sync.py, mlapp_pack.py, "
          "then run this check again.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
