"""Turns one request line into the answer for it."""

import json
from collections import Counter

from fields import (
    list_of, read_count, read_count_or_none, read_name, read_percent,
    with_fields)
from refusal import Refused, each_line


def item_counts(entries):
    """Return item -> count, joining the entries that name the same item.

    The items are in the order in which they were first named.
    """
    counts = Counter()
    for entry in entries:
        counts[entry["item"]] += entry["count"]
    return counts


def counted_items(items):
    """Return the entries of an answer that lists (item, count) pairs."""
    return [{"item": item, "count": count} for item, count in items]


def require_two_places(source, target):
    """Raise Refused if pieces would go to the place they are already at."""
    if source == target:
        raise Refused("same-place")


def receive(shop, request):
    count = shop.stock.add(request["item"], request["place"], request["count"])
    return {"ok": {"count": count}}


def take(shop, request):
    count = shop.stock.take(request["item"], request["place"], request["count"])
    return {"ok": {"count": count}}


def move(shop, request):
    item, source, target = request["item"], request["from"], request["to"]
    require_two_places(source, target)
    left = shop.stock.take(item, source, request["count"])
    there = shop.stock.add(item, target, request["count"])
    return {"ok": {"from": left, "to": there}}


def close_place(shop, request):
    place, target = request["place"], request["to"]
    require_two_places(place, target)
    moved = shop.stock.move_all(place, target)
    # A limit of 0 is none, so the name can be used again like a new one.
    shop.stock.set_limit(place, 0)
    return {"ok": {"moved": counted_items(moved)}}


def delivery(shop, request):
    def receive_line(entry):
        shop.stock.add(entry["item"], request["place"], entry["count"])
        return entry["count"]

    return {"ok": {"pieces": sum(each_line(request["lines"], receive_line))}}


def report_stock(shop, request):
    places = shop.stock.places_of(request["item"])
    return {"ok": {
        "total": shop.stock.total(request["item"]),
        "places": [{"place": place, "count": count} for place, count in places],
    }}


def report_place(shop, request):
    items = shop.stock.items_at(request["place"])
    return {"ok": counted_items(items)}


def report_items(shop, request):
    return {"ok": [{"item": item, "total": total}
                   for item, total in shop.stock.totals()]}


def report_needed(shop, request):
    missing = shop.stock.missing(shop.orders.open_pieces())
    return {"ok": [
        {"item": item, "buy": buy, "orders": shop.orders.open_numbers(item)}
        for item, buy in sorted(missing.items())]}


def order(shop, request):
    counts = item_counts(request["lines"])
    number = shop.orders.add(
        request["customer"], counts, shop.prices.of,
        shop.discounts.percent_for)
    return {"ok": {"order": number}}


def show_order(shop, request):
    found = shop.orders.find(request.get("order"))
    lines = [{"item": item, "count": count, "price": price, "amount": amount}
             for item, count, price, amount in found.priced_lines()]
    return {"ok": {
        "order": request["order"],
        "customer": found.customer,
        "state": found.state,
        "lines": lines,
        "amount": sum(line["amount"] for line in lines),
    }}


def ship(shop, request):
    found = shop.orders.find_open(request.get("order"))
    # Every line is checked before the first piece is taken.
    for item, count in found.counts.items():
        shop.stock.require(item, count)
    taken = [{"item": item, "place": place, "count": part}
             for item, count in found.counts.items()
             for place, part in shop.stock.take_from_places(item, count)]
    shop.orders.set_state(found, "shipped")
    return {"ok": {"taken": taken}}


def cancel(shop, request):
    found = shop.orders.find_open(request.get("order"))
    shop.orders.set_state(found, "cancelled")
    return {"ok": {"order": request["order"]}}


def return_goods(shop, request):
    item, count = request["item"], request["count"]
    found = shop.orders.find_shipped(request.get("order"))
    left = shop.orders.take_back(found, item, count)
    # A full place refuses here; what was noted above is then rolled back.
    shop.stock.add(item, request["place"], count)
    return {"ok": {"left": left}}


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
    item, lowest = request["item"], request["from"]
    percent = request["percent"]
    shop.discounts.set(item, lowest, percent)
    return {"ok": {"item": item, "from": lowest, "percent": percent}}


def recipe(shop, request):
    kit, parts = request["kit"], item_counts(request["parts"])
    if kit in parts:
        raise Refused("own-part")
    shop.kits.set_recipe(kit, parts)
    return {"ok": {"kit": kit, "parts": len(parts)}}


