"""The commands: each turns a request object into an answer object."""

from functools import partial

from counts import joined_by_item, read_count
from fields import for_each_entry, list_of, with_fields_read
from names import read_name
from stock import Refused


def receive(shop, request):
    count = shop.stock.receive(
        request["item"], request["place"], request["count"])
    return {"ok": {"count": count}}


def delivery(shop, request):
    def receive_entry(entry):
        shop.stock.receive(entry["item"], request["place"], entry["count"])
        return entry["count"]

    pieces = sum(for_each_entry(request["lines"], receive_entry))
    return {"ok": {"pieces": pieces}}


def take(shop, request):
    count = shop.stock.take(
        request["item"], request["place"], request["count"])
    return {"ok": {"count": count}}


def move(shop, request):
    left, arrived = shop.stock.move(
        request["item"], request["from"], request["to"], request["count"])
    return {"ok": {"from": left, "to": arrived}}


def close_place(shop, request):
    moved = shop.stock.move_all(request["place"], request["to"])
    shop.limits.remove(request["place"])
    return {"ok": {"moved": [
        {"item": item, "count": count} for item, count in moved]}}


def stock_of(shop, request):
    places = shop.stock.places_of(request["item"])
    return {"ok": {
        "total": shop.stock.total(request["item"]),
        "places": [{"place": place, "count": count} for place, count in places],
    }}


def place_contents(shop, request):
    items = shop.stock.items_at(request["place"])
    return {"ok": [{"item": item, "count": count} for item, count in items]}


def all_items(shop, request):
    return {"ok": [
        {"item": item, "total": total} for item, total in shop.stock.totals()]}


def needed(shop, request):
    return {"ok": [
        {"item": item, "buy": buy,
         "orders": shop.orders.open_numbers_with(item)}
        for item, buy in sorted(shop.minimums.shortages().items())]}


def order(shop, request):
    lines = [(entry["item"], entry["count"]) for entry in request["lines"]]
    number = shop.orders.add(request["customer"], lines)
    return {"ok": {"order": number}}


def show_order(shop, request):
    number = request.get("order")
    found = shop.orders.get(number)
    return {"ok": {
        "order": number,
        "customer": found.customer,
        "state": found.state,
        "lines": [_shown_line(line) for line in found.lines],
        "amount": found.amount,
    }}


def _shown_line(line):
    return {"item": line.item, "count": line.count, "price": line.price,
            "amount": line.amount}


def ship(shop, request):
    number = request.get("order")
    taken = []
    for line in shop.orders.get_open(number).lines:
        taken += [
            {"item": line.item, "place": place, "count": part}
            for place, part in shop.stock.take_from_places(
                line.item, line.count)]
    shop.orders.close(number, "shipped")
    return {"ok": {"taken": taken}}


def cancel(shop, request):
    number = request.get("order")
    shop.orders.close(number, "cancelled")
    return {"ok": {"order": number}}


def return_goods(shop, request):
    left = shop.orders.add_return(
        request.get("order"), request["item"], request["count"])
    # Last, as a full place is reported only if nothing else is wrong.
    shop.stock.receive(request["item"], request["place"], request["count"])
    return {"ok": {"left": left}}


def recipe(shop, request):
    def read_part(entry):
        if entry["item"] == request["kit"]:
            raise Refused("own-part")
        return entry["item"], entry["count"]

    parts = joined_by_item(for_each_entry(request["parts"], read_part))
    shop.kits.set_recipe(request["kit"], parts)
    return {"ok": {"kit": request["kit"], "parts": len(parts)}}


def build(shop, request):
    kit, place, count = request["kit"], request["place"], request["count"]
    for item, in_one_kit in shop.kits.parts_of(kit):
        _take_part(shop.stock, item, place, in_one_kit * count)
    # After the parts have left, as they make room for the kits.
    return {"ok": {"count": shop.stock.receive(kit, place, count)}}


def _take_part(stock, item, place, needed):
    """Take the pieces of a part, naming the item if the place holds too few."""
    have = stock.count_at(item, place)
    if have < needed:
        raise Refused("not-enough", item=item, have=have)
    stock.take(item, place, needed)


