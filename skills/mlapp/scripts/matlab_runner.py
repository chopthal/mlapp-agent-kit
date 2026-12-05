"""Find and run MATLAB in batch mode for the mlapp skill scripts."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent


def find_matlab(explicit: str | None = None) -> str:
    for cand in (explicit, os.environ.get("MLAPP_KIT_MATLAB"), shutil.which("matlab")):
        if cand:
            return cand
    raise SystemExit("MATLAB not found. Pass --matlab <path to matlab executable> "
                     "or set MLAPP_KIT_MATLAB. (Reading and checking work without MATLAB; "
                     "writing appModel.mat does not.)")


def mq(path) -> str:
    """Quote a path as a MATLAB char literal."""
    return "'" + str(Path(path).resolve()).replace("\\", "/").replace("'", "''") + "'"


def run_batch(matlab: str, statement: str, timeout: int = 600) -> tuple[int, str]:
    cmd = [matlab, "-batch", f"addpath({mq(SCRIPTS)}); {statement}"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    out = (r.stdout or "") + (r.stderr or "")
    # MATLAB's JVM prints shutdown stack traces in -batch mode on some setups; drop them
    keep = [l for l in out.splitlines()
            if not l.lstrip().startswith(("at com.", "at sun.", "at java.", "java.", "Caused by", "com.mathworks"))
            and not (l.strip().startswith("...") and l.strip().endswith("more"))]
    return r.returncode, "\n".join(keep)
