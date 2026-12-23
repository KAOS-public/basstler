"""Turns one request into one answer.

Every command is a function taking the stock and the request and returning
the answer. To add a command, write its function and list it in COMMANDS,
together with its fields (see fields.py) and whether it changes anything. The
function is only called if all fields are right, and finds the names already in
their stored form. It carries out the entries of a list with `carry_out`.
The warning of low stock is added to its answer for it (see run_and_warn).

A command that puts pieces into a place need not look at its limit: stock.add
does, and the refusal is answered for it (see refusable). It checks everything
else first, so that any other error is the one reported.

A command that changes something says changes=True: each of its calls answered
with ok is then one change for `undo`, and `redo`
brings it back. It writes only through stock.history
(see history.py), so that a call answered with an error leaves no trace.
"""

from typing import Callable, NamedTuple

from fields import amount_field, list_field, name_field, read_fields
from replies import error, ok
from stock import PlaceFull


def not_enough(have, **details):
    return error("not-enough", have=have, **details)


def refusable(run, *args):
    """Return what run answers, or the error if pieces did not fit a place."""
    try:
        return run(*args)
    except PlaceFull as full:
        return error("place-full", room=full.room)


def receive(stock, request):
    count = stock.add(request["item"], request["place"], request["count"])
    return ok({"count": count})


def take(stock, request):
    item, place, count = request["item"], request["place"], request["count"]
    have = stock.count_at(item, place)
    if count > have:
        return not_enough(have)
    return ok({"count": stock.remove(item, place, count)})


def move(stock, request):
    item, count = request["item"], request["count"]
    source, target = request["from"], request["to"]
    if source == target:
        return error("same-place")
    have = stock.count_at(item, source)
    if count > have:
        return not_enough(have)
    return ok({
        "from": stock.remove(item, source, count),
        "to": stock.add(item, target, count),
    })


def item_counts(pairs):
    """Return the (item, count) pairs as shown in answers."""
    return [{"item": item, "count": count} for item, count in pairs]


def close_place(stock, request):
    place, target = request["place"], request["to"]
    if place == target:
        return error("same-place")
    moved = stock.move_all(place, target)
    stock.remove_limit(place)
    return ok({"moved": item_counts(moved)})


def carry_out(entries, run_entry):
    """Run the entries of a list in order, up to the first that is refused.

    Returns (the answers, None), or (None, the error answer with its line).
    """
    replies = []
    for line, entry in enumerate(entries, start=1):
        reply = refusable(run_entry, entry)
        if "error" in reply:
            return None, {**reply, "line": line}
        replies.append(reply)
    return replies, None


def delivery(stock, request):
    def receive_entry(entry):
        return receive(stock, {**entry, "place": request["place"]})

    _, problem = carry_out(request["lines"], receive_entry)
    if problem:
        return problem
    return ok({"pieces": sum(entry["count"] for entry in request["lines"])})


def join_lines(entries):
    """Return {item: count}, the items in the order of their first entry."""
    counts = {}
    for entry in entries:
        counts[entry["item"]] = counts.get(entry["item"], 0) + entry["count"]
    return counts


def place_order(stock, request):
    lines = join_lines(request["lines"])
    return ok({"order": stock.add_order(request["customer"], lines)})


def look_up_order(stock, request):
    """Return (the order the request says, None), or (None, the error)."""
    order = stock.find_order(request.get("order"))
    if order is None:
        return None, error("unknown-order")
    return order, None


def look_up_order_in(stock, request, state, refusal):
    """Like look_up_order, but an order not in the state is an error too."""
    order, problem = look_up_order(stock, request)
    if order and order["state"] != state:
        return None, error(refusal, state=order["state"])
    return order, problem


def look_up_open_order(stock, request):
    return look_up_order_in(stock, request, "open", "not-open")


def look_up_shipped_order(stock, request):
    return look_up_order_in(stock, request, "shipped", "not-shipped")


def less_percent(cents, percent):
    """Return the cents less the percentage, half a cent rounded upwards."""
    # In whole numbers, as floats and round() would miss some half cents.
    return (cents * (100 - percent) + 50) // 100


