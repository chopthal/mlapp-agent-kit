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
BASELINE_CODE = ".mlapp-kit.orig.m"  # code as unpacked, never packed
EDIT_COPY = "code.m"  # the file people and agents edit, never packed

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
        if mx_class == MX_OPAQUE:  # flags, name, "MCOS", class name, data
            _, name_raw = next(elems)
            return MatNode(mx_class=mx_class, dims=(), name=name_raw.decode("latin-1"), value=bytes(buf))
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


def model_function_names(model) -> set:
    names = set(model.callbacks)
    if model.startup and model.startup[0]:
        names.add(model.startup[0])
    return names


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


_BLOCK_KW = ("properties", "methods", "events", "enumeration")
_FUNC_NAME = re.compile(r"^\s*function\s+(?:\[[^\]]*\]\s*=\s*|\w+\s*=\s*)?(\w+)\s*(?:\(|$)")


def class_blocks(lines: list) -> list:
    """Top-level properties/methods blocks of the classdef: list of (start, end, keyword)."""
    try:
        c = next(i for i, l in enumerate(lines) if l.lstrip().startswith("classdef"))
    except StopIteration:
        return []
    member_ind = None
    blocks = []
    i = c + 1
    while i < len(lines):
        s = lines[i].strip()
        kw = s.split("(", 1)[0].split()[0] if s else ""
        if kw in _BLOCK_KW and (member_ind is None or _indent(lines[i]) == member_ind):
            member_ind = _indent(lines[i])
            j = next((k for k in range(i + 1, len(lines))
                      if _is_end(lines[k]) and _indent(lines[k]) == member_ind), None)
            if j is None:
                break
            blocks.append((i, j, kw))
            i = j + 1
            continue
        i += 1
    return blocks


def editable_region(lines: list, callback_names=()):
    """Lines App Designer treats as user-editable outside callbacks.

    Generated layout (seen in R2019a-R2023a files):
        properties (Access = public) ... end       <- component handles (generated)
        <editable: user properties / helper methods>
        methods ... startupFcn / callbacks ... end  <- callbacks (bodies only in the model)
        methods ... createComponents ... end        <- generated
        methods (Access = public) ... constructor   <- generated
    Found by code structure, not by the marker comments (some files lack them).
    """
    blocks = class_blocks(lines)
    if not blocks:
        return None
    cls = class_name_from_code("\n".join(lines))
    generated_fns = {"createComponents", "startupFcn", "delete", cls, *callback_names}
    props = [b for b in blocks if b[2] == "properties"]
    if not props:
        return None
    start = props[0][1] + 1  # after the component-handle properties block
    stop = None
    for b in blocks:
        if b[0] < start or b[2] != "methods":
            continue
        names = {m.group(1) for l in lines[b[0]:b[1]] if (m := _FUNC_NAME.match(l))
                 and _indent(l) > _indent(lines[b[0]])}
        if names & generated_fns:
            stop = b[0]
            break
    if stop is None:
        return None
    markers = {CALLBACK_MARKER, COMPONENT_INIT_MARKER, "% App creation and deletion"}
    while stop > start and (not lines[stop - 1].strip() or lines[stop - 1].strip() in markers):
        stop -= 1
    return lines[start:stop]


def method_level_functions(lines: list, block) -> list:
    """(line index, name) of functions directly inside a methods block (not nested ones)."""
    start, end, _ = block
    out = []
    level = None
    for i in range(start + 1, end):
        m = _FUNC_NAME.match(lines[i])
        if m:
            if level is None:
                level = _indent(lines[i])
            if _indent(lines[i]) == level:
                out.append((i, m.group(1)))
    return out


def callback_blocks(lines: list, fn_names) -> list:
    return [b for b in class_blocks(lines) if b[2] == "methods"
            and {n for _, n in method_level_functions(lines, b)} & set(fn_names)]


def generated_parts(lines: list, fn_names) -> list:
    """Code App Designer regenerates from the component model. Editing it by hand
    cannot be reflected in appModel.mat, so it must stay byte-for-byte the same:
    the component-handle properties block, createComponents, constructor/delete,
    and the function header lines of callbacks."""
    blocks = class_blocks(lines)
    parts = []
    props = [b for b in blocks if b[2] == "properties"]
    if props:
        parts.append(("component properties", lines[props[0][0]:props[0][1] + 1]))
    cls = class_name_from_code("\n".join(lines))
    for b in blocks:
        if b[2] != "methods":
            continue
        names = {n for _, n in method_level_functions(lines, b)}
        if names & {"createComponents", cls, "delete"}:
            parts.append((f"generated methods ({', '.join(sorted(names))})", lines[b[0]:b[1] + 1]))
    for b in callback_blocks(lines, fn_names):
        parts.append(("callback signatures", [lines[i] for i, _ in method_level_functions(lines, b)]))
    return parts


