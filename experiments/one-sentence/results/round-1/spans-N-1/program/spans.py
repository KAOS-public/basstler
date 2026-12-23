"""A small calendar of entries. The requirements are listed in README.md."""

import re
from datetime import date, datetime, time, timedelta
from functools import wraps
from itertools import chain, combinations
from typing import NamedTuple

_TIME_PATTERN = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2}) ([0-9]{2}):([0-9]{2})")
_TIME_FORMAT = "%Y-%m-%d %H:%M"
_YEARS = range(2000, 2100)
_NAME_PATTERN = re.compile(r"[A-Za-z0-9-]{1,20}")
_CLOCK_PATTERN = re.compile(r"([01][0-9]|2[0-3]):([0-5][0-9])")
_DAY_END = 24 * 60  # "24:00" in minutes after midnight
# How characters of a title are written in the text of a calendar, and back.
_ESCAPES = {"\\": "\\\\", "\n": "\\n", "\r": "\\r"}
_UNESCAPES = {written: character for character, written in _ESCAPES.items()}
_ESCAPE_PATTERN = re.compile("|".join(map(re.escape, _UNESCAPES)))


class SpansError(Exception):
    """Base class of all errors of this module."""


class BadValue(SpansError):
    """An argument has a wrong type or value, and no other error is named for it."""


class BadTime(SpansError):
    """A value is not a time."""


class BadSpan(SpansError):
    """A start is not before its end."""


class BadName(SpansError):
    """A value is not a name."""


class NotFound(SpansError):
    """A calendar has no such entry or tag, or a group no such name."""


class Locked(SpansError):
    """The calendar is locked, so its contents cannot be changed."""


class BadText(SpansError):
    """A string is not the text of any calendar."""


class _Entry(NamedTuple):
    start: datetime
    end: datetime
    title: str
    tags: tuple  # cleaned names, sorted, each once
    tentative: bool  # not certain yet; busy and free can ignore it


def _parse_time(value):
    if not isinstance(value, str):
        # Name only the type: repr() of an arbitrary object can itself fail.
        raise BadTime(f"not a string: {type(value).__name__}")
    match = _TIME_PATTERN.fullmatch(value)
    if match is None:
        raise BadTime(f"not of the form YYYY-MM-DD HH:MM: {value!r}")
    try:
        moment = datetime(*map(int, match.groups()))
    except ValueError as error:
        raise BadTime(f"no such date or time: {value!r}") from error
    if moment.year not in _YEARS:
        raise BadTime(f"year out of range: {value!r}")
    return moment


def _parse_clock(value):
    """Return a time of day HH:MM as minutes after midnight."""
    if not isinstance(value, str):
        raise BadTime(f"not a string: {type(value).__name__}")
    match = _CLOCK_PATTERN.fullmatch(value)
    if match is None:
        raise BadTime(f"not a time of day HH:MM: {value!r}")
    hour, minute = map(int, match.groups())
    return hour * 60 + minute


def _parse_end_clock(value):
    """Like _parse_clock, but the end of a day, 24:00, is allowed too."""
    return _DAY_END if value == "24:00" else _parse_clock(value)


def _parse_name(value):
    """Return the cleaned form of a name, the only one used by the library."""
    if not isinstance(value, str):
        raise BadName(f"not a string: {type(value).__name__}")
    name = value.strip(" ")
    if _NAME_PATTERN.fullmatch(name) is None:
        raise BadName(f"not a name: {value!r}")
    return name.lower()


def _parse_tags(value):
    if not isinstance(value, (list, tuple)):
        raise BadValue(f"tags is not a list or tuple: {type(value).__name__}")
    return tuple(sorted({_parse_name(tag) for tag in value}))


def _parse_optional(parse, value):
    """Parse a value that may be left out by giving None."""
    return None if value is None else parse(value)


def _check_order(first, last, show=None):
    """Refuse a first that is not before last; show turns both into text."""
    if first >= last:
        show = show or _format_time
        start, end = show(first), show(last)
        raise BadSpan(f"start {start!r} is not before end {end!r}")


def _check_integer(value, name):
    # bool is a subclass of int, but True and False do not count as integers.
    if isinstance(value, bool) or not isinstance(value, int):
        raise BadValue(f"{name} is not an integer: {type(value).__name__}")


def _check_id(value):
    _check_integer(value, "id")


def _check_positive(value, name):
    _check_integer(value, name)
    if value < 1:
        # Leave the value out: a huge integer cannot be turned into a string.
        raise BadValue(f"{name} is less than 1")


