"""A small calendar of time spans.

A time is a string "YYYY-MM-DD HH:MM" in the years 2000 to 2099. A time of day,
as used for working hours, is a string "HH:MM" from "00:00" to "23:59"; the end
of working hours may also be "24:00", the midnight that ends the day.

A name is a string. Spaces (U+0020) at its ends are removed, and what remains
must be 1 to 20 of the characters A-Z, a-z, 0-9 and "-", or BadName is raised.
Capitals become small letters. Only this cleaned form is stored, compared and
returned. A tag is a name.

Every call keeps these rules:

- A call that raises an error changes nothing and uses up no id.
- While a calendar is locked, every method that is able to change its contents
  raises Locked, before any other check. Methods that only read work as usual.
- Each call that changes the contents is one step, which undo takes back as a
  whole. A method that changes contents is marked with _changes_contents, which
  sees to both rules; only undo, which makes no step, is marked otherwise.
- A bad argument raises BadValue, unless another error is named for it. Where
  an integer is asked for, booleans and floats are not integers.
- The first failing check decides the error: first each argument by itself, in
  the order of the signature, then the arguments compared with each other, then
  the arguments compared with what is stored.
- Every list in a result has a fixed order: entries by start, end and id; pairs
  of times by start and end; numbers ascending; strings as Python sorts plain
  strings; other lists as Python compares lists.
- Returned lists and dicts are new and belong to the caller. No list given as an
  argument is kept.
- Strings are copied to plain str, so a subclass cannot change how they compare.

Calendar.to_text saves a calendar as lines, each ending in a line feed, and
from_text reads them back. from_text takes exactly the strings that to_text can
return and raises BadText for every other string.
"""

import re
from datetime import date, datetime, timedelta
from functools import wraps
from itertools import chain, combinations
from operator import attrgetter
from typing import NamedTuple

_TIME_SHAPE = re.compile(r"(20[0-9]{2})-([0-9]{2})-([0-9]{2}) ([0-9]{2}):([0-9]{2})")
# Capitals are listed, as ignoring case would also let in some non-ASCII letters.
_NAME_SHAPE = re.compile(r"[A-Za-z0-9-]{1,20}")
_DAY_TIME_SHAPE = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")
_MIDNIGHT_AT_END = "24:00"
_LAST_DAY = date(2099, 12, 31)
# How the characters that a title cannot keep in saved text are written there.
_ESCAPES = {"\\": "\\\\", "\n": "\\n", "\r": "\\r"}
_UNESCAPES = {written: character for character, written in _ESCAPES.items()}
_ESCAPE_SHAPE = re.compile("|".join(map(re.escape, _UNESCAPES)))


class SpansError(Exception):
    """Base class of all errors of this module."""


class BadValue(SpansError):
    """An argument has the wrong type or is not an allowed value."""


class BadTime(SpansError):
    """A value is not a time."""


class BadSpan(SpansError):
    """The start of a span is not before its end."""


class BadName(SpansError):
    """A value is not a name."""


class NotFound(SpansError):
    """The calendar has no such entry or tag, or the group no such name."""


class Locked(SpansError):
    """The calendar is locked, so its contents cannot be changed."""


class BadText(SpansError):
    """A string is not the saved text of any calendar."""


def _describe(value):
    """Name a bad value in an error message, without ever failing."""
    # The repr of other types can itself raise, as for very large integers.
    if isinstance(value, str):
        return str.__repr__(value)
    return f"a value of type {type(value).__name__}"


def _parse_time(value):
    match = _TIME_SHAPE.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise BadTime(f"not a time: {_describe(value)}")
    try:
        return datetime(*map(int, match.groups()))
    except ValueError as error:
        raise BadTime(f"not a time: {_describe(value)}") from error


def _plain(text):
    """Return the characters of a string, or of a subclass of it, as a str."""
    return str.__str__(text)


def _clean_time(value):
    _parse_time(value)
    return _plain(value)


def _clean_day_time(value):
    if isinstance(value, str) and _DAY_TIME_SHAPE.fullmatch(value):
        return _plain(value)
    raise BadTime(f"not a time of day: {_describe(value)}")


def _clean_end_of_hours(value):
    if isinstance(value, str) and _plain(value) == _MIDNIGHT_AT_END:
        return _MIDNIGHT_AT_END
    return _clean_day_time(value)


