"""Shared helpers for the mlapp skill scripts (Python standard library only).

What this module does:
  * read a .mlapp (ZIP) and its entries
  * pull the class code out of matlab/document.xml (one CDATA block)
  * read the `code` struct out of appdesigner/appModel.mat (MAT v5) WITHOUT MATLAB
  * split the class code into the pieces App Designer keeps in appModel.mat
    (editable section, callback bodies, startup body, class name)
  * compare both copies

What it deliberately does NOT do:
  * write appModel.mat. Files rewritten outside MATLAB were rejected by MATLAB
    in practice. Writing goes through MATLAB (see mlapp_sync_model.m).
"""

from __future__ import annotations

import hashlib
import re
import struct
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path

DOC = "matlab/document.xml"
MODEL = "appdesigner/appModel.mat"
STATE_FILE = ".mlapp-kit.json"  # written by unpack, never packed

CALLBACK_MARKER = "% Callbacks that handle component events"
COMPONENT_PROPS_MARKER = "% Properties that correspond to app components"
COMPONENT_INIT_MARKER = "% Component initialization"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


# ---------------------------------------------------------------------------
# document.xml
# ---------------------------------------------------------------------------

_CDATA_RE = re.compile(rb"<!\[CDATA\[(.*?)\]\]>", re.S)


def code_from_document(xml_bytes: bytes) -> str:
    blocks = _CDATA_RE.findall(xml_bytes)
    if len(blocks) != 1:
        raise ValueError(f"expected exactly one CDATA block in {DOC}, found {len(blocks)}")
    text = blocks[0].decode("utf-8")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def replace_document_code(xml_bytes: bytes, new_code: str) -> bytes:
    """Return document.xml bytes with the CDATA body replaced (keeps the XML wrapper)."""
    if "]]>" in new_code:
        raise ValueError("code may not contain ']]>'")
    blocks = list(_CDATA_RE.finditer(xml_bytes))
    if len(blocks) != 1:
        raise ValueError("expected exactly one CDATA block")
    m = blocks[0]
    return xml_bytes[: m.start(1)] + new_code.encode("utf-8") + xml_bytes[m.end(1):]


# ---------------------------------------------------------------------------
# MAT v5 reader (read only)
# ---------------------------------------------------------------------------

MI_INT8, MI_UINT8, MI_INT16, MI_UINT16, MI_INT32, MI_UINT32 = 1, 2, 3, 4, 5, 6
MI_SINGLE, MI_DOUBLE, MI_INT64, MI_UINT64 = 7, 9, 12, 13
MI_MATRIX, MI_COMPRESSED, MI_UTF8, MI_UTF16, MI_UTF32 = 14, 15, 16, 17, 18

MX_CELL, MX_STRUCT, MX_OBJECT, MX_CHAR = 1, 2, 3, 4
MX_OPAQUE = 17  # MCOS objects (e.g. appData) - kept as raw bytes

_NUM_FMT = {
    MI_INT8: "b", MI_UINT8: "B", MI_INT16: "h", MI_UINT16: "H", MI_INT32: "i",
    MI_UINT32: "I", MI_SINGLE: "f", MI_DOUBLE: "d", MI_INT64: "q", MI_UINT64: "Q",
}


@dataclass
class MatNode:
    mx_class: int
    dims: tuple
    name: str = ""
    value: object = None  # str | list[MatNode] | dict[str, list[MatNode]] | list[float] | bytes
    fields: list = field(default_factory=list)  # struct field order


