"""The bookings of a small guest house, spoken to in JSON lines.

``REFERENCE_STEP`` (default 24) makes the program behave as after that requirement.
"""

import calendar
import json
import os
import re
import sys
from dataclasses import dataclass, field, replace
from datetime import date, timedelta

STEP = int(os.environ.get("REFERENCE_STEP") or 24)

SHORT_STAY_SURCHARGE = 1000
EXTRA_BED_PRICE = 1500
CANCELLATION_PERCENT = 50
CANCELLATION_FREE_DAYS = 7


# %% errors


class Refusal(Exception):
    """A request that is refused; its text is the reported error."""


def refuse_if(condition, error):
    """Refuse the request with ``error`` if ``condition`` holds."""
    if condition:
        raise Refusal(error)


# %% kinds of field values: each returns the converted value or raises Unfit


class Unfit(Exception):
    """A field value that does not fit."""


def whole(low, high=None):
    """A whole number from ``low`` to ``high``."""

    def convert(value):
        if type(value) is not int or value < low:
            raise Unfit
        if high is not None and value > high:
            raise Unfit
        return value

    return convert


def text(longest):
    """A text of 1 to ``longest`` characters, kept as written."""

    def convert(value):
        if not isinstance(value, str) or not 1 <= len(value) <= longest:
            raise Unfit
        return value

    return convert


def room_code(value):
    """The short code of a room."""
    if not isinstance(value, str) or not re.fullmatch("[a-z0-9]{1,20}", value):
        raise Unfit
    return value


def name(value):
    """A name with its spaces tidied."""
    if not isinstance(value, str):
        raise Unfit
    tidied = re.sub(" +", " ", value).strip(" ")
    if not 1 <= len(tidied) <= 40:
        raise Unfit
    return tidied


def day(value):
    """A real day of the years 2000 to 2099."""
    if not isinstance(value, str):
        raise Unfit
    match = re.fullmatch("(20[0-9]{2})-([0-9]{2})-([0-9]{2})", value)
    if not match:
        raise Unfit
    year, month, day_of_month = map(int, match.groups())
    if not 1 <= month <= 12:
        raise Unfit
    if not 1 <= day_of_month <= calendar.monthrange(year, month)[1]:
        raise Unfit
    return date(year, month, day_of_month)


def boolean(value):
    """``true`` or ``false``."""
    if not isinstance(value, bool):
        raise Unfit
    return value


BOOKING = whole(1)
PRICE = whole(0, 1000000)
PERSONS = whole(1, 20)


# %% stored things


def name_key(written):
    """What two spellings of the same name have in common."""
    return "".join(c.lower() if "A" <= c <= "Z" else c for c in written)


def percentage(amount, percent):
    """``percent`` of ``amount``, an exact half cent rounded away from zero."""
    product = amount * percent
    size = (abs(product) + 50) // 100
    return size if product >= 0 else -size


@dataclass
class Room:
    """A room that can be booked."""

    room: str
    beds: int
    price: int

    def shown(self):
        """The room as answers show it."""
        return {"room": self.room, "beds": self.beds, "price": self.price}


@dataclass
class Guest:
    """A registered guest."""

    guest: str
    phone: str | None = None


@dataclass(frozen=True)
class Period:
    """The nights from ``start`` up to, not including, ``end``."""

    start: date
    end: date

    @property
    def length(self):
        """The number of nights."""
        return (self.end - self.start).days

    def shares_night(self, other):
        """Whether a night belongs to both periods."""
        return self.start < other.end and other.start < self.end

    def nights(self):
        """The day on which each night begins."""
        return (self.start + timedelta(days=i) for i in range(self.length))


@dataclass
class Season:
    """Days, both ends included, on which prices differ by a percentage."""

    name: str
    first: date
    last: date
    percent: int


@dataclass
class Extra:
    """An entry of the price list of extras."""

    name: str
    price: int


@dataclass
class Booking:
    """A room booked for a guest, with all that belongs to its bill."""

    number: int
    room: str
    guest: Guest
    period: Period
    price: int
    persons: int = 1
    extra_bed: bool = False
    status: str = "booked"
    paid: int = 0
    fee: int = 0
    extras: list = field(default_factory=list)
    final_lines: list | None = None

    def shown(self):
        """The booking as answers show it."""
        answer = {
            "booking": self.number,
            "room": self.room,
            "guest": self.guest.guest,
            "from": self.period.start.isoformat(),
            "to": self.period.end.isoformat(),
        }
        if STEP >= 8:
            answer["persons"] = self.persons
        if STEP >= 10:
            answer["status"] = self.status
        if STEP >= 16:
            answer["extra_bed"] = self.extra_bed
        if STEP >= 17:
            answer["price"] = self.price
        return answer


