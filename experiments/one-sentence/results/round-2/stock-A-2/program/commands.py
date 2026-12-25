"""Turns one request object into one answer object."""
from functools import partial
from typing import Callable, NamedTuple

from amounts import read_count, read_minimum_count, read_percent
from discounts import Discount, line_amount
from fields import read_fields
from lists import each_line, join_lines, list_of
from names import read_name
from orders import read_order_number
from refusal import Refusal
from stock import NotEnough


class SamePlace(Refusal):
    """Pieces are to be moved to the place where they are."""

    error = "same-place"


def check_apart(source, target):
    """Raise SamePlace if pieces would be moved to where they are."""
    if source == target:
        raise SamePlace


def item_counts(items):
    """Return the answer's list for (item, count) pairs."""
    return [{"item": item, "count": count} for item, count in items]


def receive(store, request):
    count = store.stock.add(request["item"], request["place"],
                            request["count"])
    return {"ok": {"count": count}}


def take(store, request):
    count = store.stock.remove(request["item"], request["place"],
                               request["count"])
    return {"ok": {"count": count}}


def move(store, request):
    item, source, target = request["item"], request["from"], request["to"]
    check_apart(source, target)
    left = store.stock.remove(item, source, request["count"])
    arrived = store.stock.add(item, target, request["count"])
    return {"ok": {"from": left, "to": arrived}}


def close_place(store, request):
    place, target = request["place"], request["to"]
    check_apart(place, target)
    moved = store.stock.move_all(place, target)
    store.limits.set(place, 0)
    return {"ok": {"moved": item_counts(moved)}}


def deliver(store, request):
    place, lines = request["place"], request["lines"]
    each_line(lines, lambda line: store.stock.add(line["item"], place,
                                                  line["count"]))
    return {"ok": {"pieces": sum(line["count"] for line in lines)}}


def report_stock(store, request):
    places = store.stock.places_of(request["item"])
    return {"ok": {
        "total": sum(count for _, count in places),
        "places": [{"place": place, "count": count} for place, count in places],
    }}


def report_place(store, request):
    return {"ok": item_counts(store.stock.items_at(request["place"]))}


def report_items(store, request):
    return {"ok": [{"item": item, "total": total}
                   for item, total in store.stock.totals()]}


def report_needed(store, request):
    return {"ok": [{"item": item, "buy": buy,
                    "orders": store.orders.open_numbers(item)}
                   for item, buy in sorted(store.shortages().items())]}


def place_order(store, request):
    number = store.orders.add(request["customer"], request["lines"],
                              store.prices.get, store.discounts.get)
    return {"ok": {"order": number}}


def priced_line(item, count, price, discount):
    return {"item": item, "count": count, "price": price,
            "amount": line_amount(count, price, discount)}


def show_order(store, request):
    number = request["order"]
    order = store.orders.find(number)
    lines = [priced_line(item, count, order.prices[item],
                         order.discounts[item])
             for item, count in order.counts.items()]
    return {"ok": {
        "order": number,
        "customer": order.customer,
        "state": order.state,
        "lines": lines,
        "amount": sum(line["amount"] for line in lines),
    }}


def ship(store, request):
    number = request["order"]
    order = store.orders.find_open(number)
    taken = [{"item": item, "place": place, "count": pieces}
             for item, count in order.counts.items()
             for place, pieces in store.stock.remove_across_places(item, count)]
    store.orders.set_state(number, "shipped")
    return {"ok": {"taken": taken}}


def cancel(store, request):
    number = request["order"]
    store.orders.find_open(number)
    store.orders.set_state(number, "cancelled")
    return {"ok": {"order": number}}


def return_goods(store, request):
    item, count = request["item"], request["count"]
    left = store.orders.take_back(request["order"], item, count)
    store.stock.add(item, request["place"], count)
    return {"ok": {"left": left}}


def set_minimum(store, request):
    item, count = request["item"], request["count"]
    store.minimums.set(item, count)
    return {"ok": {"item": item, "minimum": count}}


def set_price(store, request):
    item, price = request["item"], request["price"]
    store.prices.set(item, price)
    return {"ok": {"item": item, "price": price}}


def set_discount(store, request):
    item, fewest = request["item"], request["from"]
    percent = request["percent"]
    store.discounts.set(item, Discount(fewest, percent))
    return {"ok": {"item": item, "from": fewest, "percent": percent}}


def set_limit(store, request):
    place, count = request["place"], request["count"]
    store.limits.set(place, count)
    return {"ok": {"place": place, "limit": count}}


def set_recipe(store, request):
    kit, parts = request["kit"], join_lines(request["parts"])
    store.recipes.set(kit, parts)
    return {"ok": {"kit": kit, "parts": len(parts)}}


