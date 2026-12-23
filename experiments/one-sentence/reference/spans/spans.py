"""Calendars of time spans: busy times, free times, groups of calendars."""

import functools
import os
import re
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

STEP = int(os.environ.get("REFERENCE_STEP", "20"))
"""The requirement after which the library behaves."""

TITLES_STEP = 5
TAGS_STEP = 8
TENTATIVE_STEP = 9
TENTATIVE_BLOCKS_STEP = 15

DAY = 24 * 60
ORIGIN = datetime(2000, 1, 1)
LIMIT = int((datetime(2100, 1, 1) - ORIGIN).total_seconds()) // 60
"""The first minute after the last allowed one."""


# %% errors


class SpansError(Exception):
    """Base of all errors of the library."""


class BadTime(SpansError):
    """Something is not a time."""


class BadSpan(SpansError):
    """A start is not before its end."""


class BadValue(SpansError):
    """An argument has a wrong type or value."""


class BadName(SpansError):
    """Something is not a name."""


class BadText(SpansError):
    """A text is not a saved calendar."""


class NotFound(SpansError):
    """Nothing is stored under an id or name."""


class Locked(SpansError):
    """The calendar is locked."""


# %% checks of single arguments

TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}")
CLOCK = re.compile(r"([01][0-9]|2[0-3]):([0-5][0-9])")
NAME = re.compile(r"[A-Za-z0-9-]{1,20}")


def parse_time(value):
    """The minutes from the origin to a time."""
    if not isinstance(value, str) or not TIME.fullmatch(value):
        raise BadTime(f"not a time: {value!r}")
    try:
        moment = datetime.strptime(value, "%Y-%m-%d %H:%M")
    except ValueError:
        raise BadTime(f"not a time: {value!r}") from None
    minute = (moment - ORIGIN) // timedelta(minutes=1)
    if not 0 <= minute < LIMIT:
        raise BadTime(f"not in the years 2000 to 2099: {value!r}")
    return minute


def format_time(minute):
    """The text of a time."""
    return (ORIGIN + timedelta(minutes=minute)).strftime("%Y-%m-%d %H:%M")


def parse_clock(value, is_end=False):
    """The minutes from midnight to a time of day."""
    if is_end and isinstance(value, str) and value == "24:00":
        return DAY
    match = CLOCK.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise BadTime(f"not a time of day: {value!r}")
    return int(match[1]) * 60 + int(match[2])


def format_clock(minute):
    """The text of a time of day."""
    return f"{minute // 60:02}:{minute % 60:02}"


def check_integer(value, lowest=None, highest=None):
    """Return an integer within the limits."""
    if not isinstance(value, int) or isinstance(value, bool):
        raise BadValue(f"not an integer: {value!r}")
    if lowest is not None and value < lowest:
        raise BadValue(f"less than {lowest}: {value}")
    if highest is not None and value > highest:
        raise BadValue(f"more than {highest}: {value}")
    return value


def check_flag(value):
    """Return a value that is True or False."""
    if not isinstance(value, bool):
        raise BadValue(f"neither True nor False: {value!r}")
    return value


def check_title(value):
    """Return a title."""
    if not isinstance(value, str):
        raise BadValue(f"not a string: {value!r}")
    return value


def clean_name(value):
    """The stored form of a name."""
    stripped = value.strip(" ") if isinstance(value, str) else ""
    if not NAME.fullmatch(stripped):
        raise BadName(f"not a name: {value!r}")
    return stripped.lower()


def clean_tags(value):
    """The stored form of a list of tags."""
    if not isinstance(value, (list, tuple)):
        raise BadValue(f"not a list or tuple: {value!r}")
    return tuple(sorted({clean_name(tag) for tag in value}))


def optional(check, value):
    """Check a value unless it is None."""
    return None if value is None else check(value)


def check_span(start, end):
    """Refuse a start that is not before its end."""
    if start >= end:
        raise BadSpan("the start is not before the end")


# %% arithmetic on lists of (start, end) in minutes


def join(spans):
    """Sort spans and join those that overlap or touch."""
    joined = []
    for start, end in sorted(spans):
        if joined and start <= joined[-1][1]:
            joined[-1] = (joined[-1][0], max(end, joined[-1][1]))
        else:
            joined.append((start, end))
    return joined


def cut(spans, start, end):
    """The parts of spans between two times."""
    parts = ((max(start, first), min(end, last)) for first, last in spans)
    return [(first, last) for first, last in parts if first < last]


