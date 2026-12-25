"""The commands of the program: each turns a request into an answer."""

from functools import partial
from typing import Callable, NamedTuple

from amounts import clean_amount
from fields import Kind, ListOf, carry_out, check_fields
from joining import join_lines
from names import clean_name
from stock import PlaceFull


def refuse_if_full(run, shop, request):
    """Run the command, answering place-full if it overfills a place."""
    try:
        return run(shop, request)
    except PlaceFull as full:
        return {"error": "place-full", "room": full.room}


def receive(shop, request):
    count = shop.stock.add(request["item"], request["place"], request["count"])
    return {"ok": {"count": count}}


def delivery(shop, request):
    place, lines = request["place"], request["lines"]

    def receive_line(line):
        # Refused here, so that the answer gets the number of the line.
        return refuse_if_full(receive, shop, {**line, "place": place})

    error = carry_out(lines, receive_line)
    if error:
        return error
    return {"ok": {"pieces": sum(line["count"] for line in lines)}}


def not_enough(have):
    return {"error": "not-enough", "have": have}


def take(shop, request):
    item, place, count = request["item"], request["place"], request["count"]
    have = shop.stock.count(item, place)
    if have < count:
        return not_enough(have)
    return {"ok": {"count": shop.stock.remove(item, place, count)}}


def same_place():
    return {"error": "same-place"}


def move(shop, request):
    item, count = request["item"], request["count"]
    source, target = request["from"], request["to"]
    if source == target:
        return same_place()
    have = shop.stock.count(item, source)
    if have < count:
        return not_enough(have)
    left = shop.stock.remove(item, source, count)
    arrived = shop.stock.add(item, target, count)
    return {"ok": {"from": left, "to": arrived}}


def close_place(shop, request):
    place, target = request["place"], request["to"]
    if place == target:
        return same_place()
    moved = shop.stock.close_place(place, target)
    return {"ok": {"moved": listed(moved, "item", "count")}}


def minimum(shop, request):
    item, count = request["item"], request["count"]
    shop.stock.set_minimum(item, count)
    return {"ok": {"item": item, "minimum": count}}


def limit(shop, request):
    place, count = request["place"], request["count"]
    shop.stock.set_limit(place, count)
    return {"ok": {"place": place, "limit": count}}


def price(shop, request):
    item, cents = request["item"], request["price"]
    shop.prices.set(item, cents)
    return {"ok": {"item": item, "price": cents}}


def discount(shop, request):
    item, lowest_count = request["item"], request["from"]
    percent = request["percent"]
    shop.discounts.set(item, lowest_count, percent)
    return {"ok": {"item": item, "from": lowest_count, "percent": percent}}


def listed(pairs, name_field, count_field):
    return [{name_field: name, count_field: count} for name, count in pairs]


def report_stock(shop, request):
    places = shop.stock.places(request["item"])
    total = sum(count for _, count in places)
    return {"ok": {"total": total, "places": listed(places, "place", "count")}}


def report_place(shop, request):
    return {"ok": listed(shop.stock.items_at(request["place"]), "item", "count")}


def report_items(shop, request):
    return {"ok": listed(shop.stock.totals(), "item", "total")}


def report_needed(shop, request):
    numbers = shop.orders.open_numbers()
    needed = [
        {"item": item, "buy": buy, "orders": numbers.get(item, [])}
        for item, buy in shop.shortages()
    ]
    return {"ok": needed}


def order(shop, request):
    customer, lines = request["customer"], request["lines"]
    number = shop.orders.add(
        customer, lines, shop.prices.of, shop.discounts.percent_for
    )
    return {"ok": {"order": number}}


def on_known_order(run):
    """Make a command of run(shop, request, order), for the order in the request."""

    def command(shop, request):
        found = shop.orders.find(request.get("order"))
        if found is None:
            return {"error": "unknown-order"}
        return run(shop, request, found)

    return command


def on_order_in_state(state, error, run):
    """Like on_known_order, for a command that only orders in this state allow.

    An order in another state is answered with the error and that state.
    """

    def run_if_in_state(shop, request, found):
        if found["state"] != state:
            return {"error": error, "state": found["state"]}
        return run(shop, request, found)

    return on_known_order(run_if_in_state)


on_open_order = partial(on_order_in_state, "open", "not-open")
on_shipped_order = partial(on_order_in_state, "shipped", "not-shipped")


def show_order(shop, request, found):
    number = request["order"]
    lines = [line._asdict() for line in found["lines"]]
    amount = sum(line.amount for line in found["lines"])
    return {"ok": {"order": number, **found, "lines": lines, "amount": amount}}


def first_shortage(needed, held):
    """Return the error for the first (item, count) that is not held, else None.

    held(item) gives how many pieces of the item there are to take from.
    """
    for item, count in needed:
        have = held(item)
        if have < count:
            return {**not_enough(have), "item": item}
    return None


def draw_lines(stock, lines):
    """Take the pieces of all lines and list them in the order of taking."""
    return [
        {"item": line.item, "place": place, "count": part}
        for line in lines
        for place, part in stock.draw(line.item, line.count)
    ]


def ship(shop, request, found):
    needed = [(line.item, line.count) for line in found["lines"]]
    error = first_shortage(needed, shop.stock.total)
    if error:
        return error
    shop.orders.set_state(request["order"], "shipped")
    return {"ok": {"taken": draw_lines(shop.stock, found["lines"])}}


