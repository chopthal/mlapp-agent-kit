#!/usr/bin/env python3
"""NEGATIVE TEST ONLY: rewrite appModel.mat WITHOUT MATLAB, the way a naive
tool would, to see whether MATLAB still reads it. Do not use for real edits.

  python raw_mat_rewrite.py <unpacked dir> <mode>

modes
  stale   change the startup body in `code`, re-serialize + recompress that
          variable, leave the 128-byte header untouched (subsystem offset now stale)
  fixed   same edit, but also move the header's subsystem offset to the new position
  same    no content change: re-serialize `code` as-is, recompress, fix offset
"""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "mlapp" / "scripts"))
import mlapp_lib as L  # noqa: E402


def pad8(b: bytes) -> bytes:
    return b + b"\x00" * ((-len(b)) % 8)


def element(mi_type: int, payload: bytes) -> bytes:
    if len(payload) <= 4 and mi_type != L.MI_MATRIX:
        return struct.pack("<HH", mi_type, len(payload)) + payload.ljust(4, b"\x00")
    return struct.pack("<II", mi_type, len(payload)) + pad8(payload)


def matrix(node: L.MatNode, name: str = "") -> bytes:
    if node.mx_class == 0:
        return struct.pack("<II", L.MI_MATRIX, 0)
    flags = element(L.MI_UINT32, struct.pack("<II", node.mx_class, 0))
    dims = element(L.MI_INT32, struct.pack(f"<{len(node.dims)}i", *node.dims))
    nm = element(L.MI_INT8, name.encode("latin-1"))
    body = flags + dims + nm
    if node.mx_class == L.MX_CHAR:
        body += element(L.MI_UINT16, node.value.encode("utf-16-le"))
    elif node.mx_class == L.MX_CELL:
        body += b"".join(matrix(c) for c in node.value)
    elif node.mx_class == L.MX_STRUCT:
        flen = 64 if max((len(f) for f in node.fields), default=0) >= 31 else 32
        body += element(L.MI_INT32, struct.pack("<i", flen))
        body += element(L.MI_INT8, b"".join(f.encode("latin-1").ljust(flen, b"\x00") for f in node.fields))
        for rec in node.value:
            for f in node.fields:
                body += matrix(rec[f])
    else:
        raise SystemExit(f"class {node.mx_class} not handled by this negative-test writer")
    return struct.pack("<II", L.MI_MATRIX, len(body)) + body


def main():
    work, mode = Path(sys.argv[1]), sys.argv[2]
    mat_path = work / L.MODEL
    data = mat_path.read_bytes()
    reader = L.MatReader(data)
    out = bytearray(data[:128])
    pos, new_subsys = 128, None
    while pos + 8 <= len(data):
        t, n, s, e = reader._tag(data, pos)
        chunk = data[pos:e]
        if t == L.MI_COMPRESSED:
            inner = zlib.decompress(data[s:s + n])
            t2, n2, s2, _ = reader._tag(inner, 0)
            node = reader._matrix(inner[s2:s2 + n2]) if t2 == L.MI_MATRIX else None
            if node is not None and node.name == "code":
                if mode in ("stale", "fixed"):
                    st = node.value[0]["StartupCallback"].value[0]["Code"]
                    line = "            fprintf('MLAPP_KIT_MARK=4 (raw MAT writer)\\n');"
                    st.value = [L.MatNode(mx_class=L.MX_CHAR, dims=(1, len(line)), value=line)]
                    st.dims = (1, 1)
                comp = zlib.compress(matrix(node, "code"))
                chunk = struct.pack("<II", L.MI_COMPRESSED, len(comp)) + comp
        if pos == reader.subsys_offset:
            new_subsys = len(out)
        out += chunk
        pos = e
    if mode in ("fixed", "same") and new_subsys is not None:
        struct.pack_into("<Q", out, 116, new_subsys)
    mat_path.write_bytes(bytes(out))
    print(f"{mode}: wrote {mat_path} ({len(data)} -> {len(out)} bytes), subsys offset "
          f"{reader.subsys_offset} -> {struct.unpack_from('<Q', out, 116)[0]} (data now at {new_subsys})")


if __name__ == "__main__":
    main()