def take_part(stock, item, place, count):
    """Remove a part of a kit. A NotEnough raised here also names the item."""
    try:
        stock.remove(item, place, count)
    except NotEnough as refusal:
        refusal.details["item"] = item
        raise


def build(store, request):
    kit, place, count = request["kit"], request["place"], request["count"]
    for item, per_kit in store.recipes.find(kit).items():
        take_part(store.stock, item, place, per_kit * count)
    return {"ok": {"count": store.stock.add(kit, place, count)}}


def undo(store, request):
    return {"ok": {"undone": store.history.undo()}}


def redo(store, request):
    return {"ok": {"redone": store.history.redo()}}


class Command(NamedTuple):
    handler: Callable
    # Each field of the request with the function that reads it, in the order of
    # the command's description.
    fields: dict
    # Whether a call answered with `ok` is a change that `undo` can take back.
    # Whatever such a call alters must be noted in the history. To be made again
    # by `redo`, its handler is called once more with the same fields, so it must
    # then do the same if everything kept is as it was before the first call.
    is_change: bool


# The fields of the commands that change what one place holds.
ONE_PLACE_FIELDS = {"item": read_name, "place": read_name, "count": read_count}

# The fields of the commands about one existing order.
ORDER_FIELDS = {"order": read_order_number}

# The fields of each entry in a list of pieces, as in a delivery or an order.
ITEM_LINE_FIELDS = {"item": read_name, "count": read_count}

COMMANDS = {
    "receive": Command(receive, ONE_PLACE_FIELDS, is_change=True),
    "take": Command(take, ONE_PLACE_FIELDS, is_change=True),
    "move": Command(move, {"item": read_name, "from": read_name,
                           "to": read_name, "count": read_count},
                    is_change=True),
    "close-place": Command(close_place, {"place": read_name, "to": read_name},
                           is_change=True),
    "delivery": Command(deliver, {"place": read_name,
                                  "lines": list_of(ITEM_LINE_FIELDS)},
                        is_change=True),
    "stock": Command(report_stock, {"item": read_name}, is_change=False),
    "place": Command(report_place, {"place": read_name}, is_change=False),
    "items": Command(report_items, {}, is_change=False),
    "needed": Command(report_needed, {}, is_change=False),
    "order": Command(place_order, {"customer": read_name,
                                   "lines": list_of(ITEM_LINE_FIELDS)},
                     is_change=True),
    "show-order": Command(show_order, ORDER_FIELDS, is_change=False),
    "ship": Command(ship, ORDER_FIELDS, is_change=True),
    "cancel": Command(cancel, ORDER_FIELDS, is_change=True),
    # The order number is read last: one that is no number counts as unknown,
    # which is only said once the other fields are right.
    "return": Command(return_goods,
                      {"item": read_name, "count": read_count,
                       "place": read_name, **ORDER_FIELDS},
                      is_change=True),
    "undo": Command(undo, {}, is_change=False),
    "redo": Command(redo, {}, is_change=False),
    "minimum": Command(set_minimum,
                       {"item": read_name, "count": read_minimum_count},
                       is_change=True),
    "price": Command(set_price, {"item": read_name, "price": read_count},
                     is_change=True),
    "discount": Command(set_discount,
                        {"item": read_name, "from": read_count,
                         "percent": read_percent},
                        is_change=True),
    "limit": Command(set_limit, {"place": read_name, "count": read_count},
                     is_change=True),
    "recipe": Command(set_recipe, {"kit": read_name,
                                   "parts": list_of(ITEM_LINE_FIELDS)},
                      is_change=True),
    "build": Command(build, {"kit": read_name, "place": read_name,
                             "count": read_count},
                     is_change=True),
}


def find_command(request):
    """Return the COMMANDS entry named by the request's `do`, or None."""
    if not isinstance(request, dict):
        return None
    name = request.get("do")
    if not isinstance(name, str):
        return None
    return COMMANDS.get(name)


def run(command, store, request):
    """Read the command's fields from the request and return its answer.

    A change that is made is recorded in the history.
    """
    try:
        fields = read_fields(request, command.fields)
        result = command.handler(store, fields)
    except Refusal as refusal:
        return refusal.answer()
    if command.is_change:
        store.history.record(request["do"],
                             partial(command.handler, store, fields))
    return result


def add_low_warning(result, newly_low):
    """Name in the answer the items that have become low, if there are any."""
    if newly_low:
        result["low"] = sorted(newly_low)


def answer(store, request):
    command = find_command(request)
    if command is None:
        return {"error": "unknown-command"}
    low_before = store.low_items()
    result = run(command, store, request)
    if "error" in result:
        store.history.roll_back()
        return result
    add_low_warning(result, store.low_items() - low_before)
    return result
