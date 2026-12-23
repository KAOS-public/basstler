"""The intended behaviour of the project `rooms2`; it supplies the expected answers of the hidden scenarios."""

import copy

ORDER = [
    "unknown_command", "bad_value", "unknown_room", "unknown_booking", "unknown_series", "unknown_waiting", "unknown_block",
    "exists", "past", "too_small", "outside_hours", "blocked", "over_quota", "taken", "nothing_free",
]
DAY, WEEK = 1440, 10080
LISTS = {"bookings": "bookings", "rooms": "rooms", "free": "free", "messages": "messages", "waiting": "waiting", "blocks": "blocks",
         "usage": "rooms", "plan": "bookings"}


class Refused(Exception):
    def __init__(self, code):
        self.code = code


def refuse(errors):
    errors = set(errors)
    if errors:
        raise Refused(min(errors, key=ORDER.index))


def whole(value, minimum):
    return isinstance(value, int) and not isinstance(value, bool) and value >= minimum


def need(*conditions):
    refuse(() if all(conditions) else {"bad_value"})


def adapt(command, step):
    """Before requirement 2 rooms have no seats."""
    if step < 2:
        command.pop("seats", None)
    return command


class Reference:
    def __init__(self, level):
        self.level = level
        self.rooms, self.bookings, self.requests, self.blocks, self.series = {}, {}, {}, {}, {}
        self.quotas, self.sent = {}, []
        self.numbers = dict.fromkeys(["booking", "series", "waiting", "block"], 0)
        self.hours, self.time, self.confirm_minutes = (0, DAY), 0, None

    def answer(self, command):
        before = copy.deepcopy(self.__dict__)
        try:
            method = getattr(self, "do_" + command["do"], None)
            refuse(() if method else {"unknown_command"})
            short = command["do"] in LISTS and "first" in command
            need(not short or whole(command["first"], 1))
            result = method(command) or {}
            if short:
                result[LISTS[command["do"]]] = result[LISTS[command["do"]]][: command["first"]]
            self.try_waiting()
        except Refused as refusal:
            self.__dict__.update(before)
            return {"ok": False, "error": refusal.code}
        return {"ok": True, **result}

    def next(self, kind):
        self.numbers[kind] += 1
        return self.numbers[kind]

    def try_waiting(self):
        for number in sorted(self.requests):
            request = self.requests[number]
            if request["start"] < self.time:
                del self.requests[number]
            elif not self.problems(request):
                del self.requests[number]
                self.create(request)

    def minutes(self, *numbers):
        persons = {self.bookings[n]["person"] for n in numbers}
        return {"minutes": sum(b["end"] - b["start"] for b in self.bookings.values() if b["person"] in persons)} if self.level >= 4 else {}

    def period(self, command, name, length):
        value = command.get(name, self.time // length)
        need(whole(value, 0))
        return value

    @staticmethod
    def named(name):
        name = name.strip()
        need(1 <= len(name) <= 12)
        return name

    def block_gap(self, one, other):
        """From requirement 18 on the gap counts towards blocks, too."""
        return self.gap(one, other) if self.level >= 18 else 0

    # rules
    def parts(self, room):
        return set(self.rooms[room]["parts"]) | {room}

    def in_way(self, room):
        return [other for other in self.rooms if self.parts(room) & self.parts(other)]

    def gap(self, one, other):
        return max(self.rooms[one]["gap"], self.rooms[other]["gap"])

    def problems(self, wish, ignored=(), also=()):
        """The errors of a wished booking; `also` are bookings to count besides the present ones."""
        room, start, end = wish["room"], wish["start"], wish["end"]
        errors = set()
        others = [b for n, b in self.bookings.items() if n not in ignored] + list(also)
        if start < self.time:
            errors.add("past")
        if wish["people"] > self.rooms[room]["seats"]:
            errors.add("too_small")
        if self.level >= 3 and (start // DAY != (end - 1) // DAY or start % DAY < self.hours[0] or (end - 1) % DAY + 1 > self.hours[1]):
            errors.add("outside_hours")
        near = self.in_way(room)
        if any(b["room"] in near and b["start"] - self.block_gap(room, b["room"]) < end and start < b["end"] + self.block_gap(room, b["room"])
               for b in self.blocks.values()):
            errors.add("blocked")
        quota = self.quotas.get(wish["person"])
        if quota is not None:
            used = sum(b["end"] - b["start"] for b in others if b["person"] == wish["person"] and b["start"] // WEEK == start // WEEK)
            if used + end - start > quota:
                errors.add("over_quota")
        if any(b["room"] in near and b["start"] - self.gap(room, b["room"]) < end and start < b["end"] + self.gap(room, b["room"])
               for b in others):
            errors.add("taken")
        return errors

    def tell(self, kind, number):
        b = self.bookings[number]
        self.sent.append((b["person"], {"kind": kind, "booking": number, "room": b["room"], "start": b["start"], "end": b["end"]}))

    def create(self, wish):
        number = self.next("booking")
        self.bookings[number] = {k: wish[k] for k in ("room", "start", "end", "person", "people")} | {"confirmed": False}
        self.tell("booked", number)
        return number

    def end(self, numbers):
        for number in sorted(numbers):
            self.tell("cancelled", number)
            del self.bookings[number]

    def known_room(self, room):
        refuse(() if room in self.rooms else {"unknown_room"})

    def listed_rooms(self):
        return sorted(self.rooms, key=lambda r: (self.rooms[r]["seats"] * (-1 if self.level >= 18 else 1), r))

    # commands
    def do_add_room(self, c):
        need(whole(c.get("seats", 10**9 if self.level < 2 else None), 1))
        room = self.named(c["room"])
        refuse({"exists"} if room in self.rooms else ())
        self.rooms[room] = {"seats": c.get("seats", 10**9), "gap": 0, "parts": []}

    def do_rooms(self, c):
        return {"rooms": [{"room": r, "seats": self.rooms[r]["seats"]} for r in self.listed_rooms()]}

    def times(self, c):
        need(whole(c["start"], 0), whole(c["end"], 0))
        need(c["end"] > c["start"])

    def do_book(self, c):
        self.times(c)
        wish = {"people": 1, **c}
        need(whole(wish["people"], 1))
        self.known_room(c["room"])
        errors = self.problems(wish)
        if errors == {"taken"} and c.get("wait"):
            number = self.next("waiting")
            self.requests[number] = {k: wish[k] for k in ("room", "start", "end", "person", "people")}
            return {"waiting": number}
        refuse(errors)
        number = self.create(wish)
        return {"booking": number, **self.minutes(number)}

    def changeable(self, number):
        refuse(() if number in self.bookings else {"unknown_booking"})
        return {"past"} if self.bookings[number]["start"] < self.time else set()

    def do_cancel(self, c):
        refuse(self.changeable(c["booking"]))
        self.end([c["booking"]])

    def do_bookings(self, c):
        self.known_room(c["room"])
        fields = ("start", "end", "person") + (("people",) if self.level >= 2 else ())
        found = sorted((b["start"], n) for n, b in self.bookings.items() if b["room"] == c["room"])
        return {"bookings": [{"booking": n, **{f: self.bookings[n][f] for f in fields}} for _, n in found]}

    def do_set_hours(self, c):
        need(whole(c["open"], 0), whole(c["close"], 0))
        need(c["open"] < c["close"] <= DAY)
        before, self.hours = self.hours, (c["open"], c["close"])
        return {"before": dict(zip(("open", "close"), before))}

    def do_move(self, c):
        self.times(c)
        self.known_room(c["room"])
        number = c["booking"]
        errors = self.changeable(number)
        booking = self.bookings[number]
        place = {k: c[k] for k in ("room", "start", "end")}
        refuse(errors | self.problems({**booking, **place}, ignored=[number]))
        booking.update(place, confirmed=False)
        self.tell("moved", number)
        return self.minutes(number)

    def do_set_gap(self, c):
        need(whole(c["minutes"], 0))
        self.known_room(c["room"])
        before, self.rooms[c["room"]]["gap"] = self.rooms[c["room"]]["gap"], c["minutes"]
        return {"before": before}

    def free(self, room, day):
        start, end = max(day * DAY + self.hours[0], self.time), day * DAY + self.hours[1]
        near = self.in_way(room)
        busy = [(b["start"] - self.block_gap(room, b["room"]), b["end"] + self.block_gap(room, b["room"]))
                for b in self.blocks.values() if b["room"] in near]
        busy += [(b["start"] - self.gap(room, b["room"]), b["end"] + self.gap(room, b["room"]))
                 for b in self.bookings.values() if b["room"] in near]
        found = []
        for busy_start, busy_end in sorted(busy):
            if busy_start > start:
                found.append((start, min(busy_start, end)))
            start = max(start, busy_end)
        found.append((start, end))
        return [(s, e) for s, e in found if s < e]

    def do_free(self, c):
        day = self.period(c, "day", DAY)
        self.known_room(c["room"])
        return {"free": [{"start": s, "end": e} for s, e in self.free(c["room"], day)]}

    def do_messages(self, c):
        return {"messages": [m for person, m in self.sent if person == c["person"]]}

    def do_book_series(self, c):
        self.times(c)
        wish = {"people": 1, **c}
        need(whole(wish["people"], 1), whole(c["every"], 1), whole(c["times"], 1))
        self.known_room(c["room"])
        numbers = []
        for i in range(c["times"]):
            shift = i * c["every"] * DAY
            one = {**wish, "start": c["start"] + shift, "end": c["end"] + shift}
            refuse(self.problems(one))
            numbers.append(self.create(one))
        series = self.next("series")
        self.series[series] = numbers
        return {"series": series, "bookings": numbers, **self.minutes(*numbers)}

    def do_cancel_series(self, c):
        left = [n for n in self.series.get(c["series"], []) if n in self.bookings and self.bookings[n]["start"] >= self.time]
        refuse(() if left else {"unknown_series"})
        self.end(left)
        return {"cancelled": len(left)}

    def do_set_quota(self, c):
        need(c["minutes"] is None or whole(c["minutes"], 0))
        before, self.quotas[c["person"]] = self.quotas.get(c["person"]), c["minutes"]
        return {"before": before}

    def do_waiting(self, c):
        self.known_room(c["room"])
        fields = ("start", "end", "person", "people")
        return {"waiting": [{"waiting": n, **{f: r[f] for f in fields}} for n, r in sorted(self.requests.items(), reverse=True) if r["room"] == c["room"]]}

    def do_cancel_waiting(self, c):
        refuse(() if c["waiting"] in self.requests else {"unknown_waiting"})
        del self.requests[c["waiting"]]

    def do_block(self, c):
        self.times(c)
        self.known_room(c["room"])
        refuse({"past"} if c["start"] < self.time else ())
        near = self.in_way(c["room"])
        self.end([n for n, b in self.bookings.items() if b["room"] in near and b["start"] < c["end"] and c["start"] < b["end"]
                  and b["start"] >= self.time])
        number = self.next("block")
        self.blocks[number] = {k: c[k] for k in ("room", "start", "end")}
        return {"block": number}

    def do_blocks(self, c):
        self.known_room(c["room"])
        return {"blocks": [{"block": n, "start": b["start"], "end": b["end"]} for n, b in sorted(self.blocks.items(), reverse=True)
                           if b["room"] == c["room"]]}

    def do_unblock(self, c):
        refuse(() if c["block"] in self.blocks else {"unknown_block"})
        del self.blocks[c["block"]]

    def do_remove_room(self, c):
        self.known_room(c["room"])
        gone = {r for r in self.rooms if r == c["room"] or c["room"] in self.rooms[r]["parts"]}
        for number in [n for n, b in self.bookings.items() if b["room"] in gone and b["start"] < self.time]:
            del self.bookings[number]
        self.end([n for n, b in self.bookings.items() if b["room"] in gone])
        self.requests = {n: r for n, r in self.requests.items() if r["room"] not in gone}
        self.blocks = {n: b for n, b in self.blocks.items() if b["room"] not in gone}
        for room in gone:
            del self.rooms[room]

    def do_swap(self, c):
        first, second = c["first"], c["second"]
        need(first != second)
        errors = self.changeable(first) | self.changeable(second)
        one, two = self.bookings[first], self.bookings[second]
        place = ("room", "start", "end")
        new_one = {**one, **{k: two[k] for k in place}}
        new_two = {**two, **{k: one[k] for k in place}}
        errors |= self.problems(new_one, ignored=[first, second], also=[new_two])
        errors |= self.problems(new_two, ignored=[first, second], also=[new_one])
        refuse(errors)
        self.bookings[first], self.bookings[second] = {**new_one, "confirmed": False}, {**new_two, "confirmed": False}
        for number in sorted([first, second]):
            self.tell("moved", number)
        return self.minutes(first, second)

    def do_find(self, c):
        need(whole(c["people"], 1), whole(c["minutes"], 1))
        day = self.period(c, "day", DAY)
        found = [(start, position, room) for position, room in enumerate(self.listed_rooms()) if self.rooms[room]["seats"] >= c["people"]
                 for start, end in self.free(room, day) if end - start >= c["minutes"]]
        refuse(() if found else {"nothing_free"})
        return {"room": min(found)[2], "start": min(found)[0]}

    def do_join(self, c):
        parts, room = c["parts"], self.named(c["room"])
        need(len(parts) >= 2, len(set(parts)) == len(parts), not any(self.rooms[p]["parts"] for p in parts if p in self.rooms))
        for part in parts:
            self.known_room(part)
        refuse({"exists"} if room in self.rooms else ())
        self.rooms[room] = {"seats": sum(self.rooms[p]["seats"] for p in parts), "gap": 0, "parts": parts}

    def do_now(self, c):
        need(whole(c["time"], self.time))
        self.time = c["time"]
        if self.confirm_minutes is not None:
            self.end([n for n, b in self.bookings.items() if not b["confirmed"] and self.time <= b["start"] < self.time + self.confirm_minutes])

    def do_confirm(self, c):
        refuse(self.changeable(c["booking"]))
        self.bookings[c["booking"]]["confirmed"] = True

    def do_set_confirm(self, c):
        need(c["minutes"] is None or whole(c["minutes"], 1))
        before, self.confirm_minutes = self.confirm_minutes, c["minutes"]
        return {"before": before}

    def do_usage(self, c):
        number = self.period(c, "week", WEEK)
        week = [b for b in self.bookings.values() if b["start"] // WEEK == number]
        return {"rooms": [{"room": r, "minutes": sum(b["end"] - b["start"] for b in week if r in self.parts(b["room"]))}
                          for r in self.listed_rooms()]}

    def do_rename_person(self, c):
        old, new = c["person"], c["name"]
        for thing in [*self.bookings.values(), *self.requests.values()]:
            if thing["person"] == old:
                thing["person"] = new
        self.sent = [(new if person == old else person, m) for person, m in self.sent]
        quota = self.quotas.pop(old, None)
        if self.quotas.get(new) is None:
            self.quotas[new] = quota

    def do_plan(self, c):
        day = self.period(c, "day", DAY)
        rooms = self.listed_rooms()
        found = sorted(((b["start"], rooms.index(b["room"]), n) for n, b in self.bookings.items() if b["start"] // DAY == day))
        fields = ("room", "start", "end", "person", "people", "confirmed")
        return {"bookings": [{"booking": n, **{f: self.bookings[n][f] for f in fields}} for _, _, n in found]}
