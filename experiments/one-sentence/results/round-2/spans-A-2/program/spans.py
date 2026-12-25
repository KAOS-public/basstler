"""A small in-memory calendar."""

import re
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from functools import wraps
from itertools import chain
from operator import attrgetter, itemgetter

_TIME_SHAPE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2}) ([0-9]{2}):([0-9]{2})")
_TIME_FORMAT = "%Y-%m-%d %H:%M"
_YEARS = range(2000, 2100)
_NAME_SHAPE = re.compile(r"[A-Za-z0-9-]{1,20}")
_CLOCK_SHAPE = re.compile(r"([0-9]{2}):([0-9]{2})")
_DAY_END = 24 * 60  # "24:00" in minutes after midnight
_TITLE_ESCAPES = str.maketrans({"\\": r"\\", "\n": r"\n", "\r": r"\r"})
_ESCAPE_SHAPE = re.compile(r"\\(.)")
_ESCAPED = {"n": "\n", "r": "\r"}  # any other character stands for itself


class SpansError(Exception):
    """Base class of all errors of this module."""


class BadValue(SpansError):
    """An argument has a wrong type or value, and no other error names it."""


class BadTime(SpansError):
    """A value is not a time."""


class BadSpan(SpansError):
    """A start is not before its end."""


class BadName(SpansError):
    """A value is not a name."""


class NotFound(SpansError):
    """There is no entry with this id or tag, or no calendar with this name."""


class Locked(SpansError):
    """The calendar is locked, so its contents cannot be changed."""


class BadText(SpansError):
    """A string is not the text of any calendar."""


def _match_text(shape, form, text):
    """Match a time of day or of the calendar against its shape."""
    if not isinstance(text, str):
        # Name only the type: the repr of an arbitrary object can itself fail.
        raise BadTime(f"not a string: {type(text).__name__}")
    match = shape.fullmatch(text)
    if match is None:
        raise BadTime(f"not of the form {form}: {text!r}")
    return match


def _parse_time(text):
    match = _match_text(_TIME_SHAPE, "YYYY-MM-DD HH:MM", text)
    try:
        time = datetime(*map(int, match.groups()))
    except ValueError as error:
        raise BadTime(f"no such date or time: {text!r}") from error
    if time.year not in _YEARS:
        raise BadTime(f"year out of range: {text!r}")
    return time


def _format_time(time):
    return time.strftime(_TIME_FORMAT)


def _parse_clock(text, latest):
    """Return a time of day up to latest as minutes after midnight."""
    match = _match_text(_CLOCK_SHAPE, "HH:MM", text)
    hour, minute = map(int, match.groups())
    total = hour * 60 + minute
    if minute > 59 or total > latest:
        raise BadTime(f"no such time of day: {text!r}")
    return total


def _format_clock(minutes):
    return "{:02}:{:02}".format(*divmod(minutes, 60))


def _check_order(start, end, format_value=_format_time):
    if start >= end:
        raise BadSpan(f"start {format_value(start)!r} is not before "
                      f"end {format_value(end)!r}")


def _clean_name(value):
    """Return the form of a name that is stored, compared and returned."""
    if not isinstance(value, str):
        raise BadName(f"not a string: {type(value).__name__}")
    name = value.strip(" ")
    if _NAME_SHAPE.fullmatch(name) is None:
        raise BadName(f"not 1 to 20 letters, digits or '-': {value!r}")
    return name.lower()


def _clean_tags(value):
    """Return the tags as a sorted tuple of names without repeats."""
    if not isinstance(value, (list, tuple)):
        raise BadValue(f"tags is not a list or tuple: {type(value).__name__}")
    return tuple(sorted({_clean_name(tag) for tag in value}))


def _check_integer(value, name):
    """Check that the argument with this name is an integer."""
    # bool is a subclass of int, but True and False are not integers here.
    if isinstance(value, bool) or not isinstance(value, int):
        raise BadValue(f"{name} is not an integer: {type(value).__name__}")


def _check_title(value):
    if not isinstance(value, str):
        raise BadValue(f"title is not a string: {type(value).__name__}")
    return value


