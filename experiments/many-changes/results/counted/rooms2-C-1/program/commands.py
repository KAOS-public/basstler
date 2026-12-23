"""The commands of the program.

A command is one entry of COMMANDS. Its `read` takes the values out of the request and makes every
`bad_value` check; its `act` then works on the hotel and returns the fields of the answer. A command
that only reads and answers with a list names that field in `listed`, which gives it `first`.
"""

from dataclasses import asdict, dataclass
from typing import Callable

from hotel import MINUTES_PER_DAY, Booking, Hours
from refusal import Refused
from values import day_of, flag, new_room_name, require, week_of, whole_number, whole_number_or_null


@dataclass(frozen=True)
class Command:
    read: Callable
    act: Callable
    listed: str = None


def read_add_room(request):
    return new_room_name(request["room"]), whole_number(request.get("seats"), at_least=1)


def add_room(hotel, room_and_seats):
    hotel.add_room(*room_and_seats)
    return {}


def read_join(request):
    parts = request.get("parts")
    require(isinstance(parts, list) and all(isinstance(part, str) for part in parts) and len(set(parts)) >= 2)
    return new_room_name(request["room"]), set(parts)


def join(hotel, room_and_parts):
    hotel.join(*room_and_parts)
    return {}


def read_remove_room(request):
    return request["room"]


def remove_room(hotel, room):
    hotel.remove_room(room)
    return {}


def read_times(request):
    start = whole_number(request["start"], at_least=0)
    return start, whole_number(request["end"], at_least=start + 1)


def read_booking(request):
    start, end = read_times(request)
    people = whole_number(request.get("people", 1), at_least=1)
    return Booking(request["room"], start, end, request["person"], people)


def read_book(request):
    return read_booking(request), flag(request, "wait")


def book(hotel, booking_and_wait):
    booking, wait = booking_and_wait
    try:
        number = hotel.book(booking)
    except Refused as refused:
        if not (wait and str(refused) == "taken"):
            raise
        return {"waiting": hotel.wait_for(booking)}
    return {"booking": number, "minutes": hotel.minutes_booked([booking])}


def read_book_series(request):
    every = whole_number(request.get("every"), at_least=1)
    times = whole_number(request.get("times"), at_least=1)
    return read_booking(request), every, times


def book_series(hotel, first_every_times):
    series, numbers = hotel.book_series(*first_every_times)
    placed = [hotel.require_booking(number) for number in numbers]
    return {"series": series, "bookings": numbers, "minutes": hotel.minutes_booked(placed)}


def read_cancel_series(request):
    return request["series"]


def cancel_series(hotel, series):
    return {"cancelled": hotel.cancel_series(series)}


def read_booking_number(request):
    return request["booking"]


def cancel(hotel, number):
    hotel.cancel_booking(number)
    return {}


def confirm(hotel, number):
    hotel.confirm(number)
    return {}


def read_move(request):
    return (request["booking"], request["room"], *read_times(request))


def move(hotel, number_and_place):
    moved = hotel.move(*number_and_place)
    return {"minutes": hotel.minutes_booked([moved])}


def read_swap(request):
    first, second = request["first"], request["second"]
    require(type(first) is not int or type(second) is not int or first != second)
    return first, second


def swap(hotel, numbers):
    swapped = hotel.swap(*numbers)
    return {"minutes": hotel.minutes_booked(swapped)}


def read_bookings(request):
    return request["room"]


def asked_for(booking):
    """What a list shows of the time and persons that a booking or waiting request asks for."""
    return {"start": booking.start, "end": booking.end, "person": booking.person, "people": booking.people}


def bookings(hotel, room):
    return {"bookings": [{"booking": number, **asked_for(b)} for number, b in hotel.bookings_in(room)]}


def read_plan(request):
    return day_of(request)


def plan(hotel, day):
    return {"bookings": [{"booking": number, "room": b.room, **asked_for(b), "confirmed": b.confirmed}
                         for number, b in hotel.plan(day)]}


def read_waiting(request):
    return request["room"]


def waiting(hotel, room):
    return {"waiting": [{"waiting": number, **asked_for(b)} for number, b in hotel.waiting_in(room)]}


def read_cancel_waiting(request):
    return request["waiting"]


def cancel_waiting(hotel, number):
    hotel.cancel_waiting(number)
    return {}


def read_block(request):
    return (request["room"], *read_times(request))


def block(hotel, room_and_times):
    return {"block": hotel.block(*room_and_times)}


def read_unblock(request):
    return request["block"]


def unblock(hotel, number):
    hotel.unblock(number)
    return {}


def read_blocks(request):
    return request["room"]


def blocks(hotel, room):
    return {"blocks": [{"block": number, "start": b.start, "end": b.end} for number, b in hotel.blocks_in(room)]}


