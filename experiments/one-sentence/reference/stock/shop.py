"""Everything the shop keeps, and the rules that hold for all of it."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from errors import Refusal
from fields import Line


class OrderState(str, Enum):
    """What has become of an order."""

    OPEN = "open"
    SHIPPED = "shipped"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class Discount:
    """A percentage off for lines of at least a number of pieces."""

    least: int
    percent: int


@dataclass(frozen=True)
class OrderLine:
    """One item of an order, with what it costs."""

    item: str
    count: int
    price: int
    """Cents for one piece, without discount."""
    amount: int
    """Cents for the whole line, less the discount."""


@dataclass
class Order:
    """What a customer wants."""

    number: int
    customer: str
    lines: list[OrderLine]
    state: OrderState = OrderState.OPEN
    returned: dict[str, int] = field(default_factory=dict)
    """Pieces already brought back, by item."""

    def count_of(self, item: str) -> int:
        """The ordered pieces of an item."""
        return sum(line.count for line in self.lines if line.item == item)

    def left_to_return(self, item: str) -> int:
        """The pieces of an item that were not brought back yet."""
        return self.count_of(item) - self.returned.get(item, 0)


@dataclass
class Shop:
    """The whole content of the program at one moment."""

    pieces: dict[str, dict[str, int]] = field(default_factory=dict)
    """Pieces by place and item; numbers may be 0."""
    limits: dict[str, int] = field(default_factory=dict)
    minimums: dict[str, int] = field(default_factory=dict)
    prices: dict[str, int] = field(default_factory=dict)
    discounts: dict[str, Discount] = field(default_factory=dict)
    recipes: dict[str, list[Line]] = field(default_factory=dict)
    orders: dict[int, Order] = field(default_factory=dict)

    # %% pieces

    def count(self, item: str, place: str) -> int:
        """The pieces of an item at a place."""
        return self.pieces.get(place, {}).get(item, 0)

    def total(self, item: str) -> int:
        """The pieces of an item in all places."""
        return sum(content.get(item, 0) for content in self.pieces.values())

    def places_of(self, item: str) -> list[str]:
        """The sorted places that hold an item."""
        return sorted(place for place in self.pieces if self.count(item, place))

    def items_at(self, place: str) -> list[str]:
        """The sorted items a place holds."""
        content = self.pieces.get(place, {})
        return sorted(item for item, count in content.items() if count)

    def items(self) -> list[str]:
        """The sorted items of which there is a piece anywhere."""
        return sorted({item for place in self.pieces for item in self.items_at(place)})

    def put(self, place: str, lines: list[Line]) -> None:
        """Put pieces into a place, all at once, if they fit."""
        content = self.pieces.setdefault(place, {})
        held = sum(content.values())
        added = sum(line.count for line in lines)
        limit = self.limits.get(place)
        if added and limit is not None and held + added > limit:
            raise Refusal("place-full", room=max(limit - held, 0))
        for line in lines:
            content[line.item] = content.get(line.item, 0) + line.count

    def remove(self, item: str, place: str, count: int) -> None:
        """Take pieces out of a place."""
        have = self.count(item, place)
        if have < count:
            raise Refusal("not-enough", have=have)
        self.pieces.setdefault(place, {})[item] = have - count

    # %% orders

    def order(self, number: Any) -> Order:
        """The order with a number."""
        if type(number) is not int or number not in self.orders:
            raise Refusal("unknown-order")
        return self.orders[number]

    def open_order(self, number: Any) -> Order:
        """The order with a number, which must be open."""
        order = self.order(number)
        if order.state is not OrderState.OPEN:
            raise Refusal("not-open", state=order.state.value)
        return order

    def open_orders_with(self, item: str) -> list[Order]:
        """The open orders that contain an item, by number."""
        return [
            order
            for _, order in sorted(self.orders.items())
            if order.state is OrderState.OPEN and order.count_of(item)
        ]

    def ordered(self, item: str) -> int:
        """The pieces of an item in all open orders."""
        return sum(order.count_of(item) for order in self.open_orders_with(item))

    def priced(self, line: Line) -> OrderLine:
        """The line of a new order at today's price and discount."""
        price = self.prices.get(line.item, 0)
        amount = price * line.count
        discount = self.discounts.get(line.item)
        if discount is not None and line.count >= discount.least:
            amount = (amount * (100 - discount.percent) + 50) // 100
        return OrderLine(line.item, line.count, price, amount)

    # %% low stock

    def low(self, ordered_counts: bool) -> set[str]:
        """The items below their minimum.

        :param ordered_counts: Whether ordered pieces are taken off the total.
        """
        return {
            item
            for item, minimum in self.minimums.items()
            if self.total(item) - (self.ordered(item) if ordered_counts else 0)
            < minimum
        }