def cancel(shop, request, found):
    number = request["order"]
    shop.orders.set_state(number, "cancelled")
    return {"ok": {"order": number}}


def return_goods(shop, request, found):
    number, item, count = request["order"], request["item"], request["count"]
    left = shop.orders.returnable(number, item)
    if count > left:
        return {"error": "too-many", "left": left}
    shop.orders.take_back_pieces(number, item, count)
    shop.stock.add(item, request["place"], count)
    return {"ok": {"left": left - count}}


def recipe(shop, request):
    kit, parts = request["kit"], join_lines(request["parts"])
    if any(item == kit for item, _ in parts):
        return {"error": "own-part"}
    shop.recipes.set(kit, parts)
    return {"ok": {"kit": kit, "parts": len(parts)}}


def build(shop, request):
    kit, place, count = request["kit"], request["place"], request["count"]
    parts = shop.recipes.of(kit)
    if parts is None:
        return {"error": "no-recipe"}
    needed = [(item, per_kit * count) for item, per_kit in parts]
    error = first_shortage(needed, partial(shop.stock.count, place=place))
    if error:
        return error
    # The parts go first: that makes room for the kits in a place with a limit.
    for item, pieces in needed:
        shop.stock.remove(item, place, pieces)
    return {"ok": {"count": shop.stock.add(kit, place, count)}}


def undo(shop, request):
    name = shop.history.undo()
    if name is None:
        return {"error": "nothing-to-undo"}
    return {"ok": {"undone": name}}


def redo(shop, request):
    name = shop.history.redo()
    if name is None:
        return {"error": "nothing-to-redo"}
    return {"ok": {"redone": name}}


NAME = Kind(clean_name, "bad-name")
AMOUNT = Kind(clean_amount, "bad-count")
AMOUNT_OR_NONE = Kind(partial(clean_amount, lowest=0), "bad-count")
PERCENT = Kind(partial(clean_amount, lowest=0, highest=100), "bad-count")


class Command(NamedTuple):
    """A command of the program."""

    # Gets the checked fields already cleaned. What it has written is taken back
    # if it answers with an error.
    run: Callable
    fields: dict  # the kind of each checked field, in the order of description
    changes: bool  # whether an ok answer is a new change, which undo can take back


ITEM_AT_PLACE = {"item": NAME, "place": NAME, "count": AMOUNT}
LINES = ListOf({"item": NAME, "count": AMOUNT})

COMMANDS = {
    "receive": Command(receive, ITEM_AT_PLACE, changes=True),
    "delivery": Command(delivery, {"place": NAME, "lines": LINES}, changes=True),
    "take": Command(take, ITEM_AT_PLACE, changes=True),
    "move": Command(
        move, {"item": NAME, "from": NAME, "to": NAME, "count": AMOUNT}, changes=True
    ),
    "close-place": Command(close_place, {"place": NAME, "to": NAME}, changes=True),
    "minimum": Command(
        minimum, {"item": NAME, "count": AMOUNT_OR_NONE}, changes=True
    ),
    "limit": Command(limit, {"place": NAME, "count": AMOUNT}, changes=True),
    "price": Command(price, {"item": NAME, "price": AMOUNT}, changes=True),
    "discount": Command(
        discount, {"item": NAME, "from": AMOUNT, "percent": PERCENT}, changes=True
    ),
    "stock": Command(report_stock, {"item": NAME}, changes=False),
    "place": Command(report_place, {"place": NAME}, changes=False),
    "items": Command(report_items, {}, changes=False),
    "needed": Command(report_needed, {}, changes=False),
    "order": Command(order, {"customer": NAME, "lines": LINES}, changes=True),
    # These commands check the number themselves: that takes the orders.
    "show-order": Command(on_known_order(show_order), {}, changes=False),
    "ship": Command(on_open_order(ship), {}, changes=True),
    "cancel": Command(on_open_order(cancel), {}, changes=True),
    "return": Command(
        on_shipped_order(return_goods),
        {"item": NAME, "count": AMOUNT, "place": NAME},
        changes=True,
    ),
    "recipe": Command(recipe, {"kit": NAME, "parts": LINES}, changes=True),
    "build": Command(
        build, {"kit": NAME, "place": NAME, "count": AMOUNT}, changes=True
    ),
    # Neither is a new change: that would end what redo can bring back.
    "undo": Command(undo, {}, changes=False),
    "redo": Command(redo, {}, changes=False),
}


def run_checked(command, fields, shop, request):
    """Run the command on clean fields, or report the first wrong one."""
    cleaned, error = check_fields(fields, request)
    if error:
        return error
    return refuse_if_full(command, shop, {**request, **cleaned})


def warn_of_low_stock(reply, newly_low):
    """Name the items that have become low, if any, beside the ok answer."""
    if not newly_low:
        return reply
    return {**reply, "low": sorted(newly_low)}


def answer(shop, request):
    do = request.get("do")
    if not isinstance(do, str) or do not in COMMANDS:
        return {"error": "unknown-command"}
    command = COMMANDS[do]
    low_before = shop.low_items()
    reply = run_checked(command.run, command.fields, shop, request)
    if "error" in reply:
        shop.history.rollback()
        return reply
    if command.changes:
        shop.history.commit(do)
    return warn_of_low_stock(reply, shop.low_items() - low_before)