def _check_tentative(value):
    if not isinstance(value, bool):
        raise BadValue(
            f"tentative is not True or False: {type(value).__name__}")
    return value


def _unescape_title(text):
    return _ESCAPE_SHAPE.sub(
        lambda match: _ESCAPED.get(match[1], match[1]), text)


def _check_positive(value, name):
    """Check that the argument with this name is an integer of at least 1."""
    _check_integer(value, name)
    # The value is left out: a huge integer cannot be turned into text.
    if value < 1:
        raise BadValue(f"{name} is less than 1")


def _check_weekday(value):
    _check_integer(value, "weekday")
    if not 1 <= value <= 7:
        raise BadValue("weekday is not from 1 to 7")
    return int(value)


def _parse_or_keep(value, parse, current):
    """Return the current value if none is given, else the parsed one."""
    return current if value is None else parse(value)


def _check_days_later(time, days):
    """Raise BadTime if the time that many days later is after the last year."""
    # Counting days avoids a timedelta too large for a huge number of days.
    if days > (date(_YEARS[-1], 12, 31) - time.date()).days:
        raise BadTime(f"a time would be after the year {_YEARS[-1]}")


def _format_periods(periods):
    return [[_format_time(start), _format_time(end)] for start, end in periods]


def _join(periods):
    """Join overlapping or touching (start, end) pairs, given sorted by start."""
    joined = []
    for start, end in periods:
        if joined and start <= joined[-1][1]:
            joined[-1][1] = max(joined[-1][1], end)
        else:
            joined.append([start, end])
    return joined


def _gaps(periods, first, last):
    """Return the (start, end) pairs from first to last outside the periods.

    The periods are sorted, disjoint and lie between first and last. A gap
    is empty where a period begins at first or ends at last.
    """
    edges = [first, *(time for period in periods for time in period), last]
    return zip(edges[::2], edges[1::2])


def _open_periods(hours, first, last):
    """Return the joined periods from first to last that can be free.

    hours maps a weekday to its (start, end) in minutes after midnight.
    Without any hours, all the time can be free.
    """
    if not hours:
        return [(first, last)]
    return _join(_working_periods(hours, first, last))


def _working_periods(hours, first, last):
    """Yield the working hours of each day, cut at first and last."""
    midnight = datetime.combine(first.date(), datetime.min.time())
    for number in range((last.date() - first.date()).days + 1):
        day = midnight + timedelta(days=number)
        if day.isoweekday() not in hours:
            continue
        start, end = (
            day + timedelta(minutes=minutes)
            for minutes in hours[day.isoweekday()])
        if start < last and end > first:
            yield max(start, first), min(end, last)


def _whole_minutes(start, end):
    # Counting minutes avoids a timedelta too large for a huge "minutes".
    return (end - start) // timedelta(minutes=1)


def _free_stretches(taken, first, last, minutes):
    """Return the [start, end] pairs from first to last that are not taken.

    The taken (start, end) pairs lie between first and last, in any order, and
    may overlap. Pairs shorter than the given number of minutes are left out.
    """
    gaps = _gaps(_join(sorted(taken, key=itemgetter(0))), first, last)
    return _format_periods(
        (a, b) for a, b in gaps if _whole_minutes(a, b) >= minutes)


