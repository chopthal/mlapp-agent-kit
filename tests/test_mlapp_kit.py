"""Tests for the mlapp skill scripts.

  python -m unittest discover -s tests -v

Static tests need only Python (samples are downloaded once, pinned by SHA-256).
Tests marked MATLAB run only when MLAPP_KIT_MATLAB points to a matlab executable.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SC = HERE.parent / "skills" / "mlapp" / "scripts"
sys.path.insert(0, str(SC))
sys.path.insert(0, str(HERE))
import mlapp_lib as L  # noqa: E402
from fetch_samples import fetch  # noqa: E402

SAMPLES = fetch()
MATLAB = os.environ.get("MLAPP_KIT_MATLAB")


def run(script, *args):
    r = subprocess.run([sys.executable, "-I", str(SC / script), *map(str, args)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mlappkit-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def unpack(self, name="calculator"):
        work = self.tmp / name
        rc, out = run("mlapp_unpack.py", SAMPLES / f"{name}.mlapp", work)
        self.assertEqual(rc, 0, out)
        return work

    def edit_code(self, work, old, new, count=1):
        p = work / L.EDIT_COPY
        text = p.read_text(encoding="utf-8")
        self.assertIn(old, text)
        p.write_text(text.replace(old, new, count), encoding="utf-8", newline="\n")


class ReadTests(Base):
    def test_samples_are_consistent(self):
        for name in ("calculator", "redbutton", "CaTx"):
            rc, out = run("mlapp_check.py", SAMPLES / f"{name}.mlapp")
            self.assertEqual(rc, 0, out)
            self.assertIn("OK:", out)

    def test_mat_reader(self):
        model = L.model_code_from_mat(L.read_mlapp(SAMPLES / "calculator.mlapp")[L.MODEL])
        self.assertEqual(model.class_name, "calculator")
        self.assertEqual(len(model.callbacks), 17)
        self.assertEqual(model.callbacks["dial_oneButtonPushed"], ["            dial_button_pushed(app, 1);"])
        self.assertEqual(model.startup[0], "startupFcn")
        self.assertEqual(set(model.top_level) >= {"components", "code", "appData"}, True)

    def test_row_oriented_cells(self):  # R2023a stores 1xN cells
        model = L.model_code_from_mat(L.read_mlapp(SAMPLES / "CaTx.mlapp")[L.MODEL])
        self.assertEqual(len(model.callbacks), 50)
        self.assertGreater(len(model.editable), 100)

    def test_saved_release(self):
        self.assertEqual(L.saved_release(L.read_mlapp(SAMPLES / "CaTx.mlapp")), "R2023a")
        self.assertEqual(L.saved_release(L.read_mlapp(SAMPLES / "calculator.mlapp")), "R2019a")

    def test_unpack_writes_readable_code(self):
        work = self.unpack()
        code = (work / "code.m").read_text(encoding="utf-8")
        self.assertTrue(code.startswith("classdef calculator"))

    def test_editable_region_without_marker_comments(self):
        code = L.code_from_document(L.read_mlapp(SAMPLES / "calculator.mlapp")[L.DOC])
        stripped = "\n".join(l for l in code.split("\n")
                             if l.strip() not in (L.CALLBACK_MARKER, L.COMPONENT_INIT_MARKER))
        model = L.model_code_from_mat(L.read_mlapp(SAMPLES / "calculator.mlapp")[L.MODEL])
        a = L.normalize_block(L.editable_region(code.split("\n"), L.model_function_names(model)))
        b = L.normalize_block(L.editable_region(stripped.split("\n"), L.model_function_names(model)))
        self.assertEqual(a, b)

    def test_nested_function_in_body_is_not_an_error(self):
        self.assertEqual(L.first_code_line(["", "    x = 1;", "    function y", "    end"]), "x = 1;")

    def test_classify(self):
        self.assertEqual(L.classify(["a", "b"], ["a", "b"]), "same")
        self.assertEqual(L.classify(["a", "", "  b"], ["a", "b"]), "whitespace")
        self.assertEqual(L.classify(["a", "b "], ["a", "b"]), "trailing")
        self.assertEqual(L.classify(["a"], ["b"]), "code")


class GuardTests(Base):
    def test_pack_refuses_unsynced_code_m(self):
        work = self.unpack()
        self.edit_code(work, "dial_button_pushed(app, '=');", "dial_button_pushed(app, '=');  % x")
        rc, out = run("mlapp_pack.py", work, self.tmp / "calculator.mlapp")
        self.assertNotEqual(rc, 0)
        self.assertIn("mlapp_sync.py", out)

    def test_pack_refuses_document_only_edit(self):
        work = self.unpack()
        doc = work / L.DOC
        xml = doc.read_bytes()
        code = L.code_from_document(xml).replace("dial_button_pushed(app, '=');", "dial_button_pushed(app, '='); % x")
        doc.write_bytes(L.replace_document_code(xml, code))
        (work / L.EDIT_COPY).write_text(code, encoding="utf-8", newline="\n")
        rc, out = run("mlapp_pack.py", work, self.tmp / "calculator.mlapp")
        self.assertNotEqual(rc, 0)
        self.assertIn("only document.xml changed", out)

    def test_sync_refuses_generated_code_edit(self):
        work = self.unpack()
        self.edit_code(work, "% Create UIFigure and hide until all components are created",
                       "% hand edit in createComponents")
        rc, out = run("mlapp_sync.py", work, "--dry-run")
        self.assertNotEqual(rc, 0)
        self.assertIn("generated code changed", out)

    def test_sync_refuses_callback_signature_edit(self):
        work = self.unpack()
        self.edit_code(work, "function dial_equalButtonPushed(app, event)", "function dial_equalButtonPushed(app, evt)")
        rc, out = run("mlapp_sync.py", work, "--dry-run")
        self.assertNotEqual(rc, 0)
        self.assertIn("callback signatures", out)

    def test_sync_refuses_helper_in_callback_block(self):
        work = self.unpack()
        self.edit_code(work, "        % Button pushed function: dial_equal\n",
                       "        function myHelper(app)\n        end\n\n        % Button pushed function: dial_equal\n")
        rc, out = run("mlapp_sync.py", work, "--dry-run")
        self.assertNotEqual(rc, 0)
        self.assertIn("myHelper", out)

    def test_sync_dry_run_accepts_body_and_helper_edit(self):
        work = self.unpack()
        self.edit_code(work, "dial_button_pushed(app, '=');",
                       "if isempty(app.screenField.Value), return; end\n            dial_button_pushed(app, '=');")
        self.edit_code(work, "        function dial_button_pushed(app, value)",
                       "        function out = myHelper(app)\n            out = 1;\n        end\n\n"
                       "        function dial_button_pushed(app, value)")
        rc, out = run("mlapp_sync.py", work, "--dry-run")
        self.assertEqual(rc, 0, out)
        self.assertIn("source: code.m", out)

    def test_sync_allows_reordered_component_declarations(self):
        work = self.unpack()
        code = (work / L.EDIT_COPY).read_text(encoding="utf-8")
        lines = code.split("\n")
        s, e, _ = [b for b in L.class_blocks(lines) if b[2] == "properties"][0]
        wanted = [l.strip() for l in reversed(lines[s + 1:e])]
        new, moved = L.reorder_component_properties(code, wanted)
        self.assertGreater(moved, 0)
        (work / L.EDIT_COPY).write_text(new, encoding="utf-8", newline="\n")
        rc, out = run("mlapp_sync.py", work, "--dry-run")
        self.assertEqual(rc, 0, out)
        self.assertIn("only reordered", out)

    def test_reorder_refuses_different_declarations(self):
        code = (self.unpack() / L.EDIT_COPY).read_text(encoding="utf-8")
        with self.assertRaises(ValueError):
            L.reorder_component_properties(code, ["UIFigure  matlab.ui.Figure", "Extra  matlab.ui.control.Button"])

    def test_sync_refuses_renamed_component_declaration(self):
        work = self.unpack()
        self.edit_code(work, "CButton          matlab.ui.control.Button", "XButton          matlab.ui.control.Button")
        rc, out = run("mlapp_sync.py", work, "--dry-run")
        self.assertNotEqual(rc, 0)
        self.assertIn("component properties", out)

    def test_order_only_diagnosis(self):
        sys.path.insert(0, str(SC))
        import mlapp_dirty_check as D
        a = ["classdef x", "properties (Access = public)", "A  t", "B  t", "end", "methods"]
        self.assertTrue(D.order_only(a, ["classdef x", "properties (Access = public)", "B  t", "A  t", "end", "methods"]))
        self.assertFalse(D.order_only(a, ["classdef x", "properties (Access = public)", "B  t", "A  t", "end", "x"]))
        self.assertFalse(D.order_only(a, a))

    def test_pack_backs_up_existing_output(self):
        work = self.unpack()
        target = self.tmp / "calculator.mlapp"
        shutil.copy(SAMPLES / "calculator.mlapp", target)
        rc, out = run("mlapp_pack.py", work, target)
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(list(self.tmp.glob("calculator.mlapp.bak-*"))), 1)


@unittest.skipUnless(MATLAB, "set MLAPP_KIT_MATLAB to run MATLAB tests")
class MatlabTests(Base):
    def test_full_edit_round_trip(self):
        work = self.unpack()
        self.edit_code(work, "dial_button_pushed(app, '=');",
                       "if isempty(app.screenField.Value), return; end\n            dial_button_pushed(app, '=');")
        rc, out = run("mlapp_sync.py", work, "--matlab", MATLAB)
        self.assertEqual(rc, 0, out)
        target = self.tmp / "out" / "calculator.mlapp"
        target.parent.mkdir()
        rc, out = run("mlapp_pack.py", work, target)
        self.assertEqual(rc, 0, out)
        rc, out = run("mlapp_check.py", target)
        self.assertEqual(rc, 0, out)
        model = L.model_code_from_mat(L.read_mlapp(target)[L.MODEL])
        self.assertIn("if isempty(app.screenField.Value), return; end", "\n".join(model.callbacks["dial_equalButtonPushed"]))
        rc, out = run("mlapp_matlab_check.py", target, "--matlab", MATLAB)
        self.assertEqual(rc, 0, out)

    @unittest.skipUnless(MATLAB and ("R2022" in MATLAB or "R2021" in MATLAB),
                         "needs a MATLAB older than R2023a (path containing R2021/R2022)")
    def test_newer_release_file_is_refused(self):
        work = self.unpack("CaTx")  # saved by R2023a
        before = (work / L.MODEL).read_bytes()
        rc, out = run("mlapp_sync.py", work, "--matlab", MATLAB)
        self.assertNotEqual(rc, 0, out)
        self.assertIn("UnresolvedFunctionHandle", out)
        self.assertEqual((work / L.MODEL).read_bytes(), before)
        rc, out = run("mlapp_matlab_check.py", SAMPLES / "CaTx.mlapp", "--matlab", MATLAB)
        self.assertNotEqual(rc, 0, out)


if __name__ == "__main__":
    unittest.main()