def gaps(joined, start, end):
    """What joined spans leave open between two times."""
    open_spans = []
    position = start
    for first, last in cut(joined, start, end):
        if position < first:
            open_spans.append((position, first))
        position = last
    if position < end:
        open_spans.append((position, end))
    return open_spans


def intersect(left, right):
    """The time covered by both of two joined lists."""
    common = []
    left_index = right_index = 0
    while left_index < len(left) and right_index < len(right):
        start = max(left[left_index][0], right[right_index][0])
        end = min(left[left_index][1], right[right_index][1])
        if start < end:
            common.append((start, end))
        if left[left_index][1] <= right[right_index][1]:
            left_index += 1
        else:
            right_index += 1
    return common


def show(spans, minutes=1):
    """The pairs of texts of all spans that are long enough."""
    return [
        [format_time(start), format_time(end)]
        for start, end in spans
        if end - start >= minutes
    ]


# %% entries


@dataclass(frozen=True)
class Entry:
    """One stored span of time."""

    id: int
    start: int
    end: int
    title: str = ""
    tags: tuple = ()
    tentative: bool = False

    @property
    def order(self):
        """The place of the entry in every list."""
        return (self.start, self.end, self.id)

    @property
    def span(self):
        """The time the entry covers."""
        return (self.start, self.end)

    def as_dict(self):
        """What a caller sees of the entry."""
        shown = {
            "id": self.id,
            "start": format_time(self.start),
            "end": format_time(self.end),
        }
        if STEP >= TITLES_STEP:
            shown["title"] = self.title
        if STEP >= TAGS_STEP:
            shown["tags"] = list(self.tags)
        if STEP >= TENTATIVE_STEP:
            shown["tentative"] = self.tentative
        return shown

    def as_line(self):
        """The entry's line in a saved calendar, without its line end."""
        title = self.title.replace("\\", "\\\\")
        title = title.replace("\n", "\\n").replace("\r", "\\r")
        certainty = "tentative" if self.tentative else "firm"
        fields = ["entry", str(self.id), *show([self.span])[0]]
        return "|".join([*fields, certainty, ",".join(self.tags), title])


# %% calendars


def changes_contents(method):
    """Make a method respect the lock, be one undo step, and fail cleanly."""

    @functools.wraps(method)
    def guarded(self, *arguments, **named):
        if self._locked:
            raise Locked("the calendar is locked")
        before = (dict(self._entries), dict(self._hours), self._next_id)
        try:
            result = method(self, *arguments, **named)
        except BaseException:
            self._entries, self._hours, self._next_id = before
            raise
        if (self._entries, self._hours) != before[:2]:
            self._history.append(before[:2])
        return result

    return guarded