class MatReader:
    def __init__(self, data: bytes):
        if len(data) < 128:
            raise ValueError("not a MAT file (too short)")
        if data[126:128] != b"IM":
            raise ValueError("only little-endian MAT v5 files are supported")
        self.data = data
        self.header_text = data[:116].rstrip(b" \x00").decode("latin-1")
        self.subsys_offset = struct.unpack_from("<Q", data, 116)[0]

    # --- element level -----------------------------------------------------
    @staticmethod
    def _tag(buf: bytes, pos: int):
        first = struct.unpack_from("<I", buf, pos)[0]
        if first >> 16:  # small data element: 4-byte tag + 4-byte data
            mi_type, nbytes = first & 0xFFFF, first >> 16
            return mi_type, nbytes, pos + 4, pos + 8
        mi_type, nbytes = struct.unpack_from("<II", buf, pos)
        end = pos + 8 + nbytes
        if mi_type != MI_COMPRESSED:
            end += (-nbytes) % 8
        return mi_type, nbytes, pos + 8, end

    def variables(self) -> dict:
        out = {}
        pos = 128
        while pos + 8 <= len(self.data):
            mi_type, nbytes, start, end = self._tag(self.data, pos)
            payload = self.data[start:start + nbytes]
            if mi_type == MI_COMPRESSED:
                payload = zlib.decompress(payload)
                t2, n2, s2, _ = self._tag(payload, 0)
                if t2 == MI_MATRIX:
                    node = self._matrix(payload[s2:s2 + n2])
                    out[node.name] = node
            elif mi_type == MI_MATRIX:
                node = self._matrix(payload)
                out[node.name] = node
            pos = end
        return out

    def _elements(self, buf: bytes):
        pos = 0
        while pos + 4 <= len(buf):
            mi_type, nbytes, start, end = self._tag(buf, pos)
            yield mi_type, buf[start:start + nbytes]
            pos = end

    def _numbers(self, mi_type: int, raw: bytes) -> list:
        fmt = _NUM_FMT.get(mi_type)
        if fmt is None:
            return []
        n = len(raw) // struct.calcsize(fmt)
        return list(struct.unpack_from(f"<{n}{fmt}", raw))

    def _matrix(self, buf: bytes) -> MatNode:
        if not buf:
            return MatNode(mx_class=0, dims=(0, 0))
        elems = self._elements(buf)
        _, flags_raw = next(elems)
        mx_class = struct.unpack_from("<I", flags_raw, 0)[0] & 0xFF
        if mx_class == MX_OPAQUE:
            return MatNode(mx_class=mx_class, dims=(), value=bytes(buf))
        dt, dims_raw = next(elems)
        dims = tuple(self._numbers(dt, dims_raw))
        _, name_raw = next(elems)
        node = MatNode(mx_class=mx_class, dims=dims, name=name_raw.decode("latin-1"))
        count = 1
        for d in dims:
            count *= d
        if mx_class == MX_CHAR:
            node.value = self._char(elems, dims)
        elif mx_class == MX_CELL:
            node.value = [self._matrix(raw) for _, raw in (next(elems) for _ in range(count))]
        elif mx_class in (MX_STRUCT, MX_OBJECT):
            if mx_class == MX_OBJECT:
                next(elems)  # class name
            _, flen_raw = next(elems)
            flen = struct.unpack_from("<i", flen_raw, 0)[0]
            _, names_raw = next(elems)
            names = [names_raw[i:i + flen].split(b"\x00", 1)[0].decode("latin-1")
                     for i in range(0, len(names_raw), flen)] if flen else []
            node.fields = names
            records = []
            for _ in range(count):
                rec = {}
                for fname in names:
                    _, raw = next(elems)
                    rec[fname] = self._matrix(raw)
                records.append(rec)
            node.value = records
        else:
            real = next(elems, None)
            node.value = self._numbers(real[0], real[1]) if real else []
        return node

    @staticmethod
    def _char(elems, dims) -> str:
        item = next(elems, None)
        if item is None:
            return ""
        mi_type, raw = item
        if mi_type in (MI_UTF8, MI_UINT8, MI_INT8):
            chars = raw.decode("utf-8")
        elif mi_type in (MI_UINT16, MI_UTF16):
            chars = raw.decode("utf-16-le")
        elif mi_type == MI_UTF32:
            chars = raw.decode("utf-32-le")
        else:
            raise ValueError(f"unsupported char storage type {mi_type}")
        rows = dims[0] if dims else 0
        if rows <= 1:
            return chars
        cols = len(chars) // rows
        # column-major -> rows joined by newline
        return "\n".join("".join(chars[c * rows + r] for c in range(cols)) for r in range(rows))