def _clean_name(value):
    """Return a name in the only form in which the library uses it."""
    if isinstance(value, str):
        name = _plain(value).strip(" ")
        # The shape is checked first: lower() turns some other letters into ASCII.
        if _NAME_SHAPE.fullmatch(name):
            return name.lower()
    raise BadName(f"not a name: {_describe(value)}")


def _clean_optional_tag(value):
    return None if value is None else _clean_name(value)


def _clean_tags(value):
    """Return the tags of a list or tuple, each once and in order."""
    if not isinstance(value, (list, tuple)):
        raise BadValue(f"not a list or tuple of tags: {_describe(value)}")
    return tuple(sorted({_clean_name(tag) for tag in value}))


def _replace_tag(tags, old, new):
    """Return the tags with new in the place of old, each once and in order."""
    return _clean_tags([new if tag == old else tag for tag in tags])


def _check_order(start, end, first, last):
    """Raise BadSpan if first, the value of start, is not before that of end."""
    if first >= last:
        raise BadSpan(f"start {start} is not before end {end}")


def _check_span(start, end):
    # Both times are parsed first, so BadTime takes precedence over BadSpan.
    _check_order(start, end, _parse_time(start), _parse_time(end))


def _clean_title(value):
    if not isinstance(value, str):
        raise BadValue(f"not a title: {_describe(value)}")
    return _plain(value)


def _escape(title):
    return title.translate(str.maketrans(_ESCAPES))


def _unescape(written):
    return _ESCAPE_SHAPE.sub(lambda match: _UNESCAPES[match[0]], written)


def _clean_tentative(value):
    # bool cannot be subclassed, so this lets in True and False only.
    if not isinstance(value, bool):
        raise BadValue(f"not True or False: {_describe(value)}")
    return value


def _check_changes(start, end, title, tags, tentative):
    """Check the new parts of an entry and return those that are given."""
    cleaners = {
        "start": (start, _clean_time),
        "end": (end, _clean_time),
        "title": (title, _clean_title),
        "tags": (tags, _clean_tags),
        "tentative": (tentative, _clean_tentative),
    }
    changes = {
        part: clean(value)
        for part, (value, clean) in cleaners.items()
        if value is not None
    }
    if "start" in changes and "end" in changes:
        _check_span(changes["start"], changes["end"])
    return changes


def _check_integer(value):
    if not isinstance(value, int) or isinstance(value, bool):
        raise BadValue(f"not an integer: {_describe(value)}")


def _check_positive(value):
    _check_integer(value)
    if value < 1:
        raise BadValue("an integer of at least 1 is needed")


def _check_stretch_arguments(start, end, minutes):
    """Check each by itself the arguments that every search for free time has."""
    _parse_time(start)
    _parse_time(end)
    _check_positive(minutes)


def _clean_weekday(value):
    """Return a weekday, from 1 for Monday to 7 for Sunday, as a plain int."""
    _check_integer(value)
    # A subclass must not change how the day compares or is looked up.
    weekday = int.__int__(value)
    if not 1 <= weekday <= 7:
        raise BadValue("a weekday from 1 to 7 is needed")
    return weekday


def _clean_hours(start, end):
    """Return the working hours of a day as a (start, end) of times of day."""
    start, end = _clean_day_time(start), _clean_end_of_hours(end)
    # Times of day have a fixed width, so they compare correctly as strings.
    _check_order(start, end, start, end)
    return start, end


class _Span(NamedTuple):
    start: str
    end: str


class _Entry(NamedTuple):
    # The order of the fields is the order in which entries are listed. Ids are
    # unique, so the title never decides it.
    start: str
    end: str
    id: int
    title: str
    tags: tuple
    tentative: bool

    def as_dict(self):
        return {
            "id": self.id,
            "start": self.start,
            "end": self.end,
            "title": self.title,
            "tags": list(self.tags),
            "tentative": self.tentative,
        }

    def as_line(self):
        """Return the line of saved text for this entry, without its end."""
        kind = "tentative" if self.tentative else "firm"
        return (
            f"entry|{self.id}|{self.start}|{self.end}|{kind}|"
            f"{','.join(self.tags)}|{_escape(self.title)}"
        )


