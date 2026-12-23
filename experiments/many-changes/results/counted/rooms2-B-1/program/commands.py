"""The table of commands and the rules that apply to all of them."""
from typing import Callable, NamedTuple, Optional

from hotel import Hotel
from values import Refused, whole_at_least


class Command(NamedTuple):
    run: Callable
    # For a command that only reads: the field of its answer that is a list.
    list_field: Optional[str] = None


COMMANDS = {
    "now": Command(Hotel.now),
    "add_room": Command(Hotel.add_room),
    "join": Command(Hotel.join),
    "remove_room": Command(Hotel.remove_room),
    "book": Command(Hotel.book),
    "book_series": Command(Hotel.book_series),
    "move": Command(Hotel.move),
    "swap": Command(Hotel.swap),
    "cancel": Command(Hotel.cancel),
    "cancel_series": Command(Hotel.cancel_series),
    "confirm": Command(Hotel.confirm),
    "set_confirm": Command(Hotel.set_confirm),
    "bookings": Command(Hotel.bookings, list_field="bookings"),
    "plan": Command(Hotel.plan, list_field="bookings"),
    "rooms": Command(Hotel.rooms, list_field="rooms"),
    "usage": Command(Hotel.usage, list_field="rooms"),
    "set_hours": Command(Hotel.set_hours),
    "set_gap": Command(Hotel.set_gap),
    "set_quota": Command(Hotel.set_quota),
    "rename_person": Command(Hotel.rename_person),
    "free": Command(Hotel.free, list_field="free"),
    "messages": Command(Hotel.messages, list_field="messages"),
    "waiting": Command(Hotel.waiting, list_field="waiting"),
    "cancel_waiting": Command(Hotel.cancel_waiting),
    "block": Command(Hotel.block),
    "unblock": Command(Hotel.unblock),
    "blocks": Command(Hotel.blocks, list_field="blocks"),
    "find": Command(Hotel.find),
}


def answer(hotel, request):
    """Carry out one request and return the answer to it."""
    try:
        return {"ok": True, **_carry_out(hotel, request)}
    except Refused as refusal:
        return {"ok": False, "error": refusal.args[0]}


def _carry_out(hotel, request):
    command = _find(request.get("do"))
    limit = _limit(command, request)
    fields = command.run(hotel, request)
    if limit is not None:
        fields[command.list_field] = fields[command.list_field][:limit]
    # Only now, so that the answer shows nothing of it; a refusal skips it.
    hotel.try_waiting()
    return fields


def _find(name):
    if not isinstance(name, str) or name not in COMMANDS:
        raise Refused("unknown_command")
    return COMMANDS[name]


def _limit(command, request):
    """Return how many list entries were asked for, or None for all of them."""
    if command.list_field is None or "first" not in request:
        return None
    return whole_at_least(request["first"], 1)
