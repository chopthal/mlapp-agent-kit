#!/usr/bin/env python3
"""Ask MATLAB whether a packed .mlapp can be read (needs MATLAB).

  python mlapp_matlab_check.py App.mlapp [--matlab "C:/Program Files/MATLAB/R2022a/bin/matlab.exe"]

Runs mlapp_load_check.m in `matlab -batch`. Exit 0 only if MATLAB printed
MLAPP_KIT_LOAD_OK. Takes several seconds (MATLAB start-up).
Passing this check does NOT prove App Designer opens the app without `*`;
that still needs a person to look.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from matlab_runner import find_matlab, mq, run_batch  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mlapp", type=Path)
    ap.add_argument("--matlab")
    ap.add_argument("--assets-dir", type=Path,
                    help="folder with the app's icons/images (default: the .mlapp's folder)")
    args = ap.parse_args(argv)
    if not args.mlapp.is_file():
        raise SystemExit(f"not found: {args.mlapp}")
    assets = args.assets_dir or args.mlapp.resolve().parent
    code, out = run_batch(find_matlab(args.matlab), f"mlapp_load_check({mq(args.mlapp)}, {mq(assets)});")
    print(out.strip())
    if code == 0 and "MLAPP_KIT_LOAD_OK" in out:
        print("MATLAB LOAD: PASS")
        return 0
    print("MATLAB LOAD: FAIL")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
