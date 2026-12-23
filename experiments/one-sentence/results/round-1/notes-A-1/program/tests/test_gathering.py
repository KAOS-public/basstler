import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gathering import line_order  # noqa: E402


def test_lines_are_sorted_by_name_then_unit():
    lines = [("b", None), ("A", "ml"), ("a", "g"), ("a b", "g"), ("a", None)]
    ordered = [("a", None), ("a", "g"), ("A", "ml"), ("a b", "g"), ("b", None)]
    assert sorted(lines, key=lambda line: line_order(*line)) == ordered