def _clip(entries, start, end):
    """Yield the part of each entry between start and end, if it has one."""
    # Times have a fixed width, so they compare correctly as strings.
    for entry in entries:
        first, last = max(entry.start, start), min(entry.end, end)
        if first < last:
            yield first, last


def _join(spans):
    """Join spans, given in order of start, that overlap or touch."""
    joined = []
    for first, last in spans:
        if joined and first <= joined[-1][1]:
            joined[-1][1] = max(joined[-1][1], last)
        else:
            joined.append([first, last])
    return joined


def _gaps(joined, start, end):
    """Return the stretches from start to end around the joined spans in it.

    A stretch is empty where a span begins at start or stops at end.
    """
    edges = [start, *chain.from_iterable(joined), end]
    return zip(edges[::2], edges[1::2])


def _window(day, start, end):
    """Return the span of the working hours from start to end on a date."""
    end_day = day
    if end == _MIDNIGHT_AT_END:
        # Written as the next day, it joins with hours that begin at 00:00.
        end_day, end = day + timedelta(days=1), "00:00"
    return _Span(f"{day.isoformat()} {start}", f"{end_day.isoformat()} {end}")


def _total_minutes(spans):
    """Return how many minutes spans that do not overlap last together."""
    return sum(_minutes_between(first, last) for first, last in spans)


def _working_spans(hours, start, end):
    """Return the working time from start to end, as joined spans.

    hours holds the (start, end) of each weekday that has working hours.
    """
    first, last = _parse_time(start).date(), _parse_time(end).date()
    days = (first + timedelta(days=n) for n in range((last - first).days + 1))
    windows = (
        _window(day, *hours[day.isoweekday()])
        for day in days
        if day.isoweekday() in hours
    )
    return _join(_clip(windows, start, end))


def _overlap(one, other):
    """Return whether two entries or spans share at least one minute."""
    return one.start < other.end and other.start < one.end


def _outside(entry, span):
    """Return the parts of an entry before and after a span, those it has."""
    parts = entry._replace(end=span.start), entry._replace(start=span.end)
    return [part for part in parts if part.start < part.end]


def _minutes_between(first, last):
    return (_parse_time(last) - _parse_time(first)) // timedelta(minutes=1)


def _long_gaps(joined, start, end, minutes):
    """Return as lists the gaps that last at least the given minutes, 1 or more."""
    # Comparing minutes, not timedeltas, works for integers of any size.
    return [
        [first, last]
        for first, last in _gaps(joined, start, end)
        if _minutes_between(first, last) >= minutes
    ]


def _days_later(time, days):
    """Return the time of the same time of day, the given days later."""
    later = _parse_time(time) + timedelta(days=days)
    return later.isoformat(sep=" ", timespec="minutes")


def _check_last_copy(entry, days, count):
    """Raise BadTime if a repeated copy of an entry would be after 2099."""
    # The end of the last copy is the latest of all times. Comparing numbers of
    # days, before any date is made, works for integers of any size.
    if days * count > (_LAST_DAY - _parse_time(entry.end).date()).days:
        raise BadTime("a copy would be after the year 2099")


def _changes_back(before, after):
    """Return what every key that differs between two dicts held before.

    None stands for no value.
    """
    return {
        key: before.get(key)
        for key in before.keys() | after.keys()
        if before.get(key) != after.get(key)
    }


def _restore(store, changes):
    """Give the keys of a dict what they held before, as noted in changes."""
    for key, value in changes.items():
        if value is None:
            del store[key]
        else:
            store[key] = value


def _needs_unlocked(method):
    """Make a method of Calendar raise Locked while the calendar is locked."""

    # The arguments are passed on unseen, so that nothing is checked before the
    # lock, not even whether they fit the signature.
    @wraps(method)
    def guarded(self, /, *args, **kwargs):
        if self.locked():
            raise Locked("the calendar is locked")
        return method(self, *args, **kwargs)

    return guarded


def _changes_contents(method):
    """Mark a method of Calendar that changes its contents, as one step.

    It raises Locked while the calendar is locked.
    """

    @wraps(method)
    def recorded(self, /, *args, **kwargs):
        before = [dict(store) for store in self._stores()]
        earlier_steps = len(self._steps)
        result = method(self, *args, **kwargs)
        # Steps made by calls within this one are part of its single step.
        del self._steps[earlier_steps:]
        self._record_step(before)
        return result

    return _needs_unlocked(recorded)


