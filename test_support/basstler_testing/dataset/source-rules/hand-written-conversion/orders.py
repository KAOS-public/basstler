"""
Classes written as data and read from it.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Order:
    """
    An order.
    """

    title: str
    """
    What is ordered.
    """

    price: int
    """
    What it costs.
    """

    def to_json(self) -> dict[str, str]:  # violation
        """
        Repeat the fields.
        """
        return {"title": self.title, "price": str(self.price)}

    @classmethod
    def from_json(cls, data: dict[str, str]) -> Order:  # violation
        """
        Repeat the keys.
        """
        order = cls(title=data["title"], price=int(data.get("price")))
        return order

    def heading(self) -> dict[str, str]:
        """
        One field alone, and one under a name of its own.
        """
        return {"title": self.title, "cost": str(self.price)}

    @classmethod
    def from_row(cls, row: list[str]) -> Order:
        """
        The positions are no names of fields.
        """
        return cls(title=row[0], price=int(row[1]))