def as_text(node: MatNode | None) -> str | None:
    if node is None:
        return None
    if node.mx_class == MX_CHAR:
        return node.value
    if node.mx_class == 0:
        return ""
    return None


def as_lines(node: MatNode | None) -> list | None:
    """A cell array of char rows (App Designer stores code this way) -> list[str]."""
    if node is None:
        return None
    if node.mx_class == MX_CELL:
        return [as_text(c) or "" for c in node.value]
    if node.mx_class == MX_CHAR:
        return node.value.split("\n")
    if node.mx_class == 0:
        return []
    return None


@dataclass
class ModelCode:
    class_name: str | None
    editable: list | None
    callbacks: dict  # name -> list[str]
    startup: tuple | None  # (name, lines)
    field_names: list
    top_level: list


def model_code_from_mat(mat_bytes: bytes) -> ModelCode:
    variables = MatReader(mat_bytes).variables()
    code = variables.get("code")
    if code is None or code.mx_class != MX_STRUCT or not code.value:
        raise ValueError("appModel.mat has no 'code' struct")
    rec = code.value[0]
    callbacks = {}
    cb = rec.get("Callbacks")
    if cb is not None and cb.mx_class == MX_STRUCT:
        for item in cb.value:
            callbacks[as_text(item.get("Name"))] = as_lines(item.get("Code"))
    startup = None
    st = rec.get("StartupCallback")
    if st is not None and st.mx_class == MX_STRUCT and st.value:
        startup = (as_text(st.value[0].get("Name")), as_lines(st.value[0].get("Code")))
    return ModelCode(
        class_name=as_text(rec.get("ClassName")),
        editable=as_lines(rec.get("EditableSectionCode")),
        callbacks=callbacks,
        startup=startup,
        field_names=list(code.fields),
        top_level=list(variables.keys()),
    )


# ---------------------------------------------------------------------------
# class code (document.xml) -> pieces
# ---------------------------------------------------------------------------

def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" \t"))


def _is_end(line: str) -> bool:
    s = line.strip()
    return s == "end" or s.startswith("end ") or s.startswith("end%") or s.startswith("end;")


def find_function(lines: list, name: str):
    """Return (header_index, end_index) of `function ... name(` or None."""
    pat = re.compile(r"^\s*function\s+(?:\[[^\]]*\]\s*=\s*|\w+\s*=\s*)?" + re.escape(name) + r"\s*\(")
    for i, line in enumerate(lines):
        if pat.match(line):
            ind = _indent(line)
            for j in range(i + 1, len(lines)):
                if _is_end(lines[j]) and _indent(lines[j]) == ind:
                    return i, j
            return None
    return None


def function_body(lines: list, name: str):
    hit = find_function(lines, name)
    if hit is None:
        return None
    i, j = hit
    return lines[i + 1:j]


def class_name_from_code(code: str) -> str | None:
    m = re.search(r"^\s*classdef\s+(?:\([^)]*\)\s*)?(\w+)", code, re.M)
    return m.group(1) if m else None


def editable_region(lines: list):
    """Lines App Designer treats as user-editable outside callbacks.

    Layout of generated code (all releases seen so far):
        % Properties that correspond to app components
        properties (Access = public) ... end      <- generated
        <editable: user properties / helper methods>
        % Callbacks that handle component events  <- (absent if no callbacks)
        % Component initialization                <- generated
    """
    try:
        p = next(i for i, l in enumerate(lines) if l.strip() == COMPONENT_PROPS_MARKER)
    except StopIteration:
        return None
    ind = None
    start = None
    for i in range(p + 1, len(lines)):
        s = lines[i].strip()
        if ind is None and s.startswith("properties"):
            ind = _indent(lines[i])
            continue
        if ind is not None and _is_end(lines[i]) and _indent(lines[i]) == ind:
            start = i + 1
            break
    if start is None:
        return None
    stop = None
    for marker in (CALLBACK_MARKER, COMPONENT_INIT_MARKER):
        for i in range(start, len(lines)):
            if lines[i].strip() == marker:
                stop = i
                break
        if stop is not None:
            break
    if stop is None:
        return None
    return lines[start:stop]


