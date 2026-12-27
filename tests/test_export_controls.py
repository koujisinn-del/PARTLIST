from __future__ import annotations

import errno
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import tkinter as tk
import unittest
from unittest.mock import patch

from material_drawing_generator.excel_marker import HighlightResult
from material_drawing_generator.models import DrawingRecord, SectionRow, SheetData, WorkbookData, group_section_rows
from material_drawing_generator.output_opening import generated_files_to_open, open_generated_files
from material_drawing_generator.service import (
    OutputOverwriteRequired, existing_output_files, generate_drawings,
)
from material_drawing_generator.template import SiteTemplate, default_template_path


def workbook_data():
    template = SiteTemplate.load(default_template_path())
    row = SectionRow(2, "G1", "小梁", position="中央", section="H-100", material="SS400")
    sheet = SheetData("2F", 1, [row], group_section_rows([row], template.category_order))
    return WorkbookData("synthetic.xlsx", [sheet])


class ExportControlsTests(unittest.TestCase):
    def test_other_volume_publishes_only_complete_files_and_cleans_failed_copies(self):
        replace = Path.replace
        def cross_volume(source, target):
            if source.parent != target.parent:
                raise OSError(errno.EXDEV, "different volumes")
            return replace(source, target)

        with tempfile.TemporaryDirectory() as directory, patch(
            "material_drawing_generator.service.read_workbook", return_value=workbook_data()
        ), patch("material_drawing_generator.service.apply_submission_highlighting", return_value=HighlightResult(False)), patch.object(
            Path, "replace", cross_volume
        ):
            root = Path(directory)
            template = SiteTemplate.load(default_template_path())
            generate_drawings("synthetic.xlsx", root, template, {"dxf"})
            drawing = root / "2F.dxf"
            self.assertEqual(list(root.iterdir()), [drawing])
            drawing.write_bytes(b"existing")
            with patch("material_drawing_generator.service.shutil.copyfile", side_effect=OSError("disk full")):
                with self.assertRaisesRegex(OSError, "disk full"):
                    generate_drawings("synthetic.xlsx", root, template, {"dxf"}, overwrite_paths=[drawing])
            self.assertEqual(drawing.read_bytes(), b"existing")
            self.assertEqual(list(root.iterdir()), [drawing])

    def test_creation_date_uses_calendar_minimum_without_changing_latest_version(self):
        workbook = workbook_data()
        record = DrawingRecord(2, "2F", "QA-2", [
            ("0", "2026-01-02", 2), ("1", "25.12.01", 3), ("2", "2026/12/02", 4),
        ])
        workbook.drawing_list = SimpleNamespace(record_for_sheet=lambda name: record if name == "2F" else None)
        with tempfile.TemporaryDirectory() as directory, patch(
            "material_drawing_generator.service.read_workbook", return_value=workbook,
        ), patch("material_drawing_generator.service.apply_submission_highlighting", return_value=HighlightResult(False)):
            result = generate_drawings("synthetic.xlsx", directory, SiteTemplate.load(default_template_path()), {"dxf"})
        self.assertEqual(result.sheets[0].drawing_date, "25.12.01")
        self.assertEqual(result.sheets[0].version, "2")
        self.assertEqual(record.revision_dates, ["2026-01-02", "25.12.01", "2026/12/02"])

    def test_invalid_creation_history_stops_before_marking_or_output_creation(self):
        workbook = workbook_data()
        record = DrawingRecord(2, "2F", "QA-2", [("0", "2026-02-30", 2)])
        workbook.drawing_list = SimpleNamespace(record_for_sheet=lambda name: record)
        with tempfile.TemporaryDirectory() as directory, patch(
            "material_drawing_generator.service.read_workbook", return_value=workbook,
        ), patch("material_drawing_generator.service.apply_submission_highlighting") as marker:
            output = Path(directory) / "not-created"
            with self.assertRaisesRegex(ValueError, "日期无效"):
                generate_drawings("synthetic.xlsx", output, SiteTemplate.load(default_template_path()), {"dxf"})
            marker.assert_not_called()
            self.assertFalse(output.exists())

    def test_existing_outputs_require_explicit_batch_consent_before_excel_marking(self):
        template = SiteTemplate.load(default_template_path())
        workbook = workbook_data()
        with tempfile.TemporaryDirectory() as directory, patch(
            "material_drawing_generator.service.read_workbook", return_value=workbook,
        ):
            output = Path(directory)
            paths = [output / "2F.dxf", output / "synthetic_图纸.pdf"]
            old_report = output / "生成报告.json"
            old_report.write_bytes(b"previous report")
            for path in paths:
                path.write_bytes(b"previous delivery")
            self.assertEqual(set(existing_output_files("synthetic.xlsx", output, template, {"pdf", "dxf"}, workbook)), set(paths))
            with patch("material_drawing_generator.service.apply_submission_highlighting") as marker:
                with self.assertRaises(OutputOverwriteRequired):
                    generate_drawings("synthetic.xlsx", output, template, {"pdf", "dxf"})
                marker.assert_not_called()
            for path in paths:
                self.assertEqual(path.read_bytes(), b"previous delivery")
            with patch("material_drawing_generator.service.apply_submission_highlighting", return_value=HighlightResult(False)):
                result = generate_drawings("synthetic.xlsx", output, template, {"pdf", "dxf"}, overwrite_paths=set(paths))
            self.assertTrue(Path(result.pdf_path).read_bytes().startswith(b"%PDF"))
            self.assertNotEqual(paths[0].read_bytes(), b"previous delivery")
            self.assertEqual(result.report_path, "")
            self.assertEqual(old_report.read_bytes(), b"previous report")

    def test_new_unapproved_output_appearing_during_render_blocks_whole_batch(self):
        from material_drawing_generator import service
        workbook = workbook_data()
        template = SiteTemplate.load(default_template_path())
        real_render = service.render_dxf
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            target = output / "2F.dxf"

            def render(*args, **kwargs):
                count = real_render(*args, **kwargs)
                target.write_bytes(b"another person's delivery")
                return count

            with patch("material_drawing_generator.service.read_workbook", return_value=workbook), patch(
                "material_drawing_generator.service.apply_submission_highlighting", return_value=HighlightResult(False),
            ), patch("material_drawing_generator.service.render_dxf", side_effect=render):
                with self.assertRaises(OutputOverwriteRequired):
                    generate_drawings("synthetic.xlsx", output, template, {"pdf", "dxf"})
            self.assertEqual(target.read_bytes(), b"another person's delivery")
            self.assertFalse((output / "synthetic_图纸.pdf").exists())
            self.assertFalse((output / "生成报告.json").exists())

    def test_open_modes_use_only_published_files_and_open_pdf_once(self):
        result = SimpleNamespace(pdf_path="all.pdf", sheets=[
            SimpleNamespace(files={"pdf": "all.pdf", "dwg": "2F.dwg"}),
            SimpleNamespace(files={"pdf": "all.pdf", "dwg": "3F.dwg"}),
        ])
        self.assertEqual(generated_files_to_open(result, "none"), [])
        self.assertEqual(generated_files_to_open(result, "pdf"), [Path("all.pdf")])
        self.assertEqual(generated_files_to_open(result, "dwg"), [Path("2F.dwg"), Path("3F.dwg")])
        self.assertEqual(generated_files_to_open(result, "both"), [Path("all.pdf"), Path("2F.dwg"), Path("3F.dwg")])
        with patch("material_drawing_generator.output_opening.os.startfile", side_effect=OSError("no association")) as opening:
            failures = open_generated_files(result, "both")
        self.assertEqual(opening.call_count, 3)
        self.assertEqual(len(failures), 3)

    def test_gui_cancel_overwrite_does_not_generate_or_open(self):
        from material_drawing_generator.gui import MaterialDrawingApp
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"PARTLIST_DATA_DIR": directory, "LOCALAPPDATA": directory}):
            root = tk.Tk()
            root.withdraw()
            try:
                app = MaterialDrawingApp(root)
                request = {"plans": [("2F", ["小梁"])], "existing_outputs": [Path(directory) / "2F.dwg"]}
                with patch("material_drawing_generator.gui.messagebox.askyesno", side_effect=[True, False]) as confirmation, patch.object(
                    app, "_run_thread",
                ) as generation, patch("material_drawing_generator.gui.open_generated_files") as opening:
                    app._confirm_generation(request)
                generation.assert_not_called()
                opening.assert_not_called()
                self.assertEqual(app.status_var.get(), app.tr("generation_cancelled"))
                message = confirmation.call_args_list[1].args[1]
                self.assertIn("2F.dwg", message)
                self.assertNotIn(directory, message)
            finally:
                root.destroy()

    def test_report_is_opt_in_and_its_overwrite_still_requires_consent(self):
        template = SiteTemplate.load(default_template_path())
        workbook = workbook_data()
        with tempfile.TemporaryDirectory() as directory, patch(
            "material_drawing_generator.service.read_workbook", return_value=workbook,
        ), patch("material_drawing_generator.service.apply_submission_highlighting", return_value=HighlightResult(False)):
            output = Path(directory)
            first = generate_drawings("synthetic.xlsx", output, template, {"dxf"})
            self.assertEqual(first.report_path, "")
            self.assertFalse((output / "生成报告.json").exists())
            targets = existing_output_files("synthetic.xlsx", output, template, {"dxf"}, workbook, write_report=True)
            second = generate_drawings("synthetic.xlsx", output, template, {"dxf"}, write_report=True, overwrite_paths=set(targets))
            report = Path(second.report_path)
            self.assertTrue(report.is_file())
            with self.assertRaises(OutputOverwriteRequired) as failure:
                generate_drawings("synthetic.xlsx", output, template, {"dxf"}, write_report=True, overwrite_paths={output / "2F.dxf"})
            self.assertEqual(failure.exception.paths, [report])
            self.assertNotIn(str(output), str(failure.exception))


if __name__ == "__main__":
    unittest.main()
