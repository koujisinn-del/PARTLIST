"""Section rows share a left origin inside a centered longest-content span."""
from pathlib import Path
import subprocess
import tempfile
import unittest

import ezdxf
from ezdxf import bbox

from material_drawing_generator.drawing import (
    DrawingMetadata, _cjk_font_filename, _converter_root, convert_dxf_to_dwg, render_dxf,
)
from material_drawing_generator.material_drawing import prepare_material_job, verify_material_cells
from material_drawing_generator.models import SectionRow, SheetData, WorkbookData, group_section_rows
from material_drawing_generator.template import SiteTemplate, default_template_path
from material_drawing_generator.text_pdf import TextPdfBook


class SectionColumnAlignmentTests(unittest.TestCase):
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
        limits = []
        for cell in plan.cells:
            entities = [document.entitydb[cell["text_handle"]]]
            if cell["block_handle"]:
                entities.append(document.entitydb[cell["block_handle"]])
            limits.append(bbox.extents(entities))
        x1, _, x2, _ = plan.cells[0]["box"]
        left_edges = [bounds.extmin.x for bounds in limits]
        self.assertLess(max(left_edges) - min(left_edges), 1e-5)
        longest = max(limits, key=lambda bounds: bounds.size.x)
        self.assertAlmostEqual(longest.center.x, (x1 + x2) / 2, places=5)
        self.assertGreater(longest.extmin.x - x1, 2.0)
        for bounds in limits:
            self.assertGreaterEqual(bounds.extmin.x, x1 + 0.6 - 1e-5)
            self.assertLessEqual(bounds.extmax.x, x2 - 0.6 + 1e-5)
        self.assertLess(min(limits, key=lambda bounds: bounds.size.x).center.x, longest.center.x - 1.0)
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