def priced_lines(order):
    """Return the lines of the order as shown, each with price and amount."""
    prices, percents = order["prices"], order["percents"]
    return [{"item": item, "count": count, "price": prices[item],
             "amount": less_percent(count * prices[item], percents[item])}
            for item, count in order["lines"].items()]


def show_order(stock, request):
    order, problem = look_up_order(stock, request)
    if problem:
        return problem
    lines = priced_lines(order)
    return ok({
        "order": request["order"],
        "customer": order["customer"],
        "state": order["state"],
        "lines": lines,
        "amount": sum(line["amount"] for line in lines),
    })


def find_shortage(wanted, held_of):
    """Return the error for the first item of which too few are held, or None.

    wanted is {item: count}; held_of tells how many of an item there are to
    take from. Each item stands only once, so they do not compete for pieces.
    """
    for item, count in wanted.items():
        have = held_of(item)
        if count > have:
            return not_enough(have, item=item)
    return None


def smallest_first(places):
    """Sort (place, count) pairs by count, equal counts by place name."""
    return sorted(places, key=lambda pair: (pair[1], pair[0]))


def take_from_places(stock, item, wanted):
    """Take the pieces place by place, smallest holding of the item first.

    Returns what was taken, in the order of taking. The caller makes sure that all places together hold at least that many.
    """
    taken = []
    for place, held in smallest_first(stock.places_of(item)):
        count = min(held, wanted)
        stock.remove(item, place, count)
        taken.append({"item": item, "place": place, "count": count})
        wanted -= count
        if not wanted:
            break
    return taken


def ship(stock, request):
    order, problem = look_up_open_order(stock, request)
    if problem:
        return problem
    shortage = find_shortage(order["lines"], stock.total_of)
    if shortage:
        return shortage
    taken = [
        part for item, count in order["lines"].items()
        for part in take_from_places(stock, item, count)]
    stock.set_order_state(request["order"], "shipped")
    return ok({"taken": taken})


def cancel(stock, request):
    _, problem = look_up_open_order(stock, request)
    if problem:
        return problem
    stock.set_order_state(request["order"], "cancelled")
    return ok({"order": request["order"]})


def return_goods(stock, request):
    order, problem = look_up_shipped_order(stock, request)
    if problem:
        return problem
    number, item, count = request["order"], request["item"], request["count"]
    returnable = order["lines"].get(item, 0) - stock.returned_of(number, item)
    if count > returnable:
        return error("too-many", left=returnable)
    stock.add(item, request["place"], count)
    stock.add_return(number, item, count)
    return ok({"left": returnable - count})


def set_recipe(stock, request):
    kit = request["kit"]

    def check_part(entry):
        if entry["item"] == kit:
            return error("own-part")
        return ok(None)

    _, problem = carry_out(request["parts"], check_part)
    if problem:
        return problem
    parts = join_lines(request["parts"])
    stock.set_recipe(kit, parts)
    return ok({"kit": kit, "parts": len(parts)})


def build(stock, request):
    kit, place, count = request["kit"], request["place"], request["count"]
    recipe = stock.recipe_of(kit)
    if recipe is None:
        return error("no-recipe")
    needed = {item: per_kit * count for item, per_kit in recipe.items()}
    shortage = find_shortage(needed, lambda item: stock.count_at(item, place))
    if shortage:
        return shortage
    for item, pieces in needed.items():
        stock.remove(item, place, pieces)
    # Only now, as the parts that left make room for the kits.
    return ok({"count": stock.add(kit, place, count)})


def report_stock(stock, request):
    item = request["item"]
    places = stock.places_of(item)
    return ok({
        "total": stock.total_of(item),
        "places": [{"place": place, "count": count} for place, count in places],
    })


def report_place(stock, request):
    return ok(item_counts(stock.items_at(request["place"])))


def report_items(stock, request):
    return ok([
        {"item": item, "total": total} for item, total in stock.totals()])


def report_needed(stock, request):
    return ok([
        {"item": item, "buy": buy, "orders": stock.open_orders_with(item)}
        for item, buy in stock.needed()])


