"""
Docstrings that repeat the name and the type, each marked.
"""

from __future__ import annotations

from orders.models import Entry, Order


class OrderReader:
    """The class that reads orders."""  # violation

    owner_login: str
    """The login of the owner."""  # violation

    entries: list[Entry]
    """The reader's entries."""  # violation

    def stop_reading(self, order: Order) -> None:
        """Stops the reading of the given order."""  # violation