def same_lines_reordered(old: list, new: list) -> bool:
    """True if a block keeps its first/last line and only the order of the lines between changed."""
    o = [l.rstrip() for l in old]
    n = [l.rstrip() for l in new]
    return (len(o) == len(n) >= 2 and o[0] == n[0] and o[-1] == n[-1] and o != n
            and sorted(o[1:-1]) == sorted(n[1:-1]))


def reorder_component_properties(code: str, wanted: list) -> tuple:
    """Reorder the component-handle declarations in `code` to follow `wanted`
    (declaration lines as App Designer regenerates them; whitespace is ignored when
    matching). Returns (new_code, moved). Raises ValueError if the sets differ."""
    lines = code.split("\n")
    props = [b for b in class_blocks(lines) if b[2] == "properties"]
    if not props:
        raise ValueError("no properties block found")
    s, e, _ = props[0]
    body = lines[s + 1:e]
    key = lambda l: " ".join(l.split())  # noqa: E731
    decl = [l for l in body if l.strip() and not l.strip().startswith("%")]
    if len(decl) != len(body):
        raise ValueError("the component properties block has comments or blank lines; reorder by hand")
    want = [key(w) for w in wanted if w.strip()]
    if sorted(key(l) for l in decl) != sorted(want):
        raise ValueError("regenerated declarations are not a reordering of the file's declarations")
    by_key = {key(l): l for l in decl}
    new_body = [by_key[k] for k in want]
    moved = sum(a != b for a, b in zip(body, new_body))
    return "\n".join(lines[:s + 1] + new_body + lines[e:]), moved


def first_code_line(lines) -> str:
    """First non-blank line, stripped. A body must not START with a function line
    (nested functions further down are legal MATLAB)."""
    for l in lines or []:
        if l.strip():
            return l.strip()
    return ""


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


def classify(doc_lines, model_lines) -> str:
    """'same' | 'whitespace' | 'trailing' | 'code'.

    App Designer (R2022a) compares the two copies after removing comments, blank
    lines and indentation, but NOT trailing spaces (measured with the hash probe of
    mlapp_dirty_check). So: blank-line/indentation-only differences are harmless
    ('whitespace'); trailing-space differences show `*` ('trailing')."""
    if list(doc_lines or []) == list(model_lines or []):
        return "same"
    def squeeze(x, tail):
        return [(l.strip() if tail else l.lstrip()) for l in (x or []) if l.strip()]
    if squeeze(doc_lines, False) == squeeze(model_lines, False):
        return "whitespace"
    return "trailing" if squeeze(doc_lines, True) == squeeze(model_lines, True) else "code"


def _add(findings, where, kind, what):
    if kind == "code":
        findings.append(Finding("ERROR", where, f"{what} differs between document.xml and appModel.mat"))
    elif kind == "trailing":
        findings.append(Finding("ERROR", where, f"{what}: only trailing spaces differ, but App Designer counts "
                                                "them and shows `*` (mlapp_sync.py aligns them)"))
    elif kind == "whitespace":
        findings.append(Finding("WARN", where, f"{what}: only blank lines or indentation differ "
                                               "(App Designer ignores these; mlapp_sync.py aligns them)"))


def compare(code: str, model: ModelCode, stem: str | None = None) -> list:
    findings = []
    lines = code.split("\n")
    doc_class = class_name_from_code(code)
    if model.class_name != doc_class:
        # R2022a App Designer generates the class name from the file name, so this alone did not
        # give `*` (measured); still worth aligning (mlapp_sync.py writes ClassName from classdef)
        findings.append(Finding("WARN", "ClassName",
                                f"appModel.mat ClassName={model.class_name!r} but document.xml classdef "
                                f"{doc_class!r} (App Designer uses the file name; mlapp_sync.py aligns it)"))
    if stem is not None and doc_class is not None and stem != doc_class:
        findings.append(Finding("ERROR", "file name",
                                f"file name {stem!r} differs from classdef {doc_class!r}"))
    for name, mlines in model.callbacks.items():
        body = function_body(lines, name)
        if body is None:
            findings.append(Finding("ERROR", f"callback {name}",
                                    "present in appModel.mat but no function in document.xml"))
            continue
        _add(findings, f"callback {name}", classify(body, mlines), "body")
        if first_code_line(mlines).startswith("function "):
            findings.append(Finding("ERROR", f"callback {name}",
                                    "appModel.mat body starts with a 'function' line (store the body only)"))
    if model.startup is not None:
        sname, slines = model.startup
        body = function_body(lines, sname or "startupFcn")
        if body is None:
            findings.append(Finding("ERROR", "startup", f"{sname} missing from document.xml"))
        else:
            _add(findings, "startup", classify(body, slines), "body")
    region = editable_region(lines, model_function_names(model))
    if region is None:
        findings.append(Finding("ERROR", "editable section",
                                "could not locate the editable section in document.xml (layout not recognised)"))
    elif model.editable is not None:
        _add(findings, "editable section", classify(_trim_blank(region), _trim_blank(model.editable)),
             "user properties/helper methods")
    return findings


def first_difference(a: list, b: list) -> str:
    a, b = _trim_blank(a), _trim_blank(b)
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
