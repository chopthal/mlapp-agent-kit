#!/usr/bin/env python3
"""Add the App Designer `*` verdict to every run of run_suite.py.

  python dirty_suite.py <suite root> --matlab <exe>

Writes <root>/dirty.jsonl: scenario, cond, run, star = clean | order | other | nodetail | unknown,
plus the input app's verdict for comparison (an input that already shows `*` for the
declaration order would make every untouched output show it too).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECK = ROOT / "skills" / "mlapp" / "scripts" / "mlapp_dirty_check.py"


def verdict(app: Path, matlab: str) -> tuple[str, str]:
    r = subprocess.run([sys.executable, "-I", str(CHECK), str(app), "--matlab", matlab],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    o = r.stdout + r.stderr
    if r.returncode == 0:
        return "clean", ""
    if r.returncode != 1:
        return "unknown", o[-200:]
    if "CAUSE: only the ORDER" in o:
        return "order", ""
    if "no detail" in o:
        return "nodetail", ""
    diff = [l.strip() for l in o.splitlines() if re.match(r"^  [-+][^-+]", l)]
    return "other", " | ".join(diff[:4])[:300]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--matlab", required=True)
    args = ap.parse_args()
    out = args.root / "dirty.jsonl"
    done = set()
    if out.is_file():
        done = {(j["scenario"], j["cond"], j["run"]) for j in map(json.loads, out.open(encoding="utf-8"))}
    for d in sorted(p for p in args.root.iterdir() if p.is_dir() and re.match(r"S\d-(skill|noskill)-\d+$", p.name)):
        sid, cond, n = d.name.split("-")
        if (sid, cond, int(n)) in done:
            continue
        app = next(iter(sorted(d.glob("*.mlapp"))), None)
        star, detail = verdict(app, args.matlab) if app else ("missing", "")
        row = {"scenario": sid, "cond": cond, "run": int(n), "star": star, "detail": detail}
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(json.dumps(row, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