def set_minimum(stock, request):
    item, count = request["item"], request["count"]
    stock.set_minimum(item, count)
    return ok({"item": item, "minimum": count})


def set_price(stock, request):
    item, price = request["item"], request["price"]
    stock.set_price(item, price)
    return ok({"item": item, "price": price})


def set_discount(stock, request):
    item, least, percent = (
        request["item"], request["from"], request["percent"])
    stock.set_discount(item, least, percent)
    return ok({"item": item, "from": least, "percent": percent})


def set_limit(stock, request):
    place, count = request["place"], request["count"]
    stock.set_limit(place, count)
    return ok({"place": place, "limit": count})


def undo(stock, request):
    command = stock.history.undo()
    if command is None:
        return error("nothing-to-undo")
    return ok({"undone": command})


def redo(stock, request):
    command = stock.history.redo()
    if command is None:
        return error("nothing-to-redo")
    return ok({"redone": command})


class Command(NamedTuple):
    run: Callable
    fields: tuple  # in the order of the command's description
    changes: bool  # whether an ok answer is a change for `undo`


COMMANDS = {
    "receive": Command(receive, (
        name_field("item"), name_field("place"), amount_field("count")),
        changes=True),
    "take": Command(take, (
        name_field("item"), name_field("place"), amount_field("count")),
        changes=True),
    "move": Command(move, (
        name_field("item"), name_field("from"), name_field("to"),
        amount_field("count")), changes=True),
    "close-place": Command(close_place, (
        name_field("place"), name_field("to")), changes=True),
    "delivery": Command(delivery, (
        name_field("place"),
        list_field("lines", name_field("item"), amount_field("count"))),
        changes=True),
    "order": Command(place_order, (
        name_field("customer"),
        list_field("lines", name_field("item"), amount_field("count"))),
        changes=True),
    "minimum": Command(set_minimum, (
        name_field("item"), amount_field("count", least=0)), changes=True),
    "price": Command(set_price, (
        name_field("item"), amount_field("price")), changes=True),
    "discount": Command(set_discount, (
        name_field("item"), amount_field("from"),
        amount_field("percent", least=0, most=100)), changes=True),
    "limit": Command(set_limit, (
        name_field("place"), amount_field("count")), changes=True),
    "recipe": Command(set_recipe, (
        name_field("kit"),
        list_field("parts", name_field("item"), amount_field("count"))),
        changes=True),
    "build": Command(build, (
        name_field("kit"), name_field("place"), amount_field("count")),
        changes=True),
    "show-order": Command(show_order, (), changes=False),
    "ship": Command(ship, (), changes=True),
    "cancel": Command(cancel, (), changes=True),
    "return": Command(return_goods, (
        name_field("item"), amount_field("count"), name_field("place")),
        changes=True),
    "stock": Command(report_stock, (name_field("item"),), changes=False),
    "place": Command(report_place, (name_field("place"),), changes=False),
    "items": Command(report_items, (), changes=False),
    "needed": Command(report_needed, (), changes=False),
    "undo": Command(undo, (), changes=False),
    "redo": Command(redo, (), changes=False),
}


def find_command(request):
    """Return the command for the request, or None if there is none."""
    if not isinstance(request, dict):
        return None
    name = request.get("do")
    if not isinstance(name, str):
        return None
    return COMMANDS.get(name)


def answer(stock, request):
    command = find_command(request)
    if command is None:
        return error("unknown-command")
    values, problem = read_fields(command.fields, request)
    if problem:
        return problem
    return run_and_warn(stock, command, {**request, **values})


def run_command(stock, command, request):
    """Run the command, then keep its writes as one change or take them back."""
    reply = refusable(command.run, stock, request)
    if "ok" not in reply:
        stock.history.discard()
    elif command.changes:
        stock.history.close_change(request["do"])
    return reply


def run_and_warn(stock, command, request):
    """Like run_command, but an ok answer names the items that became low."""
    low_before = stock.low_items()
    reply = run_command(stock, command, request)
    newly_low = sorted(stock.low_items() - low_before)
    if "ok" in reply and newly_low:
        return {**reply, "low": newly_low}
    return reply