class Calendar:
    """A calendar of entries, which may overlap or be equal."""

    # Set here, not in __init__, so that calling __init__ again cannot unlock.
    _locked = False

    # Set up here, not in __init__, so that calling __init__ again keeps the ids
    # that were given and the steps that can be undone.
    def __new__(cls, /, *args, **kwargs):
        calendar = super().__new__(cls)
        calendar._entries = {}  # by id
        calendar._last_id = 0  # never goes down, so no id is given twice
        calendar._hours = {}  # (start, end) by weekday
        # For each step, the changes back for each of the dicts of _stores.
        calendar._steps = []
        return calendar

    @_changes_contents
    def __init__(self):
        """Empty the calendar."""
        self._entries = {}
        self._hours = {}

    def lock(self):
        """Forbid changes to the contents; fine if already locked."""
        self._locked = True

    def unlock(self):
        """Allow changes to the contents; fine if already unlocked."""
        self._locked = False

    def locked(self):
        """Return whether the calendar is locked."""
        return self._locked

    @_changes_contents
    def add(self, start, end, title="", tags=(), tentative=False):
        """Store an entry from start up to, not including, end; return its id."""
        # Each argument is checked by itself before the times are compared.
        start, end = _clean_time(start), _clean_time(end)
        title, tags = _clean_title(title), _clean_tags(tags)
        tentative = _clean_tentative(tentative)
        _check_span(start, end)
        return self._store(_Entry(start, end, None, title, tags, tentative))

    def get(self, id):
        """Return the entry with this id as a new dict."""
        return self._find(id).as_dict()

    @_changes_contents
    def change(
        self, id, start=None, end=None, title=None, tags=None, tentative=None
    ):
        """Change the parts of an entry that are not None; return its new dict."""
        _check_integer(id)
        changes = _check_changes(start, end, title, tags, tentative)
        entry = self._find(id)._replace(**changes)
        # A single new time must also fit the one that the entry keeps.
        _check_span(entry.start, entry.end)
        self._entries[entry.id] = entry
        return entry.as_dict()

    @_changes_contents
    def repeat(self, id, days, count):
        """Copy an entry count times, each days after the one before.

        Return the ids of the copies, in order of time.
        """
        _check_integer(id)
        _check_positive(days)
        _check_positive(count)
        entry = self._find(id)
        _check_last_copy(entry, days, count)
        return [
            self._store(
                entry._replace(
                    start=_days_later(entry.start, days * number),
                    end=_days_later(entry.end, days * number),
                )
            )
            for number in range(1, count + 1)
        ]

    @_changes_contents
    def remove(self, id):
        """Delete the entry with this id and return it as a dict."""
        entry = self._find(id)
        del self._entries[entry.id]
        return entry.as_dict()

    @_changes_contents
    def clear(self, start, end, tag=None):
        """Empty the time from start up to, not including, end.

        If a tag is given, only the entries with that tag are touched. Return
        the ids of the entries that were removed, shortened or split, without
        the ids of the new entries that splitting made.
        """
        start, end = _clean_time(start), _clean_time(end)
        tag = _clean_optional_tag(tag)
        _check_span(start, end)
        span = _Span(start, end)
        hit = (entry for entry in self._sorted_entries(tag) if _overlap(entry, span))
        # By id, so that new ids follow the order of the ids that were split.
        cut = sorted(hit, key=attrgetter("id"))
        for entry in cut:
            self._cut(entry, span)
        return [entry.id for entry in cut]

    @_changes_contents
    def rename_tag(self, old, new):
        """Replace the tag old by new in all entries that have it.

        Return the ids of these entries.
        """
        old, new = _clean_name(old), _clean_name(new)
        tagged = sorted(entry.id for entry in self._sorted_entries(old))
        if not tagged:
            raise NotFound("no entry has this tag")
        for id in tagged:
            entry = self._entries[id]
            self._entries[id] = entry._replace(tags=_replace_tag(entry.tags, old, new))
        return tagged

    @_needs_unlocked
    def undo(self):
        """Take back the latest step that is left; return False if none is."""
        if not self._steps:
            return False
        for store, changes in zip(self._stores(), self._steps.pop()):
            _restore(store, changes)
        return True

    @_changes_contents
    def set_hours(self, weekday, start, end):
        """Set the working hours of a weekday, replacing earlier ones."""
        weekday = _clean_weekday(weekday)
        self._hours[weekday] = _clean_hours(start, end)

    @_changes_contents
    def clear_hours(self, weekday):
        """Take away the working hours of a weekday, if it has any."""
        self._hours.pop(_clean_weekday(weekday), None)

    def hours(self):
        """Return the [weekday, start, end] lists of the working hours, in order."""
        return sorted([weekday, *span] for weekday, span in self._hours.items())

    def entries(self, tag=None):
        """Return the entries as new dicts, sorted by start, end and id.

        If a tag is given, only the entries with that tag are returned.
        """
        tag = _clean_optional_tag(tag)
        return [entry.as_dict() for entry in self._sorted_entries(tag)]

    def tags(self):
        """Return the tags that the entries have, each once and in order."""
        return sorted({tag for entry in self._entries.values() for tag in entry.tags})

    def to_text(self):
        """Return the next id, working hours and entries as lines of text."""
        lines = [f"spans|{self._last_id + 1}"]
        lines += ["hours|{}|{}|{}".format(*day) for day in self.hours()]
        lines += [entry.as_line() for entry in self._sorted_entries(None)]
        return "".join(f"{line}\n" for line in lines)

    def busy(self, start, end, tag=None, tentative=True):
        """Return the busy [start, end] pairs between start and end, in order.

        If a tag is given, only the entries with that tag make time busy. If
        tentative is False, tentative entries make none.
        """
        start, end = _clean_time(start), _clean_time(end)
        tag = _clean_optional_tag(tag)
        tentative = _clean_tentative(tentative)
        _check_span(start, end)
        counted = (
            entry
            for entry in self._sorted_entries(tag)
            if tentative or not entry.tentative
        )
        return _join(_clip(counted, start, end))

    def free(self, start, end, minutes=1, tentative=True):
        """Return the [start, end] pairs between start and end that are free.

        Time is free if it is not busy and, if any weekday has working hours,
        is inside them. Stretches shorter than minutes are left out. If tentative
        is False, tentative entries make no time busy.
        """
        # Each argument is checked by itself before the times are compared.
        _check_stretch_arguments(start, end, minutes)
        tentative = _clean_tentative(tentative)
        start, end = _plain(start), _plain(end)
        return _long_gaps(self._taken(start, end, tentative), start, end, minutes)

    def totals(self, start, end):
        """Return for each tag the minutes it covers between start and end.

        Tentative entries count like all others. Tags with no minutes there are
        left out.
        """
        start, end = _clean_time(start), _clean_time(end)
        _check_span(start, end)
        minutes = {
            tag: _total_minutes(self.busy(start, end, tag=tag)) for tag in self.tags()
        }
        return {tag: number for tag, number in minutes.items() if number}

    def _taken(self, start, end, tentative):
        """Return the joined spans from start to end that are not free."""
        busy = self.busy(start, end, tentative=tentative)
        if not self._hours:
            return busy
        working = _working_spans(self._hours, start, end)
        off_hours = _gaps(working, start, end)
        return _join(sorted(chain(map(tuple, busy), off_hours)))

    def conflicts(self):
        """Return the [id, id] pairs of the entries that overlap, in order.

        Tentative entries count like all others.
        """
        return sorted(
            sorted([one.id, other.id])
            for one, other in combinations(self._entries.values(), 2)
            if _overlap(one, other)
        )

    def _store(self, entry):
        """Keep an entry under a new id and return that id."""
        self._last_id += 1
        self._entries[self._last_id] = entry._replace(id=self._last_id)
        return self._last_id

    def _load_next_id(self, line):
        """Take over the next id from the first line of saved text."""
        next_id = int(line.removeprefix("spans|"))
        if next_id < 1:
            raise BadText("the next id is less than 1")
        self._last_id = next_id - 1

    def _load_line(self, line):
        """Store what a later line of saved text holds, as no step."""
        kind, _, fields = line.partition("|")
        loaders = {"hours": self._load_hours, "entry": self._load_entry}
        if kind not in loaders:
            raise BadText("unknown line")
        loaders[kind](fields)

    def _load_hours(self, fields):
        weekday, start, end = fields.split("|")
        self._hours[_clean_weekday(int(weekday))] = _clean_hours(start, end)

    def _load_entry(self, fields):
        # The title is last, as it is the only field that may contain "|".
        id, start, end, kind, tags, title = fields.split("|", 5)
        id = int(id)
        if not 1 <= id <= self._last_id:
            raise BadText("an id is not from 1 to below the next id")
        _check_span(start, end)
        tags = _clean_tags(tags.split(",") if tags else [])
        tentative = kind == "tentative"
        self._entries[id] = _Entry(start, end, id, _unescape(title), tags, tentative)

    def _cut(self, entry, span):
        """Take the time of a span, which it overlaps, away from an entry."""
        parts = _outside(entry, span)
        if parts:
            # The first part keeps the id; a second one is a new entry.
            self._entries[entry.id] = parts[0]
        else:
            del self._entries[entry.id]
        for part in parts[1:]:
            self._store(part)

    def _stores(self):
        """Return the dicts that together are the contents of the calendar."""
        return self._entries, self._hours

    def _record_step(self, before):
        """Note how to get back to the contents before, if they have changed."""
        step = [_changes_back(old, new) for old, new in zip(before, self._stores())]
        if any(step):
            self._steps.append(step)

    def _sorted_entries(self, tag):
        """Return the entries with a cleaned tag, or all for None, in order."""
        return sorted(
            entry
            for entry in self._entries.values()
            if tag is None or tag in entry.tags
        )

    def _find(self, id):
        _check_integer(id)
        if id not in self._entries:
            # The id is left out: very large integers cannot be formatted.
            raise NotFound("no entry with this id")
        return self._entries[id]


