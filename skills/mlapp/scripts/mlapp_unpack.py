#!/usr/bin/env python3
"""Unpack a .mlapp into a folder for reading or editing.

  python mlapp_unpack.py App.mlapp work/App

Writes:
  work/App/...                 every ZIP entry, unchanged
  work/App/.mlapp-kit.json     entry order + hashes of both code copies (used by mlapp_pack.py)
  work/App/code.m              the class code as plain text: read it, and edit THIS file
  work/App/.mlapp-kit.orig.m   untouched copy of the code (baseline for the guards)

Reading only? `code.m` is all you need. Editing? change code.m, then
mlapp_sync.py (writes document.xml and, through MATLAB, appModel.mat), then mlapp_pack.py.
Nothing here is packed except the original ZIP entries.
"""

from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mlapp_lib as L  # noqa: E402

READ_COPY = "code.m"


def unpack(src: Path, out: Path, force: bool = False) -> dict:
    if out.exists() and any(out.iterdir()):
        if not force:
            raise SystemExit(f"{out} is not empty. Use another folder or --force.")
    out.mkdir(parents=True, exist_ok=True)
    entries = []
    with zipfile.ZipFile(src) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename
            if name.startswith("/") or ".." in Path(name).parts:
                raise SystemExit(f"refusing suspicious entry name: {name}")
            data = zf.read(name)
            dest = out / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            entries.append({"name": name, "compress_type": info.compress_type})
    names = [e["name"] for e in entries]
    for required in (L.DOC, L.MODEL):
        if required not in names:
            raise SystemExit(f"{src} has no {required}; not an App Designer .mlapp?")
    code = L.code_from_document((out / L.DOC).read_bytes())
    (out / READ_COPY).write_text(code, encoding="utf-8", newline="\n")
    (out / L.BASELINE_CODE).write_text(code, encoding="utf-8", newline="\n")
    state = {
        "source": str(src.resolve()),
        "source_stem": src.stem,
        "source_sha256": L.sha256_file(src),
        "entries": entries,
        "sha256": {L.DOC: L.sha256_file(out / L.DOC), L.MODEL: L.sha256_file(out / L.MODEL)},
        "code_sha256": L.sha256_bytes(code.encode("utf-8")),
        "never_pack": [L.STATE_FILE, READ_COPY, L.BASELINE_CODE],
    }
    (out / L.STATE_FILE).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    return state


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mlapp", type=Path)
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--force", action="store_true", help="allow a non-empty output folder")
    args = ap.parse_args(argv)
    state = unpack(args.mlapp, args.out_dir, args.force)
    print(f"unpacked {args.mlapp.name}: {len(state['entries'])} entries -> {args.out_dir}")
    print(f"read the code in {args.out_dir / READ_COPY}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
