from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import ezdxf

from material_drawing_generator.drawing import _cjk_font_filename
from material_drawing_generator.text_pdf import TextPdfBook
from material_drawing_generator.sheet_print import add_drawing_list_page
from test_generation_input_guards import write_xlsx


class MonochromePdfTests(unittest.TestCase):
    def test_colored_cad_frame_notes_and_drawing_list_print_only_black(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            document = ezdxf.new("R2010")
            document.styles.new("FONT", dxfattribs={"font": _cjk_font_filename()})
            document.layers.new("FRAME", dxfattribs={"color": 1, "true_color": 0x00FF00})
            space = document.modelspace()
            line = space.add_line((10, 10), (100, 10), dxfattribs={"layer": "FRAME"})
            note = space.add_text("赤色注記 MiXeD", dxfattribs={
                "insert": (20, 30), "height": 3, "style": "FONT", "color": 1,
                "true_color": 0xFF0000,
            })
            space.add_circle((50, 50), 10, dxfattribs={"color": 5})
            source = root / "drawing_list.xlsx"
            write_xlsx(source, [("図面リスト", [["図面名称", "図面番号"], ["2F", "F-2"]])])
            book = TextPdfBook(root / "black.pdf", 420, 297)
            with patch.object(book.canvas, "setStrokeColorRGB", wraps=book.canvas.setStrokeColorRGB) as stroke, patch.object(
                book.canvas, "setFillColorRGB", wraps=book.canvas.setFillColorRGB,
            ) as fill:
                book.add_cad_page(document, "colored frame")
                add_drawing_list_page(book, source, "図面リスト", _cjk_font_filename())
                book.save()
            self.assertTrue(stroke.call_args_list)
            self.assertTrue(fill.call_args_list)
            for call in stroke.call_args_list + fill.call_args_list:
                self.assertEqual(call.args, (0, 0, 0))
            self.assertEqual(book.page_names, ["colored frame", "図面リスト"])
            self.assertEqual(document.layers.get("FRAME").dxf.true_color, 0x00FF00)
            self.assertEqual(line.dxf.color, 256)
            self.assertEqual(note.dxf.true_color, 0xFF0000)
            self.assertIn(b"/ToUnicode", book.path.read_bytes())


if __name__ == "__main__":
    unittest.main()