# %% the actions

ACTIONS = {}


@dataclass(frozen=True)
class Field:
    """A field of an action, known from requirement ``since`` on."""

    key: str
    kind: object
    required: bool = True
    default: object = None
    since: int = 1


def optional(key, kind, default=None, since=1):
    """A field that may be left out."""
    return Field(key, kind, False, default, since)


def action(since, *fields):
    """Make a method the action of its name, from requirement ``since`` on."""

    def register(method):
        known = list(fields)
        if method.__name__.startswith("list_"):
            known.append(optional("skip", whole(0), 0, 12))
            known.append(optional("limit", whole(1), None, 12))
        if since <= STEP:
            ACTIONS[method.__name__] = (
                method,
                [one for one in known if one.since <= STEP],
            )
        return method

    return register


def read_fields(request, fields):
    """The converted values of the fields; the first unfit one is refused."""
    values = {}
    for one in fields:
        value = request.get(one.key)
        if value is None:
            refuse_if(one.required, f"bad {one.key}")
            values[one.key] = one.default
            continue
        try:
            values[one.key] = one.kind(value)
        except Unfit:
            raise Refusal(f"bad {one.key}") from None
    return values


def statuses(value):
    """A status by which bookings can be filtered."""
    known = ("booked", "cancelled", "in", "out") if STEP >= 15 else ("booked", "cancelled")
    if value not in known:
        raise Unfit
    return value


