from __future__ import annotations

import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from material_drawing_generator.drawing import DrawingMetadata, DrawingError, _prepare_tables, draw_sheet
from material_drawing_generator.models import SectionRow, SheetData, WorkbookData, group_section_rows
from material_drawing_generator.template import SiteTemplate, default_template_path


class TableContinuationTests(unittest.TestCase):
    def setUp(self):
        self.template = SiteTemplate.load(default_template_path())

    def make_sheet(self, groups):
        rows = []
        source_row = 2
        for name, count, category in groups:
            for index in range(count):
                rows.append(SectionRow(source_row, name, category, position=f"P{index}", section=f"H-{source_row}", material="SS400"))
                source_row += 1
        return SheetData("2F", 1, rows, group_section_rows(rows, self.template.category_order))

    @staticmethod
    def rows_in(columns):
        return [row for _table, groups, _size in columns for group in groups for row in group.rows]

    def test_header_space_is_reserved_on_both_sides_of_the_continuation_boundary(self):
        for language in ("zh", "ja"):
            template = SiteTemplate.load(default_template_path(language))
            for count, expected in ((45, [45]), (46, [23, 23]), (67, [34, 33]), (91, [31, 30, 30])):
                with self.subTest(language=language, count=count):
                    sheet = self.make_sheet([("G1", count, "大梁")])
                    tables = _prepare_tables(sheet, template)
                    self.assertEqual([sum(len(g.rows) for g in groups) for _, groups, _ in tables], expected)
                    self.assertEqual(self.rows_in(tables), sheet.source_rows)
                    for (table, groups, size), rows in zip(tables, expected):
                        self.assertEqual((table["header_text_height"], table["header_height"]), (1.8, 6.0))
                        self.assertEqual((size, table["row_height"]), (1.3, 4.55))
                        self.assertLessEqual(6 + rows * 4.55, table["max_height"])

    def test_exact_body_row_fit_after_header_and_no_room_for_one_more(self):
        layout = self.template.data["dynamic_table_layout"]
        layout["bottom"] = layout["top"] - 6.0 - 2 * 4.55
        tables = _prepare_tables(self.make_sheet([("G1", 3, "大梁")]), self.template)
        self.assertEqual([len(groups[0].rows) for _, groups, _ in tables], [2, 1])
        layout["bottom"] += 0.1
        tables = _prepare_tables(self.make_sheet([("G1", 3, "大梁")]), self.template)
        self.assertEqual([len(groups[0].rows) for _, groups, _ in tables], [1, 1, 1])

    def test_group_boundaries_are_kept_when_continuing(self):
        sheet = self.make_sheet([("G1", 25, "大梁"), ("g2", 40, "大梁"), ("G3", 20, "大梁")])
        columns = _prepare_tables(sheet, self.template)
        self.assertEqual(len(columns), 2)
        first, second = columns
        self.assertEqual(first[0]["title"], "大梁部材リスト")
        self.assertEqual(second[0]["title"], "")
        self.assertEqual([group.member_name for group in first[1]], ["G1", "G3"])
        self.assertEqual([(g.member_name, len(g.rows)) for g in second[1]], [("g2", 40)])
        self.assertEqual([row.source_row for row in self.rows_in(columns)], [row.source_row for group in sheet.groups for row in group.rows])
        for table, _groups, _size in columns:
            self.assertEqual([column["label"] for column in table["columns"]], [column["label"] for column in first[0]["columns"]])
            self.assertEqual(table["row_height"], 4.55)
            self.assertEqual(table["title_text_height"], 2.25)
            self.assertGreaterEqual(table["title_height"], 2.25 / 0.55 + 0.6 - 1e-8)

    def test_single_oversized_group_splits_in_order_and_repeats_exact_member_name(self):
        sheet = self.make_sheet([("BeamAb", 110, "大梁")])
        columns = _prepare_tables(sheet, self.template)
        self.assertGreaterEqual(len(columns), 2)
        fragments = [group for _table, groups, _size in columns for group in groups]
        self.assertTrue(all(group.member_name == "BeamAb" for group in fragments))
        self.assertEqual([row.source_row for row in self.rows_in(columns)], [row.source_row for row in sheet.source_rows])
        self.assertEqual(sum(len(group.rows) for group in fragments), 110)
        self.assertEqual([len(group.rows) for group in fragments], [37, 37, 36])
        self.assertEqual([t["title"] for t, _, _ in columns], ["大梁部材リスト", "", ""])

    def test_oversized_group_can_share_both_columns_with_its_neighbours(self):
        sheet = self.make_sheet([("G1", 10, "大梁"), ("G2", 60, "大梁"), ("G3", 10, "大梁")])
        columns = _prepare_tables(sheet, self.template)
        self.assertEqual([[(g.member_name, len(g.rows)) for g in groups] for _, groups, _ in columns],
                         [[("G1", 10), ("G2", 30)], [("G2", 30), ("G3", 10)]])
        self.assertEqual(self.rows_in(columns), sheet.source_rows)

    def test_note_area_is_recomputed_at_each_continuation_position(self):
        sheet = self.make_sheet([("G1", 100, "大梁")])
        layout = self.template.data["dynamic_table_layout"]
        layout["left"], layout["right"] = 290.0, 565.0
        columns = _prepare_tables(sheet, self.template)
        self.assertGreaterEqual(len(columns), 2)
        self.assertTrue(all(table["x"] < 386 and table["x"] + sum(c["width"] for c in table["columns"]) > 310 for table, _, _ in columns[:2]))
        self.assertEqual([table["max_height"] for table, _, _ in columns[:2]], [143.0, 143.0])
        self.assertEqual([len(group.rows) for group in columns[0][1]], [30])

    def test_right_of_note_area_uses_full_vertical_space(self):
        sheet = self.make_sheet([("G1", 100, "大梁")])
        layout = self.template.data["dynamic_table_layout"]
        layout["left"], layout["right"] = 230.0, 500.0
        columns = _prepare_tables(sheet, self.template)
        self.assertEqual(columns[0][0]["max_height"], 214.0)
        self.assertEqual([len(groups[0].rows) for _, groups, _ in columns], [40, 30, 30])

    def test_shared_title_spans_only_its_category_and_preserves_whole_groups(self):
        from material_drawing_generator.drawing import CadAdapter
        sheet = self.make_sheet([("G1", 31, "大梁"), ("G2", 5, "大梁"),
                                 ("G3", 31, "大梁"), ("b1", 4, "小梁")])
        tables = _prepare_tables(sheet, self.template)
        first, second, small = (t for t, _, _ in tables)
        self.assertEqual([sum(len(g.rows) for g in groups) for _, groups, _ in tables], [36, 31, 4])
        self.assertEqual(self.rows_in(tables), sheet.source_rows)
        self.assertEqual(first["columns"], second["columns"])
        def right(table):
            return table["x"] + sum(c["width"] for c in table["columns"])
        self.assertAlmostEqual(second["x"] - right(first), 2.0)
        self.assertAlmostEqual(small["x"] - right(second), 8.0)
        self.assertAlmostEqual(first["title_right"], right(second))
        self.assertAlmostEqual(small["title_right"], right(small))
        with tempfile.TemporaryDirectory() as directory:
            adapter = CadAdapter(Path(directory) / "columns.dxf", 420, 297)
            self.assertEqual(draw_sheet(adapter, sheet, self.template, DrawingMetadata()), 71)
            texts = list(adapter.modelspace.query("TEXT"))
            self.assertEqual(sum(e.dxf.text == "断面" for e in texts), 3)
            titles = [e for e in texts if "部材リスト" in e.dxf.text]
            self.assertEqual([e.dxf.text for e in titles], ["大梁部材リスト", "小梁部材リスト"])
            from ezdxf import bbox
            for title, table in zip(titles, [first, small], strict=True):
                self.assertAlmostEqual(title.dxf.insert.x, table["x"])
                self.assertGreater(table["title_rule_start"], bbox.extents([title]).extmax.x)
                rules = [e for e in adapter.modelspace.query("LINE")
                         if abs(e.dxf.start.x - table["title_rule_start"]) < 1e-6
                         and e.dxf.start.y > table["top"]]
                self.assertEqual(len(rules), 1)
                self.assertAlmostEqual(rules[0].dxf.end.x, table["title_right"])
                self.assertAlmostEqual(rules[0].dxf.start.y, rules[0].dxf.end.y)

    def test_horizontal_shortage_and_zero_row_capacity_fail_clearly(self):
        sheet = self.make_sheet([("G1", 100, "大梁")])
        reference = _prepare_tables(sheet, SiteTemplate.load(default_template_path()))
        fixed_width = sum(column["width"] for column in reference[0][0]["columns"])
        narrow = SiteTemplate.load(default_template_path())
        narrow.data["dynamic_table_layout"]["right"] = 16.0 + fixed_width + 0.5
        with self.assertRaisesRegex(DrawingError, "续表需要更多横向空间"):
            _prepare_tables(sheet, narrow)

        no_rows = SiteTemplate.load(default_template_path())
        layout = no_rows.data["dynamic_table_layout"]
        layout["top"], layout["bottom"] = 277.0, 272.5
        with self.assertRaisesRegex(DrawingError, "没有可用数据行空间"):
            _prepare_tables(sheet, no_rows)

    def test_service_preflights_non_material_continuation_before_excel_marking(self):
        from material_drawing_generator.service import generate_drawings
        sheet = self.make_sheet([("G1", 100, "大梁")])
        reference = _prepare_tables(sheet, SiteTemplate.load(default_template_path()))
        fixed_width = sum(column["width"] for column in reference[0][0]["columns"])
        narrow = SiteTemplate.load(default_template_path())
        narrow.data["dynamic_table_layout"]["right"] = 16.0 + fixed_width + 0.5
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output"
            with patch("material_drawing_generator.service.read_workbook", return_value=WorkbookData("synthetic.xlsx", [sheet])), patch(
                "material_drawing_generator.service.apply_submission_highlighting",
                side_effect=AssertionError("Excel marker must not run before layout validation"),
            ):
                with self.assertRaisesRegex(DrawingError, "续表需要更多横向空间"):
                    generate_drawings("synthetic.xlsx", output, narrow, {"dxf"})
            self.assertFalse(output.exists())

    def test_actual_draw_has_no_lost_rows_and_keeps_groups(self):
        sheet = self.make_sheet([("G1", 45, "大梁"), ("G2", 45, "大梁")])

        class Capture:
            def __init__(self):
                self.texts = []
                self.lines = []
            def line(self, *args, **kwargs): self.lines.append(args)
            def rect(self, *args, **kwargs): pass
            def circle(self, *args, **kwargs): pass
            def text_box(self, x1, y1, x2, y2, value, layer, size=2.5, *args):
                if str(value) in {"G1", "G2", "H-2", "H-91", "大梁部材リスト", "大梁部材リスト (2)"}:
                    self.texts.append((str(value), size, y1, y2))

        adapter = Capture()
        self.assertEqual(draw_sheet(adapter, sheet, self.template, DrawingMetadata()), 90)
        values = [value for value, *_ in adapter.texts]
        self.assertEqual(values.count("大梁部材リスト"), 1)
        self.assertNotIn("大梁部材リスト (2)", values)
        self.assertEqual(values.count("G1"), 1)
        self.assertEqual(values.count("G2"), 1)
        self.assertEqual({size for value, size, *_ in adapter.texts if "部材リスト" not in value}, {1.3})
        self.assertEqual({size for value, size, *_ in adapter.texts if "部材リスト" in value}, {2.25})


if __name__ == "__main__":
    unittest.main()
