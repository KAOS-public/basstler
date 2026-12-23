"""The commands of the program: each takes the stock and a request."""

from functools import partial

from entries import joined
from fields import (
    AMOUNT,
    AMOUNT_OR_ZERO,
    AS_GIVEN,
    NAME,
    PERCENT,
    list_of,
    read_fields,
)
from stock import PlaceFull


def receive(stock, request):
    count = stock.add(request["item"], request["place"], request["count"])
    return {"ok": {"count": count}}


def not_enough(have, **which):
    return {"error": "not-enough", **which, "have": have}


def take(stock, request):
    item, place, count = request["item"], request["place"], request["count"]
    have = stock.count_at(item, place)
    if have < count:
        return not_enough(have)
    return {"ok": {"count": stock.remove(item, place, count)}}


def move(stock, request):
    item, source, target = request["item"], request["from"], request["to"]
    count = request["count"]
    # Checked first: this error wins over not-enough.
    if source == target:
        return {"error": "same-place"}
    have = stock.count_at(item, source)
    if have < count:
        return not_enough(have)
    left = stock.remove(item, source, count)
    arrived = stock.add(item, target, count)
    return {"ok": {"from": left, "to": arrived}}


def close_place(stock, request):
    place, target = request["place"], request["to"]
    if place == target:
        return {"error": "same-place"}
    moved = stock.close_place(place, target)
    return {"ok": {"moved": listed(moved, "item", "count")}}


def delivery(stock, request):
    pieces = 0
    for entry in request["lines"]:
        stock.add(entry["item"], request["place"], entry["count"])
        pieces += entry["count"]
    return {"ok": {"pieces": pieces}}


def order(stock, request):
    customer, lines = request["customer"], request["lines"]
    number = stock.orders.add(customer, lines, stock.cost_of)
    return {"ok": {"order": number}}


def unknown_order():
    return {"error": "unknown-order"}


def with_total(found):
    """Return the order with the amount of the whole order."""
    return {**found, "amount": sum(line["amount"] for line in found["lines"])}


def show_order(stock, request):
    number = request["order"]
    found = stock.orders.find(number)
    if found is None:
        return unknown_order()
    return {"ok": {"order": number, **with_total(found)}}


def why_not_in_state(found, state, error):
    """Return the error if there is no order or it is not in the state, else None."""
    if found is None:
        return unknown_order()
    if found["state"] != state:
        return {"error": error, "state": found["state"]}
    return None


def why_not_open(found):
    """Return the error if there is no order or it is not open, else None."""
    return why_not_in_state(found, "open", "not-open")


def why_not_enough(lines, have_of):
    """Return the error of the first line that asks for too much, else None.

    have_of(item) says how many pieces of the item there are to take from.
    """
    for line in lines:
        have = have_of(line["item"])
        if have < line["count"]:
            return not_enough(have, item=line["item"])
    return None


def take_lines(stock, lines):
    """Take all pieces of the lines and return what was taken, in that order."""
    return [
        {"item": line["item"], "place": place, "count": count}
        for line in lines
        for place, count in stock.draw(line["item"], line["count"])
    ]


def ship(stock, request):
    number = request["order"]
    found = stock.orders.find(number)
    # All lines are checked before the first piece is taken.
    error = why_not_open(found) or why_not_enough(found["lines"], stock.total_of)
    if error:
        return error
    stock.orders.set_state(number, "shipped")
    return {"ok": {"taken": take_lines(stock, found["lines"])}}


def cancel(stock, request):
    number = request["order"]
    error = why_not_open(stock.orders.find(number))
    if error:
        return error
    stock.orders.set_state(number, "cancelled")
    return {"ok": {"order": number}}


def return_goods(stock, request):
    number, item, count = request["order"], request["item"], request["count"]
    found = stock.orders.find(number)
    error = why_not_in_state(found, "shipped", "not-shipped")
    if error:
        return error
    left = stock.orders.returnable(number, item)
    if count > left:
        return {"error": "too-many", "left": left}
    stock.add(item, request["place"], count)
    stock.orders.add_return(number, item, count)
    return {"ok": {"left": left - count}}


def recipe(stock, request):
    kit, parts = request["kit"], joined(request["parts"])
    if any(part["item"] == kit for part in parts):
        return {"error": "own-part"}
    stock.set_recipe(kit, parts)
    return {"ok": {"kit": kit, "parts": len(parts)}}


def build(stock, request):
    kit, place, count = request["kit"], request["place"], request["count"]
    parts = stock.recipe_of(kit)
    if parts is None:
        return {"error": "no-recipe"}
    needed = [{**part, "count": part["count"] * count} for part in parts]
    # All parts are checked before the first piece is taken.
    error = why_not_enough(needed, partial(stock.count_at, place=place))
    if error:
        return error
    for part in needed:
        stock.remove(part["item"], place, part["count"])
    # After the parts: the room they leave is there for the kits.
    return {"ok": {"count": stock.add(kit, place, count)}}


def listed(pairs, name_key, count_key):
    """Turn (name, count) pairs into the objects of an answer."""
    return [{name_key: name, count_key: count} for name, count in pairs]