@dataclass(frozen=True, order=True)
class _Entry:
    # The order of the fields is the order in which entries are listed.
    start: datetime
    end: datetime
    id: int
    title: str
    tags: tuple
    tentative: bool

    def has_tag(self, tag):
        """Tell whether the entry has the tag; every entry has the tag None."""
        return tag is None or tag in self.tags

    def with_tag_renamed(self, old, new):
        """Return a copy that has the tag new wherever it had the tag old."""
        renamed = [new if tag == old else tag for tag in self.tags]
        return replace(self, tags=_clean_tags(renamed))

    def overlaps(self, first, last):
        """Tell whether some of the entry lies between first and last."""
        return self.start < last and self.end > first

    def parts_outside(self, first, last):
        """Return copies cut down to what is before first and after last."""
        parts = []
        if self.start < first:
            parts.append(replace(self, end=first))
        if self.end > last:
            parts.append(replace(self, start=last))
        return parts

    def moved(self, later, id):
        """Return a copy under this id that is the given timedelta later."""
        return replace(
            self, id=id, start=self.start + later, end=self.end + later)

    def as_line(self):
        firmness = "tentative" if self.tentative else "firm"
        return "|".join((
            "entry", str(self.id), _format_time(self.start),
            _format_time(self.end), firmness, ",".join(self.tags),
            self.title.translate(_TITLE_ESCAPES)))

    def as_dict(self):
        return {
            "id": self.id,
            "start": _format_time(self.start),
            "end": _format_time(self.end),
            "title": self.title,
            "tags": list(self.tags),
            "tentative": self.tentative,
        }


def _checked_entry(id, start, end, title, tags, tentative):
    """Return an entry of these parts, as given by a caller, if all are valid."""
    # All arguments are checked before the times are compared.
    first, last = _parse_time(start), _parse_time(end)
    _check_title(title)
    names = _clean_tags(tags)
    _check_tentative(tentative)
    _check_order(first, last)
    return _Entry(first, last, id, title, names, tentative)


def _checked_hours(weekday, start, end):
    """Return the weekday and its (start, end) in minutes, if all are valid."""
    # All arguments are checked before the times are compared.
    day = _check_weekday(weekday)
    first = _parse_clock(start, _DAY_END - 1)
    last = _parse_clock(end, _DAY_END)
    _check_order(first, last, _format_clock)
    return day, (first, last)


def _refused_while_locked(method):
    """Make a Calendar method raise Locked while the calendar is locked.

    It checks before the arguments are even matched to the parameters.
    """
    @wraps(method)
    def guarded(self, /, *args, **kwargs):
        if self.locked():
            raise Locked("the calendar is locked")
        return method(self, *args, **kwargs)
    return guarded


def _recorded_as_one_step(method):
    """Make what a Calendar method changes one step that undo takes back."""
    @wraps(method)
    def recorded(self, /, *args, **kwargs):
        before = [dict(table) for table in self._contents()]
        earlier_steps = len(self._steps)
        result = method(self, *args, **kwargs)
        # Steps of methods called by this one are part of its single step.
        del self._steps[earlier_steps:]
        self._record_step(before)
        return result
    return recorded


def _changes_contents(method):
    """Mark a Calendar method that is able to change the contents.

    Every such method must have this decorator, except undo, which is refused
    while locked like the others but is not a step itself.
    """
    return _refused_while_locked(_recorded_as_one_step(method))


