#!/usr/bin/env python3
"""Download the public sample apps used by the tests (pinned commits, SHA-256 checked).

  python tests/fetch_samples.py        -> tests/_samples/*.mlapp (gitignored)
"""

from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

DEST = Path(__file__).resolve().parent / "_samples"
SAMPLES = {
    "calculator.mlapp": ("https://raw.githubusercontent.com/erkandem/mlAppKit/"
                         "02a80a591646523899f15ed70e48dda7341db28c/firstplugin/calculator.mlapp",
                         "73fcb785eaceaf6fbd13d5943c3289de19c733647bb6ed4d71f40320ad6566b6"),
    "redbutton.mlapp": ("https://raw.githubusercontent.com/erkandem/mlAppKit/"
                        "02a80a591646523899f15ed70e48dda7341db28c/firstplugin/redbutton.mlapp",
                        "739273088f762200d07601c90acd9c0b8370dee56430416a0ed87b4267a7713d"),
    "CaTx.mlapp": ("https://raw.githubusercontent.com/dotTHzTAG/CaTx/"
                   "8125e7ddb5956a43f27d9bc64ab292d8ec80fdbd/CaTx.mlapp",
                   "f2a658828401ad4df2d9da4538ba3c20bd0e2bdffa1fc0494ae3c05d755a8bc2"),
}


def fetch() -> Path:
    DEST.mkdir(exist_ok=True)
    for name, (url, sha) in SAMPLES.items():
        path = DEST / name
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == sha:
            continue
        data = urllib.request.urlopen(url, timeout=60).read()
        got = hashlib.sha256(data).hexdigest()
        if got != sha:
            raise SystemExit(f"{name}: SHA-256 mismatch ({got})")
        path.write_bytes(data)
        print(f"fetched {name}")
    return DEST


if __name__ == "__main__":
    fetch()
    sys.exit(0)