def report_stock(stock, request):
    item = request["item"]
    places = listed(stock.places_of(item), "place", "count")
    return {"ok": {"total": stock.total_of(item), "places": places}}


def report_place(stock, request):
    return {"ok": listed(stock.items_at(request["place"]), "item", "count")}


def report_items(stock, request):
    return {"ok": listed(stock.totals(), "item", "total")}


def needed(stock, request):
    numbers = stock.orders.open_numbers()
    shopping = [
        {"item": item, "buy": buy, "orders": numbers.get(item, [])}
        for item, buy in sorted(stock.shortages().items())
    ]
    return {"ok": shopping}


def minimum(stock, request):
    item, count = request["item"], request["count"]
    stock.set_minimum(item, count)
    return {"ok": {"item": item, "minimum": count}}


def price(stock, request):
    item, cents = request["item"], request["price"]
    stock.set_price(item, cents)
    return {"ok": {"item": item, "price": cents}}


def discount(stock, request):
    item, least, percent = request["item"], request["from"], request["percent"]
    stock.set_discount(item, least, percent)
    return {"ok": {"item": item, "from": least, "percent": percent}}


def limit(stock, request):
    place, count = request["place"], request["count"]
    stock.set_limit(place, count)
    return {"ok": {"place": place, "limit": count}}


def undo(stock, request):
    command = stock.history.undo()
    if command is None:
        return {"error": "nothing-to-undo"}
    return {"ok": {"undone": command}}


def redo(stock, request):
    command = stock.history.redo()
    if command is None:
        return {"error": "nothing-to-redo"}
    return {"ok": {"redone": command}}


# What a command does to what the program keeps. Each call of one that CHANGES,
# if answered with ok, is one change that undo takes back and redo brings back.
CHANGES = True
LEAVES = False  # it only asks, or it is undo or redo

# The entries of a list of items with their counts.
ITEM_LINES = list_of({"item": NAME, "count": AMOUNT})

# Each command with its fields, in the order of its description: the first wrong
# one is reported.
COMMANDS = {
    "receive": (receive, {"item": NAME, "place": NAME, "count": AMOUNT}, CHANGES),
    "take": (take, {"item": NAME, "place": NAME, "count": AMOUNT}, CHANGES),
    "move": (
        move,
        {"item": NAME, "from": NAME, "to": NAME, "count": AMOUNT},
        CHANGES,
    ),
    "close-place": (close_place, {"place": NAME, "to": NAME}, CHANGES),
    "delivery": (delivery, {"place": NAME, "lines": ITEM_LINES}, CHANGES),
    "order": (order, {"customer": NAME, "lines": ITEM_LINES}, CHANGES),
    "show-order": (show_order, {"order": AS_GIVEN}, LEAVES),
    "ship": (ship, {"order": AS_GIVEN}, CHANGES),
    "cancel": (cancel, {"order": AS_GIVEN}, CHANGES),
    "return": (
        return_goods,
        {"order": AS_GIVEN, "item": NAME, "count": AMOUNT, "place": NAME},
        CHANGES,
    ),
    "stock": (report_stock, {"item": NAME}, LEAVES),
    "place": (report_place, {"place": NAME}, LEAVES),
    "items": (report_items, {}, LEAVES),
    "needed": (needed, {}, LEAVES),
    "minimum": (minimum, {"item": NAME, "count": AMOUNT_OR_ZERO}, CHANGES),
    "price": (price, {"item": NAME, "price": AMOUNT_OR_ZERO}, CHANGES),
    "discount": (
        discount,
        {"item": NAME, "from": AMOUNT, "percent": PERCENT},
        CHANGES,
    ),
    "limit": (limit, {"place": NAME, "count": AMOUNT}, CHANGES),
    "recipe": (recipe, {"kit": NAME, "parts": ITEM_LINES}, CHANGES),
    "build": (build, {"kit": NAME, "place": NAME, "count": AMOUNT}, CHANGES),
    "undo": (undo, {}, LEAVES),
    "redo": (redo, {}, LEAVES),
}


def run_checked(stock, request, command, fields):
    """Run the command on the request once all its fields are right."""
    values, error = read_fields(request, fields)
    if error:
        return error
    try:
        return command(stock, {**request, **values})
    except PlaceFull as full:
        return {"error": "place-full", "room": full.room}


def with_low(reply, newly_low):
    """Add the names of the items that have become low, if there are any."""
    if not newly_low:
        return reply
    return {**reply, "low": sorted(newly_low)}


def answer(stock, request):
    """Carry out one request and return the answer to it."""
    do = request.get("do")
    # A list or an object cannot be looked up in a dict, so check the type first.
    if not isinstance(do, str) or do not in COMMANDS:
        return {"error": "unknown-command"}
    command, fields, effect = COMMANDS[do]
    low_before = stock.low_items()
    reply = run_checked(stock, request, command, fields)
    if "ok" not in reply:
        stock.history.rollback()  # an error changes nothing at all
        return reply
    if effect == CHANGES:
        stock.history.commit(do)
    return with_low(reply, stock.low_items() - low_before)