def _check_weekday(value):
    _check_integer(value, "weekday")
    if not 1 <= value <= 7:
        raise BadValue("weekday is not from 1 to 7")


def _check_title(value):
    if not isinstance(value, str):
        raise BadValue(f"title is not a string: {type(value).__name__}")


def _parse_flag(value):
    if not isinstance(value, bool):
        raise BadValue(f"tentative is not True or False: {type(value).__name__}")
    return value


def _shifted_copies(entry, days, count):
    """Return count copies of an entry, each this many days after the one before."""
    last_day = date(_YEARS[-1], 12, 31)
    # Compared as integers: huge arguments would overflow a timedelta.
    if days * count > (last_day - entry.end.date()).days:
        raise BadTime(f"a copy would be after the year {_YEARS[-1]}")
    shifts = (timedelta(days=days * number) for number in range(1, count + 1))
    return [
        entry._replace(start=entry.start + shift, end=entry.end + shift)
        for shift in shifts
    ]


def _outside(entry, first, last):
    """Return the parts of an entry before first and after last, in this order."""
    parts = []
    if entry.start < first:
        parts.append(entry._replace(end=first))
    if entry.end > last:
        parts.append(entry._replace(start=last))
    return parts


def _format_time(moment):
    return moment.strftime(_TIME_FORMAT)


def _format_clock(minutes):
    return "{:02}:{:02}".format(*divmod(minutes, 60))


def _format_pairs(spans):
    return [[_format_time(start), _format_time(end)] for start, end in spans]


def _parse_calendar(value):
    if not isinstance(value, Calendar):
        raise BadValue(f"calendar is not a Calendar: {type(value).__name__}")
    return value


def _parse_span(start, end):
    """Parse two times without comparing them with each other."""
    return _parse_time(start), _parse_time(end)


def _entry_dict(entry_id, entry):
    return {
        "id": entry_id,
        "start": _format_time(entry.start),
        "end": _format_time(entry.end),
        "title": entry.title,
        "tags": list(entry.tags),
        "tentative": entry.tentative,
    }


def _escape(title):
    return title.translate(str.maketrans(_ESCAPES))


def _unescape(written):
    return _ESCAPE_PATTERN.sub(lambda match: _UNESCAPES[match[0]], written)


def _hours_line(day):
    """Write one [weekday, start, end] of Calendar.hours as a line of text."""
    return "hours|{}|{}|{}".format(*day)


def _entry_line(entry):
    """Write one dict of Calendar.entries as a line of text."""
    fields = [
        "entry",
        str(entry["id"]),
        entry["start"],
        entry["end"],
        "tentative" if entry["tentative"] else "firm",
        ",".join(entry["tags"]),
        _escape(entry["title"]),  # last, as it may contain "|"
    ]
    return "|".join(fields)


def _sort_key(item):
    entry_id, entry = item
    return entry.start, entry.end, entry_id


def _overlap(start, end, other_start, other_end):
    """Tell whether two spans share time; spans that only touch do not."""
    return start < other_end and other_start < end


def _clip(spans, first, last):
    """Cut (start, end) spans to first..last, dropping those outside it."""
    for start, end in spans:
        if _overlap(start, end, first, last):
            yield max(start, first), min(end, last)


def _join(spans):
    """Join overlapping or touching (start, end) spans, in order of time."""
    joined = []
    for start, end in sorted(spans, key=tuple):  # lists and tuples
        if joined and start <= joined[-1][1]:
            joined[-1][1] = max(joined[-1][1], end)
        else:
            joined.append([start, end])
    return joined


def _gaps(spans, first, last):
    """Return what joined spans, all within first..last, leave of first..last."""
    edges = [first, *chain.from_iterable(spans), last]
    return [(start, end) for start, end in zip(edges[::2], edges[1::2]) if start < end]


def _open_spans(hours, first, last):
    """Yield the working hours of each day from that of first to that of last."""
    midnight = datetime.combine(first.date(), time())
    for number in range((last.date() - first.date()).days + 1):
        day = midnight + timedelta(days=number)
        if day.isoweekday() in hours:
            start, end = hours[day.isoweekday()]
            yield day + timedelta(minutes=start), day + timedelta(minutes=end)


def _closed_spans(hours, first, last):
    """Return what of first..last is outside the working hours, if there are any."""
    if not hours:
        return []
    opened = _clip(_open_spans(hours, first, last), first, last)
    return _gaps(_join(opened), first, last)