class Calendar:
    """A calendar of entries, each lasting from its start up to its end."""

    def __init__(self):
        self._entries = {}  # id -> _Entry
        self._hours = {}  # weekday -> (start, end) in minutes after midnight
        self._next_id = 1  # the id that the next new entry gets
        self._locked = False
        # One list per step of (table, key, value before it), where the table
        # is one of _contents() and the value None if there was none.
        self._steps = []

    def lock(self):
        """Refuse all changes of the contents until unlock is called."""
        self._locked = True

    def unlock(self):
        """Allow changes of the contents again."""
        self._locked = False

    def locked(self):
        """Tell whether the calendar is locked."""
        return self._locked

    @_changes_contents
    def add(self, start, end, title="", tags=(), tentative=False):
        """Store an entry and return its id."""
        # The id is taken only once all parts are known to be valid.
        checked = _checked_entry(None, start, end, title, tags, tentative)
        entry = replace(checked, id=self._take_id())
        self._entries[entry.id] = entry
        return entry.id

    def get(self, id):
        """Return the entry with this id as a dict."""
        return self._find(id).as_dict()

    @_changes_contents
    def change(self, id, start=None, end=None, title=None, tags=None,
               tentative=None):
        """Change the given parts of an entry and return its new dict."""
        old = self._find(id)
        new = replace(
            old,
            start=_parse_or_keep(start, _parse_time, old.start),
            end=_parse_or_keep(end, _parse_time, old.end),
            title=_parse_or_keep(title, _check_title, old.title),
            tags=_parse_or_keep(tags, _clean_tags, old.tags),
            tentative=_parse_or_keep(
                tentative, _check_tentative, old.tentative),
        )
        _check_order(new.start, new.end)
        self._entries[new.id] = new
        return new.as_dict()

    @_changes_contents
    def repeat(self, id, days, count):
        """Copy an entry count times, each days later, and return the new ids."""
        original = self._find(id)
        _check_positive(days, "days")
        _check_positive(count, "count")
        # The end of the last copy is the latest of all the new times.
        _check_days_later(original.end, days * count)
        step = timedelta(days=days)
        copies = [
            original.moved(step * number, self._take_id())
            for number in range(1, count + 1)
        ]
        self._entries.update((copy.id, copy) for copy in copies)
        return [copy.id for copy in copies]

    @_changes_contents
    def remove(self, id):
        """Delete the entry with this id and return the dict it had."""
        entry = self._find(id)
        del self._entries[entry.id]
        return entry.as_dict()

    @_changes_contents
    def clear(self, start, end, tag=None):
        """Empty the time between start and end and return the ids hit.

        If a tag is given, only entries with that tag are touched. The ids are
        in ascending order; new ids of split off parts are not among them.
        """
        # All arguments are checked before the times are compared.
        first, last = _parse_time(start), _parse_time(end)
        wanted = _parse_or_keep(tag, _clean_name, None)
        _check_order(first, last)
        # Ordered by id, so that split off parts get their new ids in order.
        hit = sorted(
            (entry for entry in self._entries.values()
             if entry.has_tag(wanted) and entry.overlaps(first, last)),
            key=attrgetter("id"))
        for entry in hit:
            self._cut_out(entry, first, last)
        return [entry.id for entry in hit]

    def tags(self):
        """Return all tags that entries have, each once, in order."""
        return sorted({tag for e in self._entries.values() for tag in e.tags})

    @_changes_contents
    def rename_tag(self, old, new):
        """Replace the tag old by new and return the ids of its entries.

        The ids are in ascending order.
        """
        # Both names are checked before the entries are looked at.
        old_name, new_name = _clean_name(old), _clean_name(new)
        hit = sorted(
            entry.id for entry in self._entries.values()
            if entry.has_tag(old_name))
        if not hit:
            raise NotFound("no entry has this tag")
        for id in hit:
            self._entries[id] = self._entries[id].with_tag_renamed(
                old_name, new_name)
        return hit

    @_changes_contents
    def set_hours(self, weekday, start, end):
        """Set the working hours of a weekday, replacing earlier ones."""
        day, period = _checked_hours(weekday, start, end)
        self._hours[day] = period

    @_changes_contents
    def clear_hours(self, weekday):
        """Take the working hours of a weekday away, if there are any."""
        self._hours.pop(_check_weekday(weekday), None)

    def hours(self):
        """Return [weekday, start, end] for each day with hours, in order."""
        return [
            [day, _format_clock(start), _format_clock(end)]
            for day, (start, end) in sorted(self._hours.items())
        ]

    @_refused_while_locked
    def undo(self):
        """Take back the latest step and return True, or False if none is left.

        Ids that the step gave are not given again.
        """
        if not self._steps:
            return False
        for table, key, value in self._steps.pop():
            self._restore(table, key, value)
        return True

    def to_text(self):
        """Return the next id, working hours and entries as lines of text."""
        lines = [f"spans|{self._next_id}"]
        lines += [f"hours|{day}|{start}|{end}"
                  for day, start, end in self.hours()]
        lines += [entry.as_line() for entry in self._sorted_entries()]
        return "".join(f"{line}\n" for line in lines)

    def _take_id(self):
        """Return an id that was never given before."""
        id = self._next_id
        self._next_id += 1
        return id

    def _contents(self):
        """Return the dicts that make up the contents."""
        return self._entries, self._hours

    def _record_step(self, before):
        """Remember how to get back to the contents before, if they differ."""
        step = [
            (table, key, old.get(key))
            for table, old in zip(self._contents(), before)
            for key in old.keys() | table.keys()
            if old.get(key) != table.get(key)
        ]
        if step:
            self._steps.append(step)

    def _restore(self, table, key, value):
        """Put the value back under its key; None means there was none."""
        if value is None:
            del table[key]
        else:
            table[key] = value

    def _cut_out(self, entry, first, last):
        """Replace an entry by its parts outside first to last.

        The first part keeps the id of the entry, a second one gets a new id.
        """
        del self._entries[entry.id]
        # iter calls _take_id for each further id; it never returns None.
        ids = chain([entry.id], iter(self._take_id, None))
        # The parts come first in zip, so no id is taken without a part for it.
        for part, id in zip(entry.parts_outside(first, last), ids):
            self._entries[id] = replace(part, id=id)

    def _find(self, id):
        _check_integer(id, "id")
        try:
            return self._entries[id]
        except KeyError:
            # The id is left out: a huge integer cannot be turned into text.
            raise NotFound("no entry with this id") from None

    def _sorted_entries(self, tag=None):
        """Return the entries with the tag, or all if it is None, in order."""
        return sorted(
            entry for entry in self._entries.values() if entry.has_tag(tag))

    def entries(self, tag=None):
        """Return the entries as dicts, sorted by start, end and id.

        If a tag is given, only entries with that tag are returned.
        """
        wanted = _parse_or_keep(tag, _clean_name, None)
        return [entry.as_dict() for entry in self._sorted_entries(wanted)]

    def busy(self, start, end, tag=None, tentative=True):
        """Return the busy [start, end] pairs between two times, in order.

        If a tag is given, only entries with that tag count.
        If tentative is False, tentative entries do not count.
        """
        # All arguments are checked before the times are compared.
        first, last = _parse_time(start), _parse_time(end)
        wanted = _parse_or_keep(tag, _clean_name, None)
        _check_tentative(tentative)
        _check_order(first, last)
        return _format_periods(
            self._busy_periods(first, last, wanted, tentative))

    def free(self, start, end, minutes=1, tentative=True):
        """Return the [start, end] pairs between two times that are not busy.

        If there are working hours, only time inside them is free.
        Pairs shorter than the given number of minutes are left out.
        If tentative is False, tentative entries make no time busy.
        """
        # All arguments are checked before the times are compared.
        first, last = _parse_time(start), _parse_time(end)
        _check_positive(minutes, "minutes")
        _check_tentative(tentative)
        _check_order(first, last)
        closed = _gaps(_open_periods(self._hours, first, last), first, last)
        busy = self._busy_periods(first, last, None, tentative)
        return _free_stretches(chain(closed, busy), first, last, minutes)

    def totals(self, start, end):
        """Return a dict of tag -> minutes covered between the two times.

        Time covered by several entries with a tag counts once for that tag.
        Tentative entries count. Tags without any time are left out.
        """
        # All arguments are checked before the times are compared.
        first, last = _parse_time(start), _parse_time(end)
        _check_order(first, last)
        minutes = {
            tag: self._busy_minutes(first, last, tag) for tag in self.tags()}
        return {tag: total for tag, total in minutes.items() if total}

    def conflicts(self):
        """Return the [id, id] pairs of entries that overlap, in order.

        Entries that only touch do not overlap. Tentative entries count.
        """
        entries = self._sorted_entries()
        pairs = []
        for position, earlier in enumerate(entries, start=1):
            for later in entries[position:]:
                # No entry from here on starts before the earlier one ends.
                if later.start >= earlier.end:
                    break
                pairs.append(sorted((earlier.id, later.id)))
        return sorted(pairs)

    def _busy_periods(self, first, last, tag, tentative):
        """Return the joined busy periods, cut at first and last.

        Only entries with the tag count, or all if it is None. Tentative
        entries count only if tentative is true.
        """
        cut = (
            (max(entry.start, first), min(entry.end, last))
            for entry in self._sorted_entries(tag)
            if (tentative or not entry.tentative)
            and entry.overlaps(first, last)
        )
        return _join(cut)

    def _busy_minutes(self, first, last, tag):
        """Return how many minutes from first to last the tag covers."""
        periods = self._busy_periods(first, last, tag, tentative=True)
        return sum(_whole_minutes(start, end) for start, end in periods)


