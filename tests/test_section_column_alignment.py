"""Section rows share a left origin inside a centered longest-content span."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import ezdxf
from material_drawing_generator.drawing import (
    CadAdapter, DrawingMetadata, _cjk_font_filename, _converter_root, convert_dxf_to_dwg, render_dxf,
)
from material_drawing_generator.material_drawing import prepare_material_job, verify_material_cells
from material_drawing_generator.models import SectionRow, SheetData, WorkbookData, group_section_rows
from material_drawing_generator.template import SiteTemplate, default_template_path
from material_drawing_generator.text_pdf import TextPdfBook


class SectionColumnAlignmentTests(unittest.TestCase):
    def test_category_widths_are_independent_and_metrics_are_cached_by_size(self):
        template = SiteTemplate.load(default_template_path("ja"))
        rows = [
            SectionRow(index + 2, f"G{index}", "短断面" if index % 2 == 0 else "長断面",
                       section="H-100" if index % 2 == 0 else "H-" + "X" * 120,
                       material="SS400")
            for index in range(300)
        ]
        sheet = SheetData("2F", 1, rows, group_section_rows(rows, template.category_order))
        _, plans = prepare_material_job(WorkbookData("synthetic", [sheet]), _cjk_font_filename())
        plan = plans[sheet.name]
        with patch.object(plan.factory, "geometry", wraps=plan.factory.geometry) as measured:
            widths = {row.category: plan.column_width(row, 1.0) for row in rows}
            self.assertLess(widths["短断面"], widths["長断面"])
            self.assertEqual(measured.call_count, len(rows))
            first_pass_calls = measured.call_count
            for row in reversed(rows):
                plan.column_width(row, 1.0)
            self.assertEqual(measured.call_count, first_pass_calls)

    def test_generated_entities_use_isolated_bylayer_layers_without_recoloring_frame(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "layers.dxf"
            adapter = CadAdapter(path, 420, 297)
            original = adapter.doc.layers.new("MDG_OUTPUT_BORDER", dxfattribs={"color": 2, "true_color": 0xCC2200})
            adapter.doc.layers.new("BORDER", dxfattribs={"color": 3})
            adapter.text_box(10, 10, 50, 18, "Frame-safe", "BORDER")
            generated = adapter.modelspace.query("TEXT").first
            self.assertNotEqual(generated.dxf.layer, original.dxf.name)
            self.assertEqual(generated.dxf.color, 256)
            self.assertEqual(adapter.doc.layers.get(generated.dxf.layer).dxf.color, 7)
            self.assertEqual(adapter.doc.layers.get("MDG_OUTPUT_BORDER").dxf.color, 2)
            self.assertEqual(adapter.doc.layers.get("MDG_OUTPUT_BORDER").dxf.true_color, 0xCC2200)
            self.assertEqual(adapter.doc.layers.get("0").dxf.color, 7)
            adapter.save()
            roundtrip = ezdxf.readfile(path)
            self.assertEqual(roundtrip.modelspace().query("TEXT").first.dxf.color, 256)
            self.assertEqual(roundtrip.layers.get("MDG_OUTPUT_BORDER").dxf.true_color, 0xCC2200)

    def make_drawing(self, path):
        template = SiteTemplate.load(default_template_path("ja"))
        template.data["material_symbols"] = {"enabled": True}
        values = [
            ("H-100", "SS400"),
            ("H-900X300X16X28", "TMCP385B"),
            ("C-150X75X6.5X10", "BCR295"),
            ("L-65X65X6", "SN490C"),
        ]
        rows = [SectionRow(index + 2, f"G{index}", "大梁", position="全断面",
                           section=text, material=material) for index, (text, material) in enumerate(values)]
        sheet = SheetData("2F", 1, rows, group_section_rows(rows, template.category_order))
        _, plans = prepare_material_job(WorkbookData("synthetic", [sheet]), _cjk_font_filename())
        plan = plans[sheet.name]
        render_dxf(path, sheet, template, DrawingMetadata(), plan)
        return ezdxf.readfile(path), plan

    def assert_column_alignment(self, document, plan):
        section_x = []
        symbol_anchor_x = []
        for cell in plan.cells:
            text = document.entitydb[cell["text_handle"]]
            section_x.append(text.dxf.insert.x)
            if cell["block_handle"]:
                insert = document.entitydb[cell["block_handle"]]
                rule = plan.bindings[cell["excel_row"]].rule
                geom = plan.factory.geometry(rule)
                symbol_anchor_x.append(insert.dxf.insert.x + geom.anchor_x * insert.dxf.xscale)
                self.assertAlmostEqual(insert.dxf.insert.y, text.dxf.insert.y, places=5)
        x1, _, x2, _ = plan.cells[0]["box"]
        self.assertLess(max(section_x) - min(section_x), 1e-5)
        self.assertLess(max(symbol_anchor_x) - min(symbol_anchor_x), 1e-5)
        self.assertGreater(section_x[0], max(symbol_anchor_x))
        self.assertGreater(section_x[0] - symbol_anchor_x[0], 0.3)
        self.assertLess(section_x[0], x2 - 0.6)
        self.assertEqual({document.entitydb[cell["text_handle"]].dxf.height for cell in plan.cells}, {1.0})
        self.assertEqual(verify_material_cells(document, plan)["verified_rows"], 4)

    def test_longest_combination_is_centered_and_short_rows_keep_common_left_origin(self):
        with tempfile.TemporaryDirectory() as directory:
            document, plan = self.make_drawing(Path(directory) / "table.dxf")
            self.assert_column_alignment(document, plan)
            book = TextPdfBook(Path(directory) / "table.pdf", 420, 297)
            book.add_cad_page(document, "2F", expected_sections=[cell["section"] for cell in plan.cells])
            book.save()
            self.assertGreater(book.path.stat().st_size, 1000)

    @unittest.skipUnless((_converter_root() / "dwgwrite.exe").is_file(), "LibreDWG unavailable")
    def test_shared_column_origin_survives_real_dwg_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "table.dxf"
            document, plan = self.make_drawing(source)
            convert_dxf_to_dwg(source, root / "table.dwg")
            subprocess.run([str(_converter_root() / "dwg2dxf.exe"), "-y", "-o", str(root / "back.dxf"),
                            str(root / "table.dwg")], capture_output=True, check=True)
            reread = ezdxf.readfile(root / "back.dxf")
            # Handles can change in conversion; pair rows by their unchanged text.
            for cell in plan.cells:
                text = next(entity for entity in reread.modelspace().query("TEXT") if entity.dxf.text == cell["section"])
                cell["text_handle"] = text.dxf.handle
                if cell["block"]:
                    old_insert = document.entitydb[cell["block_handle"]]
                    insert = next(entity for entity in reread.modelspace().query("INSERT")
                                  if entity.dxf.name == cell["block"] and entity.dxf.insert.isclose(old_insert.dxf.insert))
                    cell["block_handle"] = insert.dxf.handle
            self.assert_column_alignment(reread, plan)


if __name__ == "__main__":
    unittest.main()
