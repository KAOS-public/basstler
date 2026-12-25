from __future__ import annotations

from program import total


def test_total():
    assert total(["tea: 2", "bread: 3"]) == 5


def test_line_without_an_amount():
    assert total(["tea: 2", "bread"]) == 2