def _trim_blank(lines) -> list:
    out = list(lines or [])
    while out and not out[0].strip():
        out.pop(0)
    while out and not out[-1].strip():
        out.pop()
    return out


def normalize_block(lines) -> list:
    """Compare-friendly form: strip trailing spaces, drop blank lines at both ends."""
    if lines is None:
        return None
    out = [l.rstrip() for l in lines]
    while out and not out[0]:
        out.pop(0)
    while out and not out[-1]:
        out.pop()
    return out


# ---------------------------------------------------------------------------
# comparison
# ---------------------------------------------------------------------------

@dataclass
class Finding:
    level: str  # "ERROR" | "WARN" | "INFO"
    where: str
    message: str


def compare(code: str, model: ModelCode, stem: str | None = None) -> list:
    findings = []
    lines = code.split("\n")
    doc_class = class_name_from_code(code)
    if model.class_name != doc_class:
        findings.append(Finding("ERROR", "ClassName",
                                f"appModel.mat ClassName={model.class_name!r} but document.xml classdef {doc_class!r}"))
    if stem is not None and doc_class is not None and stem != doc_class:
        findings.append(Finding("ERROR", "file name",
                                f"file name {stem!r} differs from classdef {doc_class!r}"))
    for name, mlines in model.callbacks.items():
        body = function_body(lines, name)
        if body is None:
            findings.append(Finding("ERROR", f"callback {name}",
                                    "present in appModel.mat but no function in document.xml"))
            continue
        if normalize_block(body) != normalize_block(mlines):
            findings.append(Finding("ERROR", f"callback {name}", "body differs between document.xml and appModel.mat"))
        elif _trim_blank(body) != _trim_blank(mlines):
            findings.append(Finding("WARN", f"callback {name}",
                                    "only trailing whitespace differs (effect on App Designer unconfirmed)"))
        if any(l.strip().startswith("function ") for l in (mlines or [])):
            findings.append(Finding("ERROR", f"callback {name}",
                                    "appModel.mat body contains a 'function' line (store the body only)"))
    if model.startup is not None:
        sname, slines = model.startup
        body = function_body(lines, sname or "startupFcn")
        if body is None:
            findings.append(Finding("ERROR", "startup", f"{sname} missing from document.xml"))
        elif normalize_block(body) != normalize_block(slines):
            findings.append(Finding("ERROR", "startup", "startup body differs between document.xml and appModel.mat"))
    region = editable_region(lines)
    if region is None:
        findings.append(Finding("WARN", "editable section", "could not locate editable section in document.xml (layout not recognised)"))
    elif model.editable is not None and normalize_block(region) != normalize_block(model.editable):
        findings.append(Finding("ERROR", "editable section",
                                "user properties/helper methods differ between document.xml and appModel.mat"))
    return findings


def first_difference(a: list, b: list) -> str:
    a, b = normalize_block(a) or [], normalize_block(b) or []
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return f"line {i + 1}: document={x!r} model={y!r}"
    if len(a) != len(b):
        return f"length document={len(a)} model={len(b)}"
    return ""


def saved_release(entries: dict) -> str | None:
    """Release that last saved the app, from metadata (e.g. 'R2023a')."""
    for name in ("metadata/mwcorePropertiesReleaseInfo.xml", "metadata/mwcoreProperties.xml"):
        data = entries.get(name)
        if data:
            m = re.search(rb"<(?:release|matlabRelease)>(R\d{4}[ab])<", data)
            if m:
                return m.group(1).decode()
    return None


def read_mlapp(path: Path) -> dict:
    with zipfile.ZipFile(path) as zf:
        return {i.filename: zf.read(i.filename) for i in zf.infolist() if not i.is_dir()}