def _whole_minutes(start, end):
    return (end - start) // timedelta(minutes=1)


def _format_long_enough(spans, minutes):
    """Format the (start, end) spans that last at least this many minutes."""
    return _format_pairs(
        span for span in spans if _whole_minutes(*span) >= minutes
    )


def _differences(before, after):
    """Return what turns the dict `after` back into `before`.

    The result maps each key whose value differs to its value in `before`, or to
    None if `before` does not have this key.
    """
    return {
        key: before.get(key)
        for key in before.keys() | after.keys()
        if before.get(key) != after.get(key)
    }


def _apply(table, changes):
    """Make the changes that _differences returned to a dict."""
    for key, value in changes.items():
        if value is None:
            del table[key]
        else:
            table[key] = value


def _refused_when_locked(method):
    """Refuse the call on a locked calendar, before its arguments are looked at.

    Every Calendar method that is able to change the contents must have this,
    through _changes_contents unless it must not be a step that undo takes back.
    """

    @wraps(method)
    def guarded(self, *args, **kwargs):
        if self._locked:
            raise Locked("the calendar is locked")
        return method(self, *args, **kwargs)

    return guarded


def _changes_contents(method):
    """Refuse the call when locked, else make what it changes one step of undo."""

    @wraps(method)
    def recorded(self, *args, **kwargs):
        # Shallow copies are enough, as no stored value can be changed.
        before = [dict(table) for table in self._contents()]
        earlier = len(self._undo_steps)
        result = method(self, *args, **kwargs)
        # Steps of changing methods called by this one become part of its step.
        del self._undo_steps[earlier:]
        step = list(map(_differences, before, self._contents()))
        if any(step):
            self._undo_steps.append(step)
        return result

    return _refused_when_locked(recorded)