def _read_header(calendar, line):
    kind, number = line.split("|")
    next_id = int(number)
    if kind != "spans" or next_id < 1:
        raise BadText(f"not a first line: {line!r}")
    calendar._next_id = next_id


def _read_hours(calendar, line):
    _, weekday, start, end = line.split("|")
    day, period = _checked_hours(int(weekday), start, end)
    calendar._hours[day] = period


def _read_entry(calendar, line):
    # The title is the last field and may contain "|".
    _, number, start, end, firmness, tags, title = line.split("|", 6)
    id = int(number)
    if not 1 <= id < calendar._next_id:
        raise BadText(f"id not from 1 to below the next id: {line!r}")
    calendar._entries[id] = _checked_entry(
        id, start, end, _unescape_title(title),
        tags.split(",") if tags else [], firmness == "tentative")


_LINE_READERS = {"hours": _read_hours, "entry": _read_entry}


def _read_line(calendar, line):
    kind = line.split("|", 1)[0]
    if kind not in _LINE_READERS:
        raise BadText(f"unknown line: {line!r}")
    _LINE_READERS[kind](calendar, line)


def from_text(text):
    """Return a new calendar with the contents and next id written in text."""
    if not isinstance(text, str):
        raise BadValue(f"text is not a string: {type(text).__name__}")
    header, *lines = text.removesuffix("\n").split("\n")
    calendar = Calendar()
    try:
        _read_header(calendar, header)
        for line in lines:
            _read_line(calendar, line)
    # ValueError: a wrong number of fields, or a field that is no integer.
    except (ValueError, BadValue, BadTime, BadSpan, BadName) as error:
        raise BadText(f"not the text of a calendar: {error}") from error
    # This rejects all other differences, such as the order of lines or tags,
    # repeated ids or weekdays, and other spellings of numbers and titles.
    if calendar.to_text() != text:
        raise BadText("not written the way to_text writes it")
    return calendar


