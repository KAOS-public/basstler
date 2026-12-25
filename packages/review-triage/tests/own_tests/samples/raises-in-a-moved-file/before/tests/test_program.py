from __future__ import annotations

from program import total


def test_total():
    assert total(["tea: 2", "bread: 3"]) == 5