def take_part(shop, item, place, count):
    """Take pieces for a kit; a refusal also names the item that is short."""
    try:
        shop.stock.take(item, place, count)
    except Refused as refused:
        refused.answer["item"] = item
        raise


def build(shop, request):
    kit, place, count = request["kit"], request["place"], request["count"]
    for item, per_kit in shop.kits.parts_of(kit).items():
        take_part(shop, item, place, per_kit * count)
    # A full place refuses here; the parts taken above are then rolled back.
    there = shop.stock.add(kit, place, count)
    return {"ok": {"count": there}}


def undo(shop, request):
    return {"ok": {"undone": shop.history.undo()}}


def redo(shop, request):
    return {"ok": {"redone": shop.history.redo()}}


# Whether a command changes what the program keeps. Each "ok" answer to one that
# does is one change for "undo" to take back. "undo" and "redo" only move such
# changes back and forth, so they make none of their own.
CHANGES, ONLY_READS, REPLAYS = True, False, False

# The reader of the lists that name items with their amounts.
read_item_lines = list_of({"item": read_name, "count": read_count})

# Each command with its fields that hold names, amounts or lists, each with the
# function that reads it, in the order of the command's description. Those
# fields are checked and put in stored form before the command runs. Last comes
# what the command does to the kept data.
COMMANDS = {
    "receive": (receive, {
        "item": read_name, "place": read_name, "count": read_count}, CHANGES),
    "take": (take, {
        "item": read_name, "place": read_name, "count": read_count}, CHANGES),
    "move": (move, {
        "item": read_name, "from": read_name, "to": read_name,
        "count": read_count}, CHANGES),
    "close-place": (close_place, {
        "place": read_name, "to": read_name}, CHANGES),
    "delivery": (delivery, {
        "place": read_name, "lines": read_item_lines}, CHANGES),
    "stock": (report_stock, {"item": read_name}, ONLY_READS),
    "place": (report_place, {"place": read_name}, ONLY_READS),
    "items": (report_items, {}, ONLY_READS),
    "needed": (report_needed, {}, ONLY_READS),
    "order": (order, {
        "customer": read_name, "lines": read_item_lines}, CHANGES),
    # "order" is no name, amount or list: the commands look it up themselves.
    "show-order": (show_order, {}, ONLY_READS),
    "ship": (ship, {}, CHANGES),
    "cancel": (cancel, {}, CHANGES),
    "return": (return_goods, {
        "item": read_name, "count": read_count, "place": read_name}, CHANGES),
    "minimum": (minimum, {
        "item": read_name, "count": read_count_or_none}, CHANGES),
    "price": (price, {"item": read_name, "price": read_count}, CHANGES),
    "discount": (discount, {
        "item": read_name, "from": read_count,
        "percent": read_percent}, CHANGES),
    "limit": (limit, {"place": read_name, "count": read_count}, CHANGES),
    "recipe": (recipe, {
        "kit": read_name, "parts": read_item_lines}, CHANGES),
    "build": (build, {
        "kit": read_name, "place": read_name, "count": read_count}, CHANGES),
    "undo": (undo, {}, REPLAYS),
    "redo": (redo, {}, REPLAYS),
}


def read_integer(digits):
    """Return the value of a JSON number written without point or exponent.

    int() refuses thousands of digits, which would spoil the whole line, so
    very long numbers become floats: no field accepts those.
    """
    return int(digits) if len(digits) <= 100 else float(digits)


def parse(line):
    """Return the request object of the line, or an empty one if it has none."""
    try:
        request = json.loads(line, parse_int=read_integer)
    except ValueError:
        return {}
    return request if isinstance(request, dict) else {}


def with_warning(result, newly_low):
    """Return the answer, naming the items that have just become low."""
    return {**result, "low": sorted(newly_low)} if newly_low else result


def answer(shop, line):
    """Return the answer to the line. A refused call changes nothing."""
    request = parse(line)
    name = request.get("do")
    if not isinstance(name, str) or name not in COMMANDS:
        return {"error": "unknown-command"}
    command, readers, changes = COMMANDS[name]
    low_before = shop.low_items()
    try:
        result = command(shop, with_fields(request, readers))
    except Refused as refused:
        shop.history.roll_back()
        return refused.answer
    if changes:
        shop.history.commit(name)
    return with_warning(result, shop.low_items() - low_before)
