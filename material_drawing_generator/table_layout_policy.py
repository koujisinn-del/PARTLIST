"""Validated policy for optional whole-table typography fallback."""

from __future__ import annotations


DEFAULT_TEXT_HEIGHT = 1.3
DEFAULT_ROW_HEIGHT = 4.55
DEFAULT_HEADER_TEXT_HEIGHT = 1.8
DEFAULT_HEADER_HEIGHT = 6.0
AUTO_TEXT_SHRINK_FACTORS = {0: 1.0, 1: 0.9, 2: 0.8, 3: 0.75}
AUTO_TEXT_SHRINK_STEPS = tuple(AUTO_TEXT_SHRINK_FACTORS)


def validate_auto_text_shrink_steps(value: object) -> int:
    if type(value) is not int or value not in AUTO_TEXT_SHRINK_STEPS:
        raise ValueError("整表字号降档策略必须是 0 至 3 的整数。")
    return value


def balanced_row_counts(group_sizes: list[int], capacities: list[int]) -> list[int]:
    """Split ordered groups across columns, minimizing cuts then imbalance.

    A split inside a group costs one cut. Among layouts with the fewest cuts,
    the squared column loads are minimized; an exact tie favors more rows in
    the leftmost differing column.
    """
    if not isinstance(group_sizes, list) or any(type(size) is not int or size <= 0 for size in group_sizes):
        raise ValueError("组行数必须是正整数列表。")
    if not isinstance(capacities, list) or any(type(capacity) is not int or capacity <= 0 for capacity in capacities):
        raise ValueError("列容量必须是正整数列表。")

    column_count = len(capacities)
    total_rows = sum(group_sizes)
    if not column_count or not total_rows:
        raise ValueError("必须提供至少一组数据和一个物理列。")
    if column_count > total_rows or sum(capacities) < total_rows:
        raise ValueError("数据无法放入所提供的列容量。")

    # Prefix positions that separate groups are free; every other column
    # boundary is a group cut.
    group_boundaries = set()
    running = 0
    for size in group_sizes[:-1]:
        running += size
        group_boundaries.add(running)

    # dp[p] is the best layout using the processed columns and p rows.
    # A value is (cuts, squared_load_sum, per_column_loads).
    dp: dict[int, tuple[int, int, tuple[int, ...]]] = {0: (0, 0, ())}
    for column_index, capacity in enumerate(capacities):
        remaining_columns = column_count - column_index - 1
        next_dp: dict[int, tuple[int, int, tuple[int, ...]]] = {}
        for end in range(column_index + 1, total_rows - remaining_columns + 1):
            for start in range(max(column_index, end - capacity), end):
                previous = dp.get(start)
                if previous is None:
                    continue
                cuts, square_sum, loads = previous
                load = end - start
                candidate = (
                    cuts + (1 if end < total_rows and end not in group_boundaries else 0),
                    square_sum + load * load,
                    loads + (load,),
                )
                current = next_dp.get(end)
                if current is None or candidate[:2] < current[:2] or (
                    candidate[:2] == current[:2] and candidate[2] > current[2]
                ):
                    next_dp[end] = candidate
        dp = next_dp

    result = dp.get(total_rows)
    if result is None:
        raise ValueError("数据无法放入所提供的列容量。")
    return list(result[2])