class GuestHouse:
    """Everything the program remembers."""

    def __init__(self):
        self.rooms = {}
        self.guests = {}
        self.bookings = {}
        self.last_number = 0
        self.seasons = {}
        self.extras = {}
        self.closures = []
        self.turned_away = []

    def answer(self, request):
        """The answer to one request."""
        wanted = request.get("action")
        if not isinstance(wanted, str) or wanted not in ACTIONS:
            return {"ok": False, "error": "unknown action"}
        method, fields = ACTIONS[wanted]
        try:
            values = read_fields(request, fields)
            result = method(self, values) or {}
        except Refusal as refusal:
            return {"ok": False, "error": str(refusal)}
        if wanted.startswith("list_") and STEP >= 12:
            result = self.cut(result, values)
        return {"ok": True, **result}

    @staticmethod
    def cut(result, values):
        """The asked part of the only list in ``result``, with its total."""
        ((key, entries),) = result.items()
        rest = entries[values["skip"] :]
        if values["limit"] is not None:
            rest = rest[: values["limit"]]
        return {key: rest, "total": len(entries)}

    # %% looking things up

    def known_room(self, code):
        """The room with this code."""
        refuse_if(code not in self.rooms, "unknown room")
        return self.rooms[code]

    def known_booking(self, values):
        """The booking a request is about."""
        refuse_if(values["booking"] not in self.bookings, "unknown booking")
        return self.bookings[values["booking"]]

    def live_booking(self, values, *refused_statuses):
        """The booking a request wants to alter."""
        booking = self.known_booking(values)
        refuse_if(booking.status == "cancelled", "booking cancelled")
        refuse_if(booking.status in refused_statuses, "wrong status")
        return booking

    def sorted_bookings(self, matches):
        """The bookings that match, in the order of every list of bookings."""
        return sorted(
            (one for one in self.bookings.values() if matches(one)),
            key=lambda one: (one.period.start, one.number),
        )

    def is_taken(self, room, period, but=None):
        """Whether a booking other than ``but`` occupies the room."""
        return any(
            one.room == room and one.period.shares_night(period)
            for one in self.bookings.values()
            if one.number != but and one.status != "cancelled"
        )

    def is_closed(self, room, period):
        """Whether the room is closed for one of the nights."""
        return any(
            closed_room == room and closed.shares_night(period)
            for closed_room, closed in self.closures
        )

    def is_busy(self, booking):
        """Whether the guest has another booking for one of the nights."""
        return any(
            one.guest.guest == booking.guest.guest
            and one.period.shares_night(booking.period)
            for one in self.bookings.values()
            if one.number != booking.number and one.status != "cancelled"
        )

    # %% rooms

    @action(1, Field("room", room_code), Field("beds", whole(1, 10)), Field("price", PRICE))
    def add_room(self, values):
        """Add a room."""
        refuse_if(values["room"] in self.rooms, "room exists")
        self.rooms[values["room"]] = Room(**values)

    @action(1)
    def list_rooms(self, values):
        """List all rooms."""
        return {"rooms": [self.rooms[code].shown() for code in sorted(self.rooms)]}

    @action(17, Field("room", room_code), Field("price", PRICE))
    def set_price(self, values):
        """Change the price for bookings made from now on."""
        self.known_room(values["room"]).price = values["price"]

    @action(
        8, Field("from", day), Field("to", day), optional("persons", PERSONS, default=1)
    )
    def free_rooms(self, values):
        """List the rooms that could be booked."""
        period = Period(values["from"], values["to"])
        refuse_if(period.length <= 0, "no nights")
        return {
            "rooms": [
                self.rooms[code].shown()
                for code in sorted(self.rooms)
                if self.rooms[code].beds >= values["persons"]
                and not self.is_taken(code, period)
                and not self.is_closed(code, period)
            ]
        }

    @action(19, Field("room", room_code), Field("from", day), Field("to", day))
    def close_room(self, values):
        """Close a room for some nights."""
        room = self.known_room(values["room"]).room
        period = Period(values["from"], values["to"])
        refuse_if(period.length <= 0, "no nights")
        refuse_if(self.is_taken(room, period), "room taken")
        refuse_if(self.is_closed(room, period), "room closed")
        self.closures.append((room, period))

    @action(19, Field("room", room_code), Field("from", day))
    def open_room(self, values):
        """Remove a closure."""
        room = self.known_room(values["room"]).room
        remaining = [
            one for one in self.closures if (one[0], one[1].start) != (room, values["from"])
        ]
        refuse_if(len(remaining) == len(self.closures), "not closed")
        self.closures = remaining

    @action(19)
    def list_closures(self, values):
        """List all closures."""
        ordered = sorted(self.closures, key=lambda one: (one[0], one[1].start))
        return {
            "closures": [
                {
                    "room": room,
                    "from": period.start.isoformat(),
                    "to": period.end.isoformat(),
                }
                for room, period in ordered
            ]
        }

    # %% guests

    @action(3, Field("guest", name), optional("phone", text(30)))
    def set_guest(self, values):
        """Register a guest or change the phone."""
        guest = self.guests.setdefault(name_key(values["guest"]), Guest(values["guest"]))
        guest.phone = values["phone"]

    @action(3)
    def list_guests(self, values):
        """List the register."""
        return {
            "guests": [
                {"guest": guest.guest, "phone": guest.phone}
                for _, guest in sorted(self.guests.items(), key=lambda item: item[0])
            ]
        }

    # %% bookings

    def check_booking(self, booking):
        """Refuse a booking that cannot be stored like this."""
        refuse_if(booking.period.length <= 0, "no nights")
        refuse_if(
            self.is_taken(booking.room, booking.period, but=booking.number), "room taken"
        )
        refuse_if(STEP < 21 and self.is_busy(booking), "guest busy")
        beds = self.rooms[booking.room].beds + booking.extra_bed
        refuse_if(STEP >= 8 and booking.persons > beds, "too many persons")
        refuse_if(self.is_closed(booking.room, booking.period), "room closed")

    @action(
        4,
        Field("room", room_code),
        Field("guest", name),
        Field("from", day),
        Field("to", day),
        optional("persons", PERSONS, default=1, since=8),
        optional("extra_bed", boolean, default=False, since=16),
    )
    def book(self, values):
        """Book a room."""
        room = self.known_room(values["room"])
        key = name_key(values["guest"])
        booking = Booking(
            number=self.last_number + 1,
            room=room.room,
            guest=self.guests.get(key) or Guest(values["guest"]),
            period=Period(values["from"], values["to"]),
            price=room.price,
            persons=values.get("persons", 1),
            extra_bed=values.get("extra_bed", False),
        )
        try:
            self.check_booking(booking)
        except Refusal as refusal:
            if str(refusal) == "room taken":
                self.note_turned_away(booking)
            raise
        self.last_number = booking.number
        self.guests[key] = booking.guest
        self.bookings[booking.number] = booking
        return {"booking": booking.number}

    def note_turned_away(self, booking):
        """Remember a booking that found its room taken."""
        shown = booking.shown()
        self.turned_away.append(
            {key: shown.get(key) for key in ("room", "guest", "from", "to", "persons")}
        )

    @action(23, optional("room", room_code))
    def list_turned_away(self, values):
        """List the bookings that found their room taken."""
        return {
            "turned_away": [
                one
                for one in self.turned_away
                if values["room"] is None or one["room"] == values["room"]
            ]
        }

    @action(4, Field("booking", BOOKING))
    def show_booking(self, values):
        """Show one booking."""
        return self.known_booking(values).shown()

    @action(
        5,
        optional("room", room_code),
        optional("guest", name),
        optional("status", statuses, since=10),
    )
    def list_bookings(self, values):
        """List the bookings that match all given fields."""

        def matches(booking):
            return (
                values["room"] in (None, booking.room)
                and (
                    values["guest"] is None
                    or name_key(values["guest"]) == name_key(booking.guest.guest)
                )
                and values.get("status") in (None, booking.status)
            )

        return {"bookings": [one.shown() for one in self.sorted_bookings(matches)]}

    @action(
        6,
        Field("booking", BOOKING),
        optional("room", room_code),
        optional("from", day),
        optional("to", day),
        optional("persons", PERSONS, since=8),
        optional("extra_bed", boolean, since=16),
    )
    def change_booking(self, values):
        """Change what is given of a booking."""
        old = self.live_booking(values, "out")
        arrival = values["from"] or old.period.start
        refuse_if(old.status == "in" and arrival != old.period.start, "wrong status")
        room = self.known_room(values["room"] or old.room)
        extra_bed = values.get("extra_bed")
        new = replace(
            old,
            room=room.room,
            period=Period(arrival, values["to"] or old.period.end),
            price=old.price if room.room == old.room else room.price,
            persons=values.get("persons") or old.persons,
            extra_bed=old.extra_bed if extra_bed is None else extra_bed,
        )
        self.check_booking(new)
        self.bookings[new.number] = new
        return new.shown()

    @action(5, Field("booking", BOOKING), optional("on", day, since=22))
    def cancel(self, values):
        """Cancel a booking, late ones for a fee."""
        booking = self.live_booking(values, "in", "out")
        if STEP < 10:
            del self.bookings[booking.number]
            return None
        cancelled_on = values.get("on")
        if cancelled_on is not None:
            days_before = (booking.period.start - cancelled_on).days
            if days_before < CANCELLATION_FREE_DAYS:
                booking.fee = percentage(self.nights_amount(booking), CANCELLATION_PERCENT)
        booking.status = "cancelled"
        return {"fee": booking.fee} if STEP >= 22 else None

    @action(15, Field("booking", BOOKING))
    def check_in(self, values):
        """The guest has arrived."""
        booking = self.known_booking(values)
        refuse_if(booking.status != "booked", "wrong status")
        booking.status = "in"

    @action(15, Field("booking", BOOKING))
    def check_out(self, values):
        """The guest leaves; the bill is final."""
        booking = self.known_booking(values)
        refuse_if(booking.status != "in", "wrong status")
        refuse_if(self.due(booking) != 0, "not settled")
        booking.final_lines = self.bill_lines(booking)
        booking.status = "out"

    @action(24, Field("date", day))
    def day_sheet(self, values):
        """The overview of one day."""
        today = values["date"]
        shown_fields = ("booking", "room", "guest", "persons", "status")

        def entries(matches):
            chosen = self.sorted_bookings(
                lambda one: one.status != "cancelled" and matches(one.period)
            )
            return [{key: one.shown()[key] for key in shown_fields} for one in chosen]

        tonight = Period(today, today + timedelta(days=1))
        return {
            "arrivals": entries(lambda period: period.start == today),
            "departures": entries(lambda period: period.end == today),
            "staying": entries(lambda period: period.start < today < period.end),
            "free": sum(
                not self.is_taken(code, tonight) and not self.is_closed(code, tonight)
                for code in self.rooms
            ),
        }

    # %% seasons

    @action(
        9,
        Field("name", name),
        Field("from", day),
        Field("to", day),
        Field("percent", whole(-90, 300)),
    )
    def set_season(self, values):
        """Store or replace a season."""
        first, last = values["from"], values["to"]
        refuse_if(last < first, "no days")
        key = name_key(values["name"])
        overlaps = any(
            first <= other.last and other.first <= last
            for other_key, other in self.seasons.items()
            if other_key != key
        )
        refuse_if(overlaps, "season overlap")
        known = self.seasons.get(key)
        spelling = known.name if known else values["name"]
        self.seasons[key] = Season(spelling, first, last, values["percent"])

    @action(9)
    def list_seasons(self, values):
        """List all seasons."""
        return {
            "seasons": [
                {
                    "name": season.name,
                    "from": season.first.isoformat(),
                    "to": season.last.isoformat(),
                    "percent": season.percent,
                }
                for season in sorted(self.seasons.values(), key=lambda one: one.first)
            ]
        }

    # %% extras

    @action(13, Field("name", name), Field("price", PRICE))
    def set_extra(self, values):
        """Put an extra on the price list or change its price."""
        extra = self.extras.setdefault(name_key(values["name"]), Extra(values["name"], 0))
        extra.price = values["price"]

    @action(13)
    def list_extras(self, values):
        """List the price list."""
        return {
            "extras": [
                {"name": extra.name, "price": extra.price}
                for _, extra in sorted(self.extras.items(), key=lambda item: item[0])
            ]
        }

    @action(
        13,
        Field("booking", BOOKING),
        Field("name", name),
        optional("count", whole(1, 100), default=1),
    )
    def add_extra(self, values):
        """Add an extra to a booking at its present price."""
        booking = self.live_booking(values, "out")
        key = name_key(values["name"])
        refuse_if(key not in self.extras, "unknown extra")
        extra, count = self.extras[key], values["count"]
        booking.extras.append((f"{count} x {extra.name}", count * extra.price))

    # %% bill and payments

    def night_price(self, price, night):
        """The price of a night by the season of the given day."""
        for season in self.seasons.values():
            if season.first <= night <= season.last:
                return percentage(price, 100 + season.percent)
        return price

    def nights_amount(self, booking):
        """What all nights of a booking cost."""
        period = booking.period
        if STEP < 18:
            return self.night_price(booking.price, period.start) * period.length
        return sum(self.night_price(booking.price, night) for night in period.nights())

    def bill_lines(self, booking):
        """The texts and amounts of a bill."""
        if booking.final_lines is not None:
            return booking.final_lines
        if booking.status == "cancelled":
            return [("cancellation", booking.fee)] if booking.fee else []
        length = booking.period.length
        nights = self.nights_amount(booking)
        lines = [("nights", nights)]
        if STEP < 14 and length == 1:
            lines.append(("short stay", SHORT_STAY_SURCHARGE))
        if booking.extra_bed:
            lines.append(("extra bed", EXTRA_BED_PRICE * length))
        if STEP >= 20 and length >= 7:
            lines.append(("long stay", -percentage(nights, 25 if length >= 28 else 10)))
        return lines + booking.extras

    def total(self, booking):
        """The sum of a bill."""
        return sum(amount for _, amount in self.bill_lines(booking))

    def due(self, booking):
        """What is still to be paid."""
        return self.total(booking) - booking.paid

    @action(7, Field("booking", BOOKING))
    def bill(self, values):
        """Show the bill."""
        booking = self.known_booking(values)
        answer = {
            "booking": booking.number,
            "guest": booking.guest.guest,
            "lines": [
                {"text": line_text, "amount": amount}
                for line_text, amount in self.bill_lines(booking)
            ],
            "total": self.total(booking),
        }
        if STEP >= 11:
            answer |= {"paid": booking.paid, "due": self.due(booking)}
        return answer

    @action(11, Field("booking", BOOKING), Field("amount", whole(1, 100000000)))
    def pay(self, values):
        """Record a payment."""
        booking = self.known_booking(values)
        refuse_if(values["amount"] > self.due(booking), "too much")
        booking.paid += values["amount"]
        return {"due": self.due(booking)}

    @action(11, Field("booking", BOOKING))
    def refund(self, values):
        """Give back what was paid beyond the total."""
        booking = self.known_booking(values)
        surplus = -self.due(booking)
        refuse_if(surplus <= 0, "nothing to refund")
        booking.paid -= surplus
        return {"refunded": surplus}


# %% the program


def main():
    """Answer every line of standard input."""
    sys.stdin.reconfigure(encoding="utf-8")
    house = GuestHouse()
    for line in sys.stdin:
        if line.strip():
            print(json.dumps(house.answer(json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
