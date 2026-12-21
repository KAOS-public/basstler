"""
Annotations that leave no type out, or whose signature a base decides.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Any, Literal

from orders.payload import PayloadModel


@dataclass
class OrderPayload(PayloadModel):
    """
    A payload model, as its base in another file may be.
    """

    lines: dict
    """
    What was ordered.
    """


class Order:
    """
    An order.
    """

    def __eq__(self, other: object) -> bool:
        """
        Compare it as :class:`object` declares.
        """

    @classmethod
    def from_json(cls, payload: dict[str, Any]) -> Order:
        """
        Read it out of a raw JSON object.
        """

    def to_json(self) -> dict[str, Any]:
        """
        Write it as a raw JSON object.
        """


def print_lines(*lines: object, **options: Any) -> None:
    """
    Pass whatever it is given on.
    """


def count_lines(
    counts: dict[str, int],
    unit: Literal["object"],
    price: Annotated[int, "dict"],
) -> tuple[int, ...]:
    """
    Count the lines.
    """