class Calendar:
    """Entries and working hours."""

    def __init__(self):
        self._entries = {}
        self._hours = {}
        self._next_id = 1
        self._history = []
        self._locked = False

    # %% inner helpers

    def _sorted(self, tag=None):
        """The entries, or those with a tag, in order."""
        chosen = (
            entry
            for entry in self._entries.values()
            if tag is None or tag in entry.tags
        )
        return sorted(chosen, key=lambda entry: entry.order)

    def _find(self, id):
        """The entry with an id."""
        if id not in self._entries:
            raise NotFound(f"no entry {id}")
        return self._entries[id]

    def _store_new(self, start, end, title, tags, tentative):
        """Store a new entry and return its id."""
        id = self._next_id
        self._entries[id] = Entry(id, start, end, title, tags, tentative)
        self._next_id += 1
        return id

    def _busy(self, tag, tentative):
        """The joined busy spans of all time."""
        return join(
            entry.span
            for entry in self._sorted(tag)
            if tentative or not entry.tentative
        )

    def _working(self, start, end):
        """The joined spans of working hours that matter between two times."""
        if not self._hours:
            return [(start, end)]
        spans = []
        for day in range(start // DAY, (end - 1) // DAY + 1):
            weekday = (day + ORIGIN.weekday()) % 7 + 1
            if weekday in self._hours:
                first, last = self._hours[weekday]
                spans.append((day * DAY + first, day * DAY + last))
        return join(spans)

    def _free(self, start, end, tentative):
        """The free spans between two times."""
        return intersect(
            gaps(self._busy(None, tentative), start, end), self._working(start, end)
        )

    # %% single entries

    @changes_contents
    def add(self, start, end, title="", tags=(), tentative=False):
        """Store an entry and return its id."""
        start, end = parse_time(start), parse_time(end)
        title, tags = check_title(title), clean_tags(tags)
        check_flag(tentative)
        check_span(start, end)
        return self._store_new(start, end, title, tags, tentative)

    def get(self, id):
        """The dict of one entry."""
        return self._find(check_integer(id)).as_dict()

    @changes_contents
    def remove(self, id):
        """Delete an entry and return its dict."""
        entry = self._find(check_integer(id))
        del self._entries[entry.id]
        return entry.as_dict()

    @changes_contents
    def change(
        self, id, start=None, end=None, title=None, tags=None, tentative=None
    ):
        """Change the given parts of an entry and return its new dict."""
        check_integer(id)
        given = {
            "start": optional(parse_time, start),
            "end": optional(parse_time, end),
            "title": optional(check_title, title),
            "tags": optional(clean_tags, tags),
            "tentative": optional(check_flag, tentative),
        }
        given = {part: value for part, value in given.items() if value is not None}
        if "start" in given and "end" in given:
            check_span(given["start"], given["end"])
        entry = replace(self._find(id), **given)
        check_span(entry.start, entry.end)
        self._entries[id] = entry
        return entry.as_dict()

    @changes_contents
    def repeat(self, id, days, count):
        """Copy an entry to later days and return the new ids."""
        check_integer(id)
        check_integer(days, lowest=1)
        check_integer(count, lowest=1)
        entry = self._find(id)
        if entry.end + days * count * DAY >= LIMIT:
            raise BadTime("a copy would be after the year 2099")
        return [
            self._store_new(
                entry.start + number * days * DAY,
                entry.end + number * days * DAY,
                entry.title,
                entry.tags,
                entry.tentative,
            )
            for number in range(1, count + 1)
        ]

    # %% many entries

    def entries(self, tag=None):
        """The dicts of all entries, or of those with a tag."""
        tag = optional(clean_name, tag)
        return [entry.as_dict() for entry in self._sorted(tag)]

    def tags(self):
        """All tags in use."""
        return sorted({tag for entry in self._entries.values() for tag in entry.tags})

    @changes_contents
    def rename_tag(self, old, new):
        """Replace a tag everywhere and return the ids of its entries."""
        old, new = clean_name(old), clean_name(new)
        holders = self._sorted(old)
        if not holders:
            raise NotFound(f"no entry has the tag {old}")
        for entry in holders:
            tags = tuple(sorted({*entry.tags} - {old} | {new}))
            self._entries[entry.id] = replace(entry, tags=tags)
        return sorted(entry.id for entry in holders)

    def conflicts(self):
        """The pairs of ids of entries that overlap."""
        pairs = []
        running = []
        for entry in self._sorted():
            running = [other for other in running if other.end > entry.start]
            pairs.extend(sorted([other.id, entry.id]) for other in running)
            running.append(entry)
        return sorted(pairs)

    @changes_contents
    def clear(self, start, end, tag=None):
        """Empty the time between two times and return the ids touched."""
        start, end = parse_time(start), parse_time(end)
        tag = optional(clean_name, tag)
        check_span(start, end)
        touched = sorted(
            entry.id
            for entry in self._sorted(tag)
            if entry.start < end and start < entry.end
        )
        for id in touched:
            entry = self._entries.pop(id)
            if entry.start < start:
                self._entries[id] = replace(entry, end=start)
                if end < entry.end:
                    self._store_new(
                        end, entry.end, entry.title, entry.tags, entry.tentative
                    )
            elif end < entry.end:
                self._entries[id] = replace(entry, start=end)
        return touched

    # %% questions about time

    def busy(self, start, end, tag=None, tentative=STEP >= TENTATIVE_BLOCKS_STEP):
        """The busy stretches between two times."""
        start, end = parse_time(start), parse_time(end)
        tag = optional(clean_name, tag)
        check_flag(tentative)
        check_span(start, end)
        return show(cut(self._busy(tag, tentative), start, end))

    def free(self, start, end, minutes=1, tentative=STEP >= TENTATIVE_BLOCKS_STEP):
        """The free stretches of some length between two times."""
        start, end = parse_time(start), parse_time(end)
        check_integer(minutes, lowest=1)
        check_flag(tentative)
        check_span(start, end)
        return show(self._free(start, end, tentative), minutes)

    def totals(self, start, end):
        """The minutes covered by each tag between two times."""
        start, end = parse_time(start), parse_time(end)
        check_span(start, end)
        minutes = {
            tag: sum(
                last - first for first, last in cut(self._busy(tag, True), start, end)
            )
            for tag in self.tags()
        }
        return {tag: total for tag, total in minutes.items() if total}

    # %% working hours

    @changes_contents
    def set_hours(self, weekday, start, end):
        """Set the working hours of a weekday."""
        check_integer(weekday, lowest=1, highest=7)
        start, end = parse_clock(start), parse_clock(end, is_end=True)
        check_span(start, end)
        self._hours[weekday] = (start, end)

    @changes_contents
    def clear_hours(self, weekday):
        """Take the working hours of a weekday away."""
        self._hours.pop(check_integer(weekday, lowest=1, highest=7), None)

    def hours(self):
        """The working hours, one list per weekday that has some."""
        return [
            [weekday, format_clock(start), format_clock(end)]
            for weekday, (start, end) in sorted(self._hours.items())
        ]

    # %% lock and undo

    def lock(self):
        """Refuse changes from now on."""
        self._locked = True

    def unlock(self):
        """Allow changes again."""
        self._locked = False

    def locked(self):
        """Whether changes are refused."""
        return self._locked

    def undo(self):
        """Take back the latest change; False if there is none."""
        if self._locked:
            raise Locked("the calendar is locked")
        if not self._history:
            return False
        self._entries, self._hours = self._history.pop()
        return True

    # %% text

    def to_text(self):
        """The contents as text."""
        lines = [f"spans|{self._next_id}"]
        lines += [f"hours|{day}|{start}|{end}" for day, start, end in self.hours()]
        lines += [entry.as_line() for entry in self._sorted()]
        return "".join(line + "\n" for line in lines)


# %% reading a saved calendar

NUMBER = re.compile(r"[1-9][0-9]*")
ESCAPE = re.compile(r"\\(.)")
ESCAPED = {"\\": "\\", "n": "\n", "r": "\r"}


def parse_number(text):
    """A positive integer in its shortest form."""
    if not NUMBER.fullmatch(text):
        raise BadText(f"not a number: {text!r}")
    return int(text)


def parse_line(calendar, line):
    """Put what one line after the first says into a calendar."""
    kind, *fields = line.split("|", 6)
    if kind == "hours" and len(fields) == 3:
        calendar.set_hours(parse_number(fields[0]), *fields[1:])
        return
    if kind != "entry" or len(fields) != 6:
        raise BadText(f"unknown line: {line!r}")
    id = parse_number(fields[0])
    start, end = parse_time(fields[1]), parse_time(fields[2])
    check_span(start, end)
    tags = clean_tags(fields[4].split(",")) if fields[4] else ()
    title = ESCAPE.sub(lambda match: ESCAPED.get(match[1], ""), fields[5])
    if id >= calendar._next_id:
        raise BadText(f"the id {id} is not below the next id")
    calendar._entries[id] = Entry(
        id, start, end, title, tags, fields[3] == "tentative"
    )


def from_text(text):
    """The calendar that was saved as a text."""
    if not isinstance(text, str):
        raise BadValue(f"not a string: {text!r}")
    first, *lines = text.split("\n")
    calendar = Calendar()
    try:
        kind, _, number = first.partition("|")
        if kind != "spans":
            raise BadText("the first line is missing")
        calendar._next_id = parse_number(number)
        for line in lines[:-1]:
            parse_line(calendar, line)
    except (SpansError, ValueError) as error:
        raise BadText(str(error)) from None
    if calendar.to_text() != text:
        raise BadText("not in the form in which calendars are saved")
    calendar._history.clear()
    return calendar


# %% groups


class Group:
    """Calendars under names."""

    def __init__(self):
        self._calendars = {}

    def put(self, name, calendar):
        """Store a calendar under a name."""
        name = clean_name(name)
        if not isinstance(calendar, Calendar):
            raise BadValue(f"not a calendar: {calendar!r}")
        self._calendars[name] = calendar

    def drop(self, name):
        """Take a calendar out."""
        name = clean_name(name)
        if name not in self._calendars:
            raise NotFound(f"no calendar {name}")
        del self._calendars[name]

    def names(self):
        """The names of all calendars."""
        return sorted(self._calendars)

    def free(self, start, end, minutes=1):
        """The stretches in which all calendars are free."""
        start, end = parse_time(start), parse_time(end)
        check_integer(minutes, lowest=1)
        check_span(start, end)
        common = [(start, end)]
        for calendar in self._calendars.values():
            common = intersect(common, calendar._free(start, end, True))
        return show(common, minutes)

    def available(self, start, end):
        """The names of the calendars that are free all the time."""
        start, end = parse_time(start), parse_time(end)
        check_span(start, end)
        return [
            name
            for name in self.names()
            if self._calendars[name]._free(start, end, True) == [(start, end)]
        ]
