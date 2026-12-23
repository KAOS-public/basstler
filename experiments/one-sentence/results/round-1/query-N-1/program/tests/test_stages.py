"""The order in which stages check names and read values.

Recording values show the order also where no error would give it away.
"""

from dataclasses import dataclass

import pytest

from conditions import Check, Condition
from stages import Let, Sort, Where
from table import Name, Table

TABLE = Table([Name("a")], [["2"], ["1"]])


@dataclass
class Recorded:
    """A value of a query that notes when it is bound and read."""

    label: str
    log: list

    def bind(self, table):
        self.log.append(f"bind {self.label}")

        def read(row):
            self.log.append(f"{self.label}{row[0]}")
            return (0, int(row[0]))

        return read


def test_let_binds_first_then_reads_row_by_row():
    log = []
    Let(Name("b"), Recorded("x", log)).apply(TABLE, {})
    assert log == ["bind x", "x2", "x1"]


@pytest.mark.parametrize(
    "stage",
    [
        lambda left, right: Where(Condition((Check(lambda *keys: True, (left, right)),))),
        lambda left, right: Sort([(left, False), (right, True)]),
    ],
)
def test_names_first_then_values_row_by_row(stage):
    log = []
    stage(Recorded("x", log), Recorded("y", log)).apply(TABLE, {})
    assert log == ["bind x", "bind y", "x2", "y2", "x1", "y1"]