def _check_calendar(value):
    if not isinstance(value, Calendar):
        raise BadValue(f"not a calendar: {type(value).__name__}")
    return value


def _taken_periods(calendar, first, last):
    """Return the (start, end) pairs in which the calendar is not free."""
    free = [
        tuple(map(_parse_time, period))
        for period in calendar.free(_format_time(first), _format_time(last))
    ]
    return _gaps(free, first, last)


class Group:
    """Calendars held under names, to find the time they have free."""

    def __init__(self):
        self._calendars = {}  # name -> Calendar, the object itself

    def put(self, name, calendar):
        """Store a calendar under a name, replacing one with the same name."""
        cleaned = _clean_name(name)
        self._calendars[cleaned] = _check_calendar(calendar)

    def drop(self, name):
        """Take the calendar with this name out of the group."""
        try:
            del self._calendars[_clean_name(name)]
        except KeyError:
            raise NotFound("no calendar with this name") from None

    def names(self):
        """Return the names in order."""
        return sorted(self._calendars)

    def free(self, start, end, minutes=1):
        """Return the [start, end] pairs in which all calendars are free.

        Pairs shorter than the given number of minutes are left out.
        """
        # All arguments are checked before the times are compared.
        first, last = _parse_time(start), _parse_time(end)
        _check_positive(minutes, "minutes")
        _check_order(first, last)
        taken = chain.from_iterable(
            _taken_periods(calendar, first, last)
            for calendar in self._calendars.values())
        return _free_stretches(taken, first, last, minutes)

    def available(self, start, end):
        """Return the names of the calendars free from start to end, in order."""
        first, last = _parse_time(start), _parse_time(end)
        _check_order(first, last)
        return [
            name for name in self.names()
            if not any(
                a < b for a, b in
                _taken_periods(self._calendars[name], first, last))
        ]
