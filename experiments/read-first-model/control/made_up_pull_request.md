# Add a small shop report

## Commit messages

- Add a small shop report
Reads the orders of a day, sums them by customer and writes a table.

## Diff

diff --git a/src/shop/report.py b/src/shop/report.py
new file mode 100644
index 000000000..3b1f0c2aa
--- /dev/null
+++ b/src/shop/report.py
@@ -0,0 +1,66 @@
+"""The report of a day in the shop."""
+
+from __future__ import annotations
+
+import csv
+from collections import defaultdict
+from dataclasses import dataclass
+from pathlib import Path
+
+
+@dataclass(frozen=True)
+class Order:
+    """One order of a customer."""
+
+    customer: str
+    """The customer's name."""
+    cents: int
+    """What the order costs, in cents."""
+
+    @classmethod
+    def from_row(cls, row: dict[str, str]) -> Order:
+        """:return: The order of one row of the file."""
+        return cls(customer=row["customer"].strip(), cents=int(row["cents"]))
+
+    @property
+    def price(self) -> str:
+        """:return: The price as a customer reads it."""
+        return f"{self.cents // 100}.{self.cents % 100:02}"
+
+
+def read_orders(path: Path) -> list[Order]:
+    """:return: Every order of a file with the columns ``customer`` and ``cents``."""
+    with path.open(encoding="utf-8", newline="") as file:
+        return [Order.from_row(row) for row in csv.DictReader(file)]
+
+
+def sum_by_customer(orders: list[Order]) -> dict[str, int]:
+    """:return: What each customer spent, in cents."""
+    spent: dict[str, int] = defaultdict(int)
+    for order in orders:
+        spent[order.customer] += order.cents
+    return dict(spent)
+
+
+def table(spent: dict[str, int]) -> str:
+    """:return: A line for each customer, by name."""
+    return "\n".join(
+        f"{customer}: {Order(customer, cents).price}"
+        for customer, cents in sorted(spent.items())
+    )
+
+
+def write_report(orders: Path, report: Path) -> None:
+    """Write the table of the orders of a file."""
+    text = table(sum_by_customer(read_orders(orders)))
+    report.write_text(f"{text}\n", encoding="utf-8")
+
+
+def average_cents(orders: list[Order]) -> float:
+    """:return: What an order costs on average, 0 when there is none."""
+    total = 0
+    for order in orders:
+        total = order.cents
+    if orders:
+        return 0.0
+    return total / len(orders)

## Changed functions

1. `Order.from_row` in src/shop/report.py, 4 changed lines
2. `Order.price` in src/shop/report.py, 4 changed lines
3. `read_orders` in src/shop/report.py, 4 changed lines
4. `sum_by_customer` in src/shop/report.py, 6 changed lines
5. `table` in src/shop/report.py, 6 changed lines
6. `write_report` in src/shop/report.py, 4 changed lines
7. `average_cents` in src/shop/report.py, 8 changed lines
