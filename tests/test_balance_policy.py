import unittest

from material_drawing_generator.table_layout_policy import balanced_row_counts


class BalancedRowCountsTests(unittest.TestCase):
    def test_balances_single_row_groups(self):
        self.assertEqual(balanced_row_counts([1] * 67, [45, 45]), [34, 33])

    def test_preserves_groups_when_possible(self):
        self.assertEqual(balanced_row_counts([35, 32], [45, 45]), [35, 32])

    def test_splits_large_group_at_balanced_capacity(self):
        self.assertEqual(balanced_row_counts([67], [45, 45]), [34, 33])
        self.assertEqual(balanced_row_counts([1] * 67, [45, 30]), [37, 30])

    def test_three_columns_and_left_tie_break(self):
        self.assertEqual(balanced_row_counts([1] * 10, [4, 4, 4]), [4, 3, 3])
        self.assertEqual(balanced_row_counts([1] * 7, [4, 4]), [4, 3])

    def test_three_columns_minimize_group_cuts(self):
        self.assertEqual(balanced_row_counts([4, 3, 3], [4, 4, 4]), [4, 3, 3])

    def test_rejects_impossible_or_invalid_inputs(self):
        for groups, capacities in (([], [3]), ([1], []), ([0], [3]), ([5], [2, 2])):
            with self.subTest(groups=groups, capacities=capacities):
                with self.assertRaises(ValueError):
                    balanced_row_counts(groups, capacities)


if __name__ == "__main__":
    unittest.main()