def read_messages(request):
    return request["person"]


def messages(hotel, person):
    return {"messages": hotel.messages_to(person)}


def read_rooms(request):
    return None


def rooms(hotel, _):
    return {"rooms": [{"room": name, "seats": seats} for name, seats in hotel.rooms_by_size()]}


def read_usage(request):
    return week_of(request)


def usage(hotel, week):
    return {"rooms": [{"room": name, "minutes": minutes} for name, minutes in hotel.usage(week)]}


def read_free(request):
    return request["room"], day_of(request)


def free(hotel, room_and_day):
    return {"free": [{"start": start, "end": end} for start, end in hotel.free_times(*room_and_day)]}


def read_find(request):
    people = whole_number(request.get("people"), at_least=1)
    minutes = whole_number(request.get("minutes"), at_least=1)
    return people, minutes, day_of(request)


def find(hotel, people_minutes_and_day):
    room, start = hotel.find(*people_minutes_and_day)
    return {"room": room, "start": start}


def read_now(request):
    return whole_number(request.get("time"), at_least=0)


def now(hotel, time):
    hotel.set_now(time)
    return {}


def read_set_hours(request):
    opening = whole_number(request.get("open"), at_least=0)
    closing = whole_number(request.get("close"), at_least=opening + 1, at_most=MINUTES_PER_DAY)
    return Hours(opening, closing)


def set_hours(hotel, hours):
    return {"before": asdict(hotel.set_hours(hours))}


def read_set_gap(request):
    return request["room"], whole_number(request.get("minutes"), at_least=0)


def set_gap(hotel, room_and_minutes):
    return {"before": {"minutes": hotel.set_gap(*room_and_minutes)}}


def read_set_quota(request):
    return request["person"], whole_number_or_null(request, "minutes", at_least=0)


def set_quota(hotel, person_and_minutes):
    return {"before": {"minutes": hotel.set_quota(*person_and_minutes)}}


def read_rename_person(request):
    require("person" in request and "name" in request)
    return request["person"], request["name"]


def rename_person(hotel, person_and_name):
    hotel.rename_person(*person_and_name)
    return {}


def read_set_confirm(request):
    return whole_number_or_null(request, "minutes", at_least=1)


def set_confirm(hotel, minutes):
    return {"before": {"minutes": hotel.set_confirm(minutes)}}


COMMANDS = {
    "add_room": Command(read_add_room, add_room),
    "join": Command(read_join, join),
    "remove_room": Command(read_remove_room, remove_room),
    "book": Command(read_book, book),
    "cancel": Command(read_booking_number, cancel),
    "confirm": Command(read_booking_number, confirm),
    "book_series": Command(read_book_series, book_series),
    "cancel_series": Command(read_cancel_series, cancel_series),
    "move": Command(read_move, move),
    "swap": Command(read_swap, swap),
    "bookings": Command(read_bookings, bookings, listed="bookings"),
    "plan": Command(read_plan, plan, listed="bookings"),
    "rooms": Command(read_rooms, rooms, listed="rooms"),
    "usage": Command(read_usage, usage, listed="rooms"),
    "free": Command(read_free, free, listed="free"),
    "find": Command(read_find, find),
    "set_hours": Command(read_set_hours, set_hours),
    "set_gap": Command(read_set_gap, set_gap),
    "set_quota": Command(read_set_quota, set_quota),
    "set_confirm": Command(read_set_confirm, set_confirm),
    "messages": Command(read_messages, messages, listed="messages"),
    "waiting": Command(read_waiting, waiting, listed="waiting"),
    "cancel_waiting": Command(read_cancel_waiting, cancel_waiting),
    "block": Command(read_block, block),
    "unblock": Command(read_unblock, unblock),
    "blocks": Command(read_blocks, blocks, listed="blocks"),
    "now": Command(read_now, now),
    "rename_person": Command(read_rename_person, rename_person),
}


def find_command(name):
    if not isinstance(name, str) or name not in COMMANDS:
        raise Refused("unknown_command")
    return COMMANDS[name]


def read_first(command, request):
    """How many entries of the list are asked for; None for all of them."""
    if command.listed is None or "first" not in request:
        return None
    return whole_number(request["first"], at_least=1)


def perform(hotel, request):
    command = find_command(request.get("do"))
    first = read_first(command, request)
    fields = command.act(hotel, command.read(request))
    hotel.book_waiting()
    hotel.send_messages()
    if first is not None:
        fields[command.listed] = fields[command.listed][:first]
    return fields


def answer(hotel, request):
    try:
        return {"ok": True, **perform(hotel, request)}
    except Refused as refused:
        return {"ok": False, "error": str(refused)}
