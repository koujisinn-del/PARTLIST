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
