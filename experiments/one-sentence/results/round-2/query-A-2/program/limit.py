"""The stages `first` and `last`: only some rows from one end of a table.

With columns, the rows are counted apart for each combination of their values.
"""

from collections import Counter
from dataclasses import dataclass


@dataclass
class Limit:
    count: int
    columns: list
    from_end: bool

    def apply(self, table, tables):
        combination = table.combination_reader(self.columns)
        # Counting from the end is counting from the start of the turned table.
        step = -1 if self.from_end else 1
        kept = self._leading(table.rows[::step], combination)
        return table.with_rows(kept[::step])

    def _leading(self, rows, combination):
        """Keeps the first `count` rows of each combination, in their order."""
        seen = Counter()
        kept = []
        for row in rows:
            key = combination(row)
            if seen[key] < self.count:
                seen[key] += 1
                kept.append(row)
        return kept