class Calendar:
    def __init__(self):
        self._entries = {}  # id -> _Entry
        self._last_id = 0  # ids of removed entries are never given again
        self._hours = {}  # weekday -> (start, end) in minutes after midnight
        self._locked = False
        self._undo_steps = []  # _differences of _contents, the latest last

    def _contents(self):
        """Return the dicts that hold the contents, all of which undo restores."""
        return self._entries, self._hours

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
        """Store an entry from start up to, not including, end; return its id."""
        first, last = _parse_time(start), _parse_time(end)
        _check_title(title)
        names = _parse_tags(tags)
        flag = _parse_flag(tentative)
        _check_order(first, last)
        return self._store(_Entry(first, last, title, names, flag))

    @_changes_contents
    def repeat(self, id, days, count):
        """Copy an entry to count later days, days apart; return the new ids."""
        _check_id(id)
        _check_positive(days, "days")
        _check_positive(count, "count")
        copies = _shifted_copies(self._find(id), days, count)
        return [self._store(copy) for copy in copies]

    def _store(self, entry):
        """Keep an entry under a new id and return that id."""
        self._last_id += 1
        self._entries[self._last_id] = entry
        return self._last_id

    @_changes_contents
    def change(
        self, id, start=None, end=None, title=None, tags=None, tentative=None
    ):
        """Change the parts of an entry that are not None; return its new dict."""
        _check_id(id)
        first = _parse_optional(_parse_time, start)
        last = _parse_optional(_parse_time, end)
        if title is not None:
            _check_title(title)
        names = _parse_optional(_parse_tags, tags)
        flag = _parse_optional(_parse_flag, tentative)
        # Two new times are compared with each other before the id is looked up.
        if first is not None and last is not None:
            _check_order(first, last)
        given = {
            "start": first,
            "end": last,
            "title": title,
            "tags": names,
            "tentative": flag,
        }
        entry = self._find(id)._replace(
            **{part: value for part, value in given.items() if value is not None}
        )
        _check_order(entry.start, entry.end)
        self._entries[id] = entry
        return _entry_dict(id, entry)

    def get(self, id):
        """Return the entry with this id as a new dict."""
        _check_id(id)
        return _entry_dict(id, self._find(id))

    def _find(self, entry_id):
        if entry_id not in self._entries:
            # Leave the id out: a huge integer cannot be turned into a string.
            raise NotFound("no entry with this id")
        return self._entries[entry_id]

    @_changes_contents
    def remove(self, id):
        """Delete the entry with this id and return the dict it had."""
        entry = self.get(id)
        del self._entries[id]
        return entry

    @_changes_contents
    def clear(self, start, end, tag=None):
        """Empty the time from start to end, of all entries or those with tag.

        Return the ids of the entries that were removed, shortened or split.
        """
        first, last = _parse_time(start), _parse_time(end)
        name = _parse_optional(_parse_name, tag)
        _check_order(first, last)
        touched = sorted(
            entry_id
            for entry_id, entry in self._tagged(name)
            if _overlap(entry.start, entry.end, first, last)
        )
        # In ascending order, which is also the order of the new ids.
        for entry_id in touched:
            self._cut(entry_id, first, last)
        return touched

    def _cut(self, entry_id, first, last):
        """Keep only what an entry has outside first..last.

        The first part left keeps the id; a second one gets a new id.
        """
        parts = _outside(self._entries.pop(entry_id), first, last)
        if parts:
            self._entries[entry_id] = parts[0]
        for part in parts[1:]:
            self._store(part)

    @_refused_when_locked
    def undo(self):
        """Take back the latest change; return False if there is none left."""
        if not self._undo_steps:
            return False
        for table, changes in zip(self._contents(), self._undo_steps.pop()):
            _apply(table, changes)
        return True

    @_changes_contents
    def set_hours(self, weekday, start, end):
        """Set the working hours of a weekday, 1 (Monday) to 7 (Sunday)."""
        _check_weekday(weekday)
        first, last = _parse_clock(start), _parse_end_clock(end)
        _check_order(first, last, _format_clock)
        self._hours[weekday] = (first, last)

    @_changes_contents
    def clear_hours(self, weekday):
        """Take the working hours of a weekday away, if it has any."""
        _check_weekday(weekday)
        self._hours.pop(weekday, None)

    def hours(self):
        """Return the [weekday, start, end] of each day with working hours."""
        return [
            [weekday, _format_clock(start), _format_clock(end)]
            for weekday, (start, end) in sorted(self._hours.items())
        ]

    def entries(self, tag=None):
        """Return the entries, or those with this tag, sorted by start, end and id."""
        name = _parse_optional(_parse_name, tag)
        ordered = sorted(self._tagged(name), key=_sort_key)
        return [_entry_dict(entry_id, entry) for entry_id, entry in ordered]

    def tags(self):
        """Return the tags that the entries have, each once, sorted."""
        return sorted({tag for entry in self._entries.values() for tag in entry.tags})

    @_changes_contents
    def rename_tag(self, old, new):
        """Replace the tag old by new; return the ids of the entries that had old."""
        old_name, new_name = _parse_name(old), _parse_name(new)
        ids = sorted(entry_id for entry_id, _ in self._tagged(old_name))
        if not ids:
            raise NotFound(f"no entry with the tag {old_name!r}")
        for entry_id in ids:
            entry = self._entries[entry_id]
            names = set(entry.tags) - {old_name} | {new_name}
            self._entries[entry_id] = entry._replace(tags=tuple(sorted(names)))
        return ids

    def to_text(self):
        """Return the contents and the next id as lines, for from_text."""
        lines = [
            f"spans|{self._last_id + 1}",
            *map(_hours_line, self.hours()),
            *map(_entry_line, self.entries()),
        ]
        return "".join(f"{line}\n" for line in lines)

    def conflicts(self):
        """Return the pairs of ids of entries that overlap, tentative ones too."""
        pairs = combinations(sorted(self._entries.items()), 2)
        return [
            [entry_id, other_id]
            for (entry_id, entry), (other_id, other) in pairs
            if _overlap(entry.start, entry.end, other.start, other.end)
        ]

    def busy(self, start, end, tag=None, tentative=True):
        """Return the busy [start, end] pairs, of all entries or those with tag.

        With tentative=False, tentative entries are ignored.
        """
        first, last = _parse_time(start), _parse_time(end)
        name = _parse_optional(_parse_name, tag)
        flag = _parse_flag(tentative)
        _check_order(first, last)
        return _format_pairs(self._busy_spans(first, last, flag, name))

    def free(self, start, end, minutes=1, tentative=True):
        """Return the free [start, end] pairs of at least this many minutes.

        With tentative=False, tentative entries are ignored.
        """
        first, last = _parse_span(start, end)
        _check_positive(minutes, "minutes")
        flag = _parse_flag(tentative)
        _check_order(first, last)
        return _format_long_enough(self._free_spans(first, last, flag), minutes)

    def totals(self, start, end):
        """Return {tag: minutes of start..end that entries with this tag cover}."""
        first, last = _parse_span(start, end)
        _check_order(first, last)
        minutes = {
            name: self._covered_minutes(first, last, name) for name in self.tags()
        }
        return {name: total for name, total in minutes.items() if total}

    def _covered_minutes(self, first, last, name):
        """Return how many minutes of first..last entries with this tag cover."""
        spans = self._busy_spans(first, last, True, name)
        return sum(_whole_minutes(*span) for span in spans)

    def _free_spans(self, first, last, tentative=True):
        """Return the free (start, end) spans of first..last, however short."""
        closed = _closed_spans(self._hours, first, last)
        taken = _join([*self._busy_spans(first, last, tentative), *closed])
        return _gaps(taken, first, last)

    def _tagged(self, name):
        """Yield the (id, entry) items with this tag, or all if name is None."""
        for entry_id, entry in self._entries.items():
            if name is None or name in entry.tags:
                yield entry_id, entry

    def _busy_spans(self, first, last, tentative, name=None):
        taken = (
            (entry.start, entry.end)
            for _, entry in self._tagged(name)
            if tentative or not entry.tentative
        )
        return _join(_clip(taken, first, last))


