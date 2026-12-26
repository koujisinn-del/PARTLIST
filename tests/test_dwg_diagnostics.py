from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import ezdxf

from material_drawing_generator.drawing import DrawingError, _write_dwg_compatibility_dxf
from material_drawing_generator.dwg_conversion import convert, diagnostic_messages
from material_drawing_generator.i18n import localize_error


class DwgDiagnosticsTests(unittest.TestCase):
    def fixture(self, root):
        components = root / "components"
        components.mkdir()
        for name in ("dwgwrite.exe", "dwg2dxf.exe", "dwgread.exe"):
            (components / name).write_bytes(b"test process placeholder; never executed")
        source, target = root / "source.dxf", root / "previous.dwg"
        doc = ezdxf.new("R2007")
        doc.modelspace().add_text("MiXeD", dxfattribs={"insert": (10, 20), "height": 1})
        doc.saveas(source)
        target.write_bytes(b"previous submitted version")
        return components, source, target

    def fake_pipeline(self, writer_message):
        prepared = {}

        def run(command, **_kwargs):
            output = Path(command[command.index("-o") + 1])
            executable = Path(command[0]).name
            if executable == "dwgwrite.exe":
                prepared["compatibility"] = Path(command[-1])
                output.write_bytes(b"candidate" * 200)
                return subprocess.CompletedProcess(command, 0, writer_message, b"")
            if executable == "dwg2dxf.exe":
                shutil.copy2(prepared["compatibility"], output)
            else:
                output.write_text("{}", encoding="utf-8")
            return subprocess.CompletedProcess(command, 0, b"0 errors, 0 warnings", b"")
        return run

    def test_zero_summaries_and_filename_words_do_not_report_diagnostic_errors(self):
        self.assertEqual(diagnostic_messages("0 errors, 0 warnings\nWarnings: 0\nErrors=0\nReading error.dxf\nC:/warning/input.dxf"), ([], []))
        errors, warnings = diagnostic_messages("ERROR: Duplicate handle\nfile: Warning unresolved handle\n0 errors, 1 warning")
        self.assertEqual(len(errors), 1)
        self.assertEqual(len(warnings), 2)

    def test_zero_exit_error_keeps_old_dwg_and_retains_complete_diagnostics(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            components, source, target = self.fixture(root)
            original = source.read_bytes()
            with patch("material_drawing_generator.dwg_conversion.subprocess.run", return_value=
                       subprocess.CompletedProcess([], 0, b"SUCCESS", b"ERROR: Duplicate handle")), patch(
                           "material_drawing_generator.dwg_conversion.get_logger"):
                with self.assertRaises(DrawingError) as failure:
                    convert(source, target, components, _write_dwg_compatibility_dxf, DrawingError, root / "diagnostics")
            error = failure.exception
            self.assertEqual(error.code, "dwg_conversion")
            self.assertEqual(error.stage, "encode")
            self.assertEqual(target.read_bytes(), b"previous submitted version")
            path = error.diagnostics_directory
            self.assertEqual((path / "source.dxf").read_bytes(), original)
            self.assertTrue((path / "compatibility.dxf").is_file())
            payload = json.loads((path / "diagnostics.json").read_text(encoding="utf-8"))
            self.assertIn("Duplicate handle", payload["failure"])
            self.assertEqual(payload["calls"][0]["returncode"], 0)
            self.assertIn("Duplicate handle", (path / "conversion.log").read_text(encoding="utf-8"))
            self.assertEqual((path / "01_encode.stderr.bin").read_bytes(), b"ERROR: Duplicate handle")
            self.assertFalse(any(target.parent.glob("._dwg_check_*")))

    def test_disabled_sun_is_not_a_plotted_rgb_colour(self):
        for status, with_rgb_layer in ((0, False), (0, True), (1, False)):
            with self.subTest(status=status, rgb_layer=with_rgb_layer), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                components, source, target = self.fixture(root)
                doc = ezdxf.readfile(source)
                doc.rootdict["ACAD_SUN"] = doc.objects.new_entity("SUN", dxfattribs={
                    "owner": doc.rootdict.dxf.handle, "status": status, "true_color": -1023410177,
                })
                if with_rgb_layer:
                    doc.layers.new("FrameRGB", dxfattribs={"true_color": 0x123456})
                doc.saveas(source)
                with patch("material_drawing_generator.dwg_conversion.subprocess.run",
                           side_effect=self.fake_pipeline(b"")) as process, patch(
                    "material_drawing_generator.cad_integrity.validate_dwg_resources", return_value={}
                ):
                    if status or with_rgb_layer:
                        with self.assertRaisesRegex(DrawingError, "RGB"):
                            convert(source, target, components, _write_dwg_compatibility_dxf, DrawingError, root / "logs")
                        process.assert_not_called()
                    else:
                        convert(source, target, components, _write_dwg_compatibility_dxf, DrawingError, root / "logs")
                        self.assertEqual(process.call_count, 3)

    def test_true_color_never_silently_loses_original_frame_color(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            components, source, target = self.fixture(root)
            doc = ezdxf.readfile(source)
            doc.layers.new("FrameRGB", dxfattribs={"true_color": 0x123456})
            doc.modelspace().add_line((0, 0), (10, 10), dxfattribs={"true_color": 0xABCDEF})
            block = doc.blocks.new("履歴欄")
            block.add_text("R-X", dxfattribs={"layer": "FrameRGB", "true_color": 0xFF0000})
            doc.modelspace().add_blockref("履歴欄", (10, 10))
            doc.saveas(source)
            with patch("material_drawing_generator.dwg_conversion.subprocess.run") as process:
                with self.assertRaises(DrawingError) as failure:
                    convert(source, target, components, _write_dwg_compatibility_dxf, DrawingError, root / "diagnostics")
            process.assert_not_called()
            self.assertEqual(failure.exception.stage, "prepare")
            self.assertIn("RGB", str(failure.exception))
            self.assertEqual(target.read_bytes(), b"previous submitted version")
            self.assertEqual((failure.exception.diagnostics_directory / "source.dxf").read_bytes(), source.read_bytes())
            diag = failure.exception.diagnostics_directory
            items = json.loads((diag / "diagnostics.json").read_text(encoding="utf-8"))["rgb_objects"]
            self.assertEqual({item["type"] for item in items}, {"LAYER", "LINE", "TEXT"})
            self.assertEqual(len(items), 3)
            retained = ezdxf.readfile(diag / "source.dxf")
            for item in items:
                entity = retained.entitydb[item["handle"]]
                self.assertEqual(entity.dxftype(), item["type"])
                self.assertEqual(item["rgb"], list(ezdxf.colors.int2rgb(entity.dxf.true_color)))
            text = next(item for item in items if item["type"] == "TEXT")
            self.assertEqual((text["layer"], text["block"]), ("FrameRGB", "履歴欄"))
            for lang, label in (("zh", "句柄"), ("ja", "ハンドル")):
                message, detail = localize_error(failure.exception, lang)
                self.assertEqual(detail, "")
                self.assertIn(label + " " + text["handle"], message)
                self.assertIn("履歴欄", message)
                self.assertIn("RGB(255, 0, 0)", message)
                self.assertIn("source.dxf", message)
                if lang == "ja":
                    self.assertNotIn("真彩色", message)

    def test_component_directory_permission_failure_is_a_retained_prepare_diagnostic(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            components, source, target = self.fixture(root)
            original_iterdir = Path.iterdir

            def restricted_iterdir(path):
                if path == components:
                    raise PermissionError("component inventory denied")
                return original_iterdir(path)

            with patch.object(Path, "iterdir", restricted_iterdir):
                with self.assertRaises(DrawingError) as failure:
                    convert(source, target, components, _write_dwg_compatibility_dxf, DrawingError, root / "diagnostics")
            self.assertEqual(failure.exception.stage, "prepare")
            self.assertTrue((failure.exception.diagnostics_directory / "source.dxf").is_file())
            self.assertIn("component inventory denied", (failure.exception.diagnostics_directory / "conversion.log").read_text(encoding="utf-8"))
            self.assertEqual(target.read_bytes(), b"previous submitted version")

    def test_unknown_warning_runs_readback_but_never_silently_delivers(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            components, source, target = self.fixture(root)
            with patch("material_drawing_generator.dwg_conversion.subprocess.run", side_effect=
                       self.fake_pipeline(b"Warning: Unrecognized metadata")) as calls, patch(
                           "material_drawing_generator.cad_integrity.validate_dwg_resources", return_value={}), patch(
                               "material_drawing_generator.dwg_conversion.get_logger"):
                with self.assertRaises(DrawingError) as failure:
                    convert(source, target, components, _write_dwg_compatibility_dxf, DrawingError, root / "diagnostics")
            self.assertEqual(failure.exception.stage, "warnings")
            self.assertEqual(calls.call_count, 3)
            self.assertTrue((failure.exception.diagnostics_directory / "roundtrip.dxf").is_file())
            self.assertTrue((failure.exception.diagnostics_directory / "candidate_unverified.dwg").is_file())
            self.assertEqual(target.read_bytes(), b"previous submitted version")

    def test_zero_warning_summary_can_pass_without_disabling_real_integrity_checks(self):
        from material_drawing_generator.cad_integrity import validate_roundtrip
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            components, source, target = self.fixture(root)
            with patch("material_drawing_generator.dwg_conversion.subprocess.run", side_effect=
                       self.fake_pipeline(b"0 warnings\nReading error.dxf")), patch(
                           "material_drawing_generator.cad_integrity.validate_dwg_resources", return_value={}), patch(
                               "material_drawing_generator.cad_integrity.validate_roundtrip", wraps=validate_roundtrip) as checked, patch(
                                   "material_drawing_generator.dwg_conversion.get_logger"):
                result = convert(source, target, components, _write_dwg_compatibility_dxf, DrawingError, root / "diagnostics")
            self.assertEqual(result, [])
            self.assertEqual(checked.call_count, 1)
            self.assertEqual(target.read_bytes(), b"candidate" * 200)
            self.assertFalse((root / "diagnostics").exists())

    def test_timeout_preserves_partial_raw_output_and_diagnostics_outlive_job_staging(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            components, source, target = self.fixture(root)
            with tempfile.TemporaryDirectory(dir=root) as job:
                staged_source = Path(job) / "job-source.dxf"
                shutil.copy2(source, staged_source)
                with patch("material_drawing_generator.dwg_conversion.subprocess.run", side_effect=
                           subprocess.TimeoutExpired([], 60, output=b"partial \x81", stderr=b"")), patch(
                               "material_drawing_generator.dwg_conversion.get_logger"):
                    with self.assertRaises(DrawingError) as failure:
                        convert(staged_source, target, components, _write_dwg_compatibility_dxf, DrawingError, root / "diagnostics")
            path = failure.exception.diagnostics_directory
            self.assertTrue(path.is_dir())
            self.assertTrue((path / "source.dxf").is_file())
            self.assertEqual((path / "01_encode.stdout.bin").read_bytes(), b"partial \x81")
            self.assertEqual(target.read_bytes(), b"previous submitted version")


if __name__ == "__main__":
    unittest.main()
