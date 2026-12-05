#!/usr/bin/env python3
"""Round-trip test over a folder of .mlapp files (copies only).

  python roundtrip.py <folder with .mlapp copies> <scratch folder> --matlab <exe>

For each app: unpack -> add one line to code.m (first callback body, else the
editable section) -> mlapp_sync.py -> mlapp_pack.py -> mlapp_check.py ->
mlapp_matlab_check.py. Prints one anonymous row per app (index, saved release,
stage results) and a summary. App names are not printed, so the output can be
shared even when the apps are private.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SC = ROOT / "skills" / "mlapp" / "scripts"
sys.path.insert(0, str(SC))
import mlapp_lib as L  # noqa: E402

PROBE = "% mlapp-kit round-trip probe"


def run(*args) -> tuple[int, str]:
    r = subprocess.run([sys.executable, "-I", *map(str, args)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def add_probe(work: Path) -> str:
    code_path = work / L.EDIT_COPY
    lines = code_path.read_text(encoding="utf-8").split("\n")
    model = L.model_code_from_mat((work / L.MODEL).read_bytes())
    target = "editable"
    hit = None
    for name in model.callbacks:
        hit = L.find_function(lines, name)
        if hit:
            target = "callback"
            break
    if hit:
        i = hit[0]
        ind = " " * (len(lines[i]) - len(lines[i].lstrip()) + 4)
        lines.insert(i + 1, ind + PROBE)
    else:
        props = [b for b in L.class_blocks(lines) if b[2] == "properties"]
        j = props[0][1] + 1
        ind = " " * (len(lines[props[0][0]]) - len(lines[props[0][0]].lstrip()))
        lines[j:j] = ["", ind + PROBE]
    code_path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return target


def dirty(app: Path, assets: Path, matlab: str) -> str:
    """clean | star:order | star:other | star:nodetail | unknown"""
    rc, o = run(SC / "mlapp_dirty_check.py", app, "--matlab", matlab, "--assets-dir", assets)
    if rc == 0:
        return "clean"
    if rc != 1:
        return "unknown"
    if "CAUSE: only the ORDER" in o:
        return "star:order"
    return "star:nodetail" if "no detail" in o else "star:other"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("scratch", type=Path)
    ap.add_argument("--matlab", required=True)
    ap.add_argument("--dirty", action="store_true",
                    help="also run mlapp_dirty_check.py (App Designer `*`) before and after the edit")
    args = ap.parse_args()
    rows = []
    for k, app in enumerate(sorted(args.src.glob("*.mlapp")), 1):
        work = args.scratch / f"app{k:03d}"
        out = args.scratch / f"out{k:03d}" / app.name
        out.parent.mkdir(parents=True, exist_ok=True)
        row = {"id": f"app{k:03d}"}
        if args.dirty:
            row["star_before"] = dirty(app, app.parent, args.matlab)
        rc, o = run(SC / "mlapp_unpack.py", app, work, "--force")
        row["release"] = L.saved_release(L.read_mlapp(app)) or "?"
        row["target"] = add_probe(work)
        rc, o = run(SC / "mlapp_sync.py", work, "--matlab", args.matlab)
        row["sync"] = "OK" if rc == 0 else ("REFUSED-old-MATLAB" if "load warning" in o else "FAIL")
        if rc != 0:
            row["detail"] = next((l for l in o.splitlines() if "REFUSED" in l or "rror" in l), "")[:120]
            rows.append(row)
            print(row, flush=True)
            continue
        rc, o = run(SC / "mlapp_pack.py", work, out)
        row["pack"] = "OK" if rc == 0 else "FAIL"
        rc, o = run(SC / "mlapp_check.py", out)
        row["check"] = "OK" if rc == 0 else "FAIL"
        row["probe_in_both"] = "yes" if o and rc == 0 and PROBE in L.code_from_document(L.read_mlapp(out)[L.DOC]) else "no"
        rc, o = run(SC / "mlapp_matlab_check.py", out, "--matlab", args.matlab, "--assets-dir", app.parent)
        row["notes"] = o.count("NOTE (harmless")
        row["load"] = "PASS" if rc == 0 else "FAIL"
        if args.dirty:
            row["star_after"] = dirty(out, app.parent, args.matlab)
            row["new_star"] = "yes" if row["star_before"] == "clean" and row["star_after"] != "clean" else "no"
        rows.append(row)
        print(row, flush=True)
    print("SUMMARY")
    for key in ("release", "target", "sync", "pack", "check", "probe_in_both", "load",
                "star_before", "star_after", "new_star"):
        print(f"  {key}: {dict(Counter(r.get(key, '-') for r in rows))}")


if __name__ == "__main__":
    main()