def minimum(shop, request):
    shop.minimums.set(request["item"], request["count"])
    return {"ok": {"item": request["item"], "minimum": request["count"]}}


def price(shop, request):
    shop.prices.set(request["item"], request["price"])
    return {"ok": {"item": request["item"], "price": request["price"]}}


def discount(shop, request):
    item, least, percent = request["item"], request["from"], request["percent"]
    shop.discounts.set(item, least, percent)
    return {"ok": {"item": item, "from": least, "percent": percent}}


def limit(shop, request):
    shop.limits.set(request["place"], request["count"])
    return {"ok": {"place": request["place"], "limit": request["count"]}}


def undo(shop, request):
    command = shop.history.undo()
    if command is None:
        raise Refused("nothing-to-undo")
    return {"ok": {"undone": command}}


def redo(shop, request):
    command = shop.history.redo()
    if command is None:
        raise Refused("nothing-to-redo")
    return {"ok": {"redone": command}}


# Whether a command answered with ok is a new change: undo can take it back, and
# redo can then no longer bring back what was taken back before it.
CHANGE = True
NO_CHANGE = False  # it only asks, or it is undo or redo

# A list of which each entry says how many of an item.
ITEM_LINES = list_of(("item", read_name), ("count", read_count))

# Each command with its fields that are checked, in the order of its description,
# which decides the wrong field reported. Every field with a name, an amount or a
# list belongs here, with the function that reads it. Then CHANGE or NO_CHANGE.
COMMANDS = {
    "receive": (receive, (
        ("item", read_name), ("place", read_name), ("count", read_count)),
        CHANGE),
    "delivery": (delivery, (
        ("place", read_name),
        ("lines", ITEM_LINES)),
        CHANGE),
    "take": (take, (
        ("item", read_name), ("place", read_name), ("count", read_count)),
        CHANGE),
    "move": (move, (
        ("item", read_name), ("from", read_name), ("to", read_name),
        ("count", read_count)),
        CHANGE),
    "close-place": (close_place, (("place", read_name), ("to", read_name)),
        CHANGE),
    "stock": (stock_of, (("item", read_name),), NO_CHANGE),
    "place": (place_contents, (("place", read_name),), NO_CHANGE),
    "items": (all_items, (), NO_CHANGE),
    "needed": (needed, (), NO_CHANGE),
    "order": (order, (
        ("customer", read_name),
        ("lines", ITEM_LINES)),
        CHANGE),
    # An order number says which one, so it is looked up and not read here.
    "show-order": (show_order, (), NO_CHANGE),
    "ship": (ship, (), CHANGE),
    "cancel": (cancel, (), CHANGE),
    "return": (return_goods, (
        ("item", read_name), ("count", read_count), ("place", read_name)),
        CHANGE),
    "recipe": (recipe, (
        ("kit", read_name),
        ("parts", ITEM_LINES)),
        CHANGE),
    "build": (build, (
        ("kit", read_name), ("place", read_name), ("count", read_count)),
        CHANGE),
    "undo": (undo, (), NO_CHANGE),
    "redo": (redo, (), NO_CHANGE),
    "minimum": (minimum, (
        ("item", read_name), ("count", partial(read_count, least=0))),
        CHANGE),
    "price": (price, (("item", read_name), ("price", read_count)), CHANGE),
    "discount": (discount, (
        ("item", read_name), ("from", read_count),
        ("percent", partial(read_count, least=0, most=100))),
        CHANGE),
    "limit": (limit, (("place", read_name), ("count", read_count)), CHANGE),
}


def answer(shop, request):
    name = request.get("do")
    # A "do" that is a list or object cannot be looked up in a dict.
    command = COMMANDS.get(name) if isinstance(name, str) else None
    if command is None:
        return {"error": "unknown-command"}
    run, fields, is_change = command
    low_before = shop.minimums.low_items()
    try:
        answered = run(shop, with_fields_read(request, fields))
    except Refused as refused:
        shop.history.rollback()
        return refused.answer
    if is_change:
        shop.history.commit(name)
    return _with_warning(answered, shop.minimums.low_items() - low_before)


def _with_warning(answered, newly_low):
    """Return the ok answer, naming the items that the call made low."""
    if not newly_low:
        return answered
    return {**answered, "low": sorted(newly_low)}