def from_text(text):
    """Return a new calendar with what to_text wrote into this string."""
    if not isinstance(text, str):
        raise BadValue(f"text is not a string: {type(text).__name__}")
    try:
        calendar = _read_calendar(text)
    except (SpansError, KeyError, ValueError) as error:
        raise BadText("not the text of a calendar") from error
    # The readers accept more than to_text writes, such as lines in any order,
    # repeated lines or a number like "+1". Writing it again shows all of these.
    if calendar.to_text() != text:
        raise BadText("not written as to_text writes it")
    return calendar


def _read_calendar(text):
    header, *lines = text.split("\n")  # not splitlines: titles keep U+2028 etc.
    calendar = Calendar()
    _read_header(calendar, header)
    for line in lines[:-1]:  # after the last "\n" there is no line
        kind, fields = line.split("|", 1)
        _LINE_READERS[kind](calendar, fields)
    calendar._undo_steps.clear()
    return calendar


def _read_header(calendar, line):
    _, next_id = line.split("|")
    calendar._last_id = int(next_id) - 1
    if calendar._last_id < 0:
        raise BadText("the next id is less than 1")


def _read_hours(calendar, fields):
    weekday, start, end = fields.split("|")
    calendar.set_hours(int(weekday), start, end)


def _read_entry(calendar, fields):
    number, start, end, certainty, tags, title = fields.split("|", 5)
    entry_id = int(number)
    if not 1 <= entry_id <= calendar._last_id:
        raise BadText("an id is not from 1 to below the next id")
    first, last = _parse_span(start, end)
    _check_order(first, last)
    names = _parse_tags(tags.split(",") if tags else [])
    tentative = certainty == "tentative"
    entry = _Entry(first, last, _unescape(title), names, tentative)
    calendar._entries[entry_id] = entry


_LINE_READERS = {"hours": _read_hours, "entry": _read_entry}


class Group:
    """Calendars under names. The calendars themselves are held, not copies."""

    def __init__(self):
        self._calendars = {}  # cleaned name -> Calendar

    def put(self, name, calendar):
        """Store a calendar under a name, replacing one with the same name."""
        key = _parse_name(name)
        self._calendars[key] = _parse_calendar(calendar)

    def drop(self, name):
        """Take the calendar with this name out of the group."""
        key = _parse_name(name)
        if key not in self._calendars:
            raise NotFound(f"no calendar with the name {key!r}")
        del self._calendars[key]

    def names(self):
        """Return the names, sorted."""
        return sorted(self._calendars)

    def free(self, start, end, minutes=1):
        """Return the [start, end] pairs in which all calendars are free.

        Only those of at least this many minutes are returned.
        """
        first, last = _parse_span(start, end)
        _check_positive(minutes, "minutes")
        _check_order(first, last)
        taken = chain.from_iterable(
            _gaps(calendar._free_spans(first, last), first, last)
            for calendar in self._calendars.values()
        )
        return _format_long_enough(_gaps(_join(taken), first, last), minutes)

    def available(self, start, end):
        """Return the names of the calendars free from start to end, sorted."""
        first, last = _parse_span(start, end)
        _check_order(first, last)
        return [
            name
            for name, calendar in sorted(self._calendars.items())
            if calendar._free_spans(first, last) == [(first, last)]
        ]