def from_text(text):
    """Return a new calendar with the contents and next id of a saved text."""
    if not isinstance(text, str):
        raise BadValue(f"not a string: {_describe(text)}")
    text = _plain(text)
    first, *others = text.split("\n")
    calendar = Calendar()
    try:
        calendar._load_next_id(first)
        # An empty line holds nothing; the comparison below rejects any misplaced.
        for line in filter(None, others):
            calendar._load_line(line)
        # Loading lets through other ways to write the same, such as other orders,
        # repeated lines or ids like "07". Only what to_text writes is accepted.
        if calendar.to_text() != text:
            raise BadText("not written as to_text writes it")
    except (ValueError, SpansError) as error:
        raise BadText("not the saved text of a calendar") from error
    return calendar


class Group:
    """Calendars under names, asked together for their free time."""

    def __init__(self):
        """Make the group empty."""
        self._calendars = {}  # by name

    def put(self, name, calendar):
        """Store a calendar, not a copy, replacing one with the same name."""
        name = _clean_name(name)
        if not isinstance(calendar, Calendar):
            raise BadValue(f"not a calendar: {_describe(calendar)}")
        self._calendars[name] = calendar

    def drop(self, name):
        """Take the calendar with this name out of the group."""
        name = _clean_name(name)
        if name not in self._calendars:
            raise NotFound("no calendar with this name")
        del self._calendars[name]

    def names(self):
        """Return the names, in order."""
        return sorted(self._calendars)

    def free(self, start, end, minutes=1):
        """Return the [start, end] pairs in which all calendars are free at once.

        Each calendar says by its own free when it is free. Stretches shorter
        than minutes are left out. In an empty group, all the time is free.
        """
        # Each argument is checked by itself before the times are compared.
        _check_stretch_arguments(start, end, minutes)
        start, end = _plain(start), _plain(end)
        _check_span(start, end)
        taken = chain.from_iterable(
            _gaps(calendar.free(start, end), start, end)
            for calendar in self._calendars.values()
        )
        return _long_gaps(_join(sorted(taken)), start, end, minutes)

    def available(self, start, end):
        """Return the names of the calendars free from start to end, in order."""
        start, end = _clean_time(start), _clean_time(end)
        _check_span(start, end)
        return [
            name
            for name in self.names()
            if self._calendars[name].free(start, end) == [[start, end]]
        ]
