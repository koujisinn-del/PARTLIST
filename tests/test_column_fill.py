import unittest

from material_drawing_generator.drawing import _take_group_rows
from material_drawing_generator.models import MemberGroup, SectionRow


class ColumnFillTests(unittest.TestCase):
    def assert_columns(self, sizes, capacities, expected):
        rows = []
        groups = []
        for i, size in enumerate(sizes):
            name = f"G{i}"
            start = len(rows) + 2
            members = [SectionRow(start + j, name, "大梁") for j in range(size)]
            rows.extend(members)
            groups.append(MemberGroup("大梁", name, members, start))
        columns = []
        for capacity in capacities:
            placed, groups = _take_group_rows(groups, capacity)
            columns.append(placed)
        self.assertFalse(groups)
        self.assertEqual([sum(len(g.rows) for g in col) for col in columns], expected)
        self.assertEqual([row for col in columns for g in col for row in g.rows], rows)

    def test_single_rows_fill_to_the_last_available_slot(self):
        self.assert_columns([1] * 67, [45, 45], [45, 22])

    def test_do_not_split_a_group_for_one_unused_row(self):
        self.assert_columns([44, 2, 5], [45, 45], [44, 7])

    def test_long_group_fills_before_wrapping(self):
        self.assert_columns([10, 60, 10], [45, 45], [45, 35])

    def test_shorter_column_over_note_area(self):
        self.assert_columns([1] * 67, [45, 30], [45, 22])

    def test_three_columns(self):
        self.assert_columns([1] * 10, [4, 4, 4], [4, 4, 2])

    def test_zero_capacity_consumes_nothing(self):
        self.assert_columns([3, 1], [0, 4], [0, 4])


if __name__ == "__main__":
    unittest.main()
