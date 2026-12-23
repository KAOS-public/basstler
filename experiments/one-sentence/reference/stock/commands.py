"""The commands, each a method that answers what stands under ``ok``."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from errors import Refusal
from fields import Fields, Line, each_entry, joined
from shop import Discount, Order, OrderState, Shop


@dataclass(frozen=True)
class Commands:
    """Carries out one call on a shop."""

    shop: Shop
    call: Fields

    # %% stock

    def receive(self) -> Any:
        """Add pieces at a place."""
        item = self.call.name("item")
        place = self.call.name("place")
        count = self.call.amount("count")
        self.shop.put(place, [Line(item, count)])
        return {"count": self.shop.count(item, place)}

    def delivery(self) -> Any:
        """Add several items at one place."""
        place = self.call.name("place")
        lines = self.call.lines("lines")
        each_entry(lines, lambda line: self.shop.put(place, [line]))
        return {"pieces": sum(line.count for line in lines)}

    def take(self) -> Any:
        """Remove pieces from a place."""
        item = self.call.name("item")
        place = self.call.name("place")
        count = self.call.amount("count")
        self.shop.remove(item, place, count)
        return {"count": self.shop.count(item, place)}

    def move(self) -> Any:
        """Bring pieces of one item to another place."""
        item = self.call.name("item")
        source = self.call.name("from")
        target = self.call.name("to")
        count = self.call.amount("count")
        if source == target:
            raise Refusal("same-place")
        self.shop.remove(item, source, count)
        self.shop.put(target, [Line(item, count)])
        return {
            "from": self.shop.count(item, source),
            "to": self.shop.count(item, target),
        }

    def stock(self) -> Any:
        """Tell where an item is."""
        item = self.call.name("item")
        places = [
            {"place": place, "count": self.shop.count(item, place)}
            for place in self.shop.places_of(item)
        ]
        return {"total": self.shop.total(item), "places": places}

    def place(self) -> Any:
        """Tell what is at a place."""
        place = self.call.name("place")
        return [
            {"item": item, "count": self.shop.count(item, place)}
            for item in self.shop.items_at(place)
        ]

    def items(self) -> Any:
        """Tell all items with their totals."""
        return [
            {"item": item, "total": self.shop.total(item)}
            for item in self.shop.items()
        ]

    # %% places

    def limit(self) -> Any:
        """Set how much fits into a place."""
        place = self.call.name("place")
        count = self.call.amount("count")
        self.shop.limits[place] = count
        return {"place": place, "limit": count}

    def close_place(self) -> Any:
        """Bring everything from one place to another."""
        place = self.call.name("place")
        target = self.call.name("to")
        if place == target:
            raise Refusal("same-place")
        moved = [
            Line(item, self.shop.count(item, place))
            for item in self.shop.items_at(place)
        ]
        self.shop.put(target, moved)
        self.shop.pieces.pop(place, None)
        self.shop.limits.pop(place, None)
        return {"moved": [{"item": line.item, "count": line.count} for line in moved]}

    # %% settings of items

    def minimum(self) -> Any:
        """Set how many pieces should always be there."""
        item = self.call.name("item")
        count = self.call.amount("count", least=0)
        self.shop.minimums[item] = count
        if count == 0:
            del self.shop.minimums[item]
        return {"item": item, "minimum": count}

    def price(self) -> Any:
        """Set what one piece costs."""
        item = self.call.name("item")
        price = self.call.amount("price")
        self.shop.prices[item] = price
        return {"item": item, "price": price}

    def discount(self) -> Any:
        """Set the quantity discount of an item."""
        item = self.call.name("item")
        least = self.call.amount("from")
        percent = self.call.amount("percent", least=0, most=100)
        self.shop.discounts[item] = Discount(least, percent)
        return {"item": item, "from": least, "percent": percent}

    # %% orders

    def order(self) -> Any:
        """Make a new order."""
        customer = self.call.name("customer")
        lines = joined(self.call.lines("lines"))
        number = max(self.shop.orders, default=0) + 1
        self.shop.orders[number] = Order(
            number, customer, [self.shop.priced(line) for line in lines]
        )
        return {"order": number}

    def show_order(self) -> Any:
        """Tell all about an order."""
        order = self.shop.order(self.call.values.get("order"))
        lines: list[dict[str, Any]] = [
            {"item": line.item, "count": line.count} for line in order.lines
        ]
        answer = {
            "order": order.number,
            "customer": order.customer,
            "state": order.state.value,
            "lines": lines,
        }
        if self.call.step >= 11:
            for shown, line in zip(lines, order.lines):
                shown.update(price=line.price, amount=line.amount)
            answer["amount"] = sum(line.amount for line in order.lines)
        return answer

    def ship(self) -> Any:
        """Take the pieces of an order from the stock."""
        order = self.shop.open_order(self.call.values.get("order"))
        taken = [
            taking
            for line in order.lines
            for taking in self._collect(line.item, line.count)
        ]
        order.state = OrderState.SHIPPED
        return {"taken": taken}

    def _collect(self, item: str, wanted: int) -> list[dict[str, Any]]:
        """Take pieces of an item from as many places as it needs."""
        have = self.shop.total(item)
        if have < wanted:
            raise Refusal("not-enough", item=item, have=have)
        places = self.shop.places_of(item)
        if self.call.step >= 14:
            places.sort(key=lambda place: self.shop.count(item, place))
        taken = []
        for place in places:
            count = min(wanted, self.shop.count(item, place))
            if count == 0:
                break
            self.shop.remove(item, place, count)
            taken.append({"item": item, "place": place, "count": count})
            wanted -= count
        return taken

    def cancel(self) -> Any:
        """Give up an order."""
        order = self.shop.open_order(self.call.values.get("order"))
        order.state = OrderState.CANCELLED
        return {"order": order.number}

    def return_(self) -> Any:
        """Put pieces of a shipped order back."""
        item = self.call.name("item")
        count = self.call.amount("count")
        place = self.call.name("place")
        order = self.shop.order(self.call.values.get("order"))
        if order.state is not OrderState.SHIPPED:
            raise Refusal("not-shipped", state=order.state.value)
        if count > order.left_to_return(item):
            raise Refusal("too-many", left=order.left_to_return(item))
        self.shop.put(place, [Line(item, count)])
        order.returned[item] = order.returned.get(item, 0) + count
        return {"left": order.left_to_return(item)}

    def needed(self) -> Any:
        """Tell what must be bought for the open orders and the minimums."""
        wanted = {
            line.item for order in self.shop.orders.values() for line in order.lines
        }
        answer = []
        for item in sorted(wanted | set(self.shop.minimums)):
            minimum = self.shop.minimums.get(item, 0)
            buy = self.shop.ordered(item) + minimum - self.shop.total(item)
            if buy > 0:
                orders = [order.number for order in self.shop.open_orders_with(item)]
                answer.append({"item": item, "buy": buy, "orders": orders})
        return answer

    # %% kits

    def recipe(self) -> Any:
        """Set what a kit consists of."""
        kit = self.call.name("kit")
        lines = self.call.lines("parts")

        def check(line: Line) -> None:
            if line.item == kit:
                raise Refusal("own-part")

        each_entry(lines, check)
        self.shop.recipes[kit] = joined(lines)
        return {"kit": kit, "parts": len(self.shop.recipes[kit])}

    def build(self) -> Any:
        """Make kits from their parts at one place."""
        kit = self.call.name("kit")
        place = self.call.name("place")
        count = self.call.amount("count")
        if kit not in self.shop.recipes:
            raise Refusal("no-recipe")
        for part in self.shop.recipes[kit]:
            wanted = part.count * count
            have = self.shop.count(part.item, place)
            if have < wanted:
                raise Refusal("not-enough", item=part.item, have=have)
            self.shop.remove(part.item, place, wanted)
        self.shop.put(place, [Line(kit, count)])
        return {"count": self.shop.count(kit, place)}


Command = Callable[[Commands], Any]

QUESTIONS: dict[str, Command] = {
    "stock": Commands.stock,
    "place": Commands.place,
    "items": Commands.items,
    "show-order": Commands.show_order,
    "needed": Commands.needed,
}
"""The commands that only ask."""

CHANGES: dict[str, Command] = {
    "receive": Commands.receive,
    "take": Commands.take,
    "move": Commands.move,
    "delivery": Commands.delivery,
    "order": Commands.order,
    "ship": Commands.ship,
    "cancel": Commands.cancel,
    "minimum": Commands.minimum,
    "price": Commands.price,
    "limit": Commands.limit,
    "return": Commands.return_,
    "recipe": Commands.recipe,
    "build": Commands.build,
    "close-place": Commands.close_place,
    "discount": Commands.discount,
}
"""The commands that change what the shop keeps."""
