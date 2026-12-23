"""A small calendar of entries that each last from a start to an end time.

A group holds calendars under names, to find the time they have free together.

Rules for every call that can be made to this module:

- A call that raises an error changes nothing and uses up no id.
- An argument of the wrong type or outside the allowed values raises BadValue,
  unless another error is named for it. True, False and 2.0 are not integers.
- The first failing check decides the error: first each argument by itself, in
  signature order, then the arguments compared with each other, then the
  arguments compared with what is stored.
- While a calendar is locked, a method that is able to change its contents
  raises Locked before any of these checks, even of how many arguments there
  are. Every public method of Calendar counts as such a method unless it is
  marked with _allowed_when_locked.
- One call of such a method is one step that Calendar.undo can take back, unless
  it raises or leaves the contents equal to what they were. A method marked with
  _no_step, like undo itself, makes no step.
- Every returned list, also one inside another result, is in a fixed order:
  entries by start, end and id; pairs of times by start and end; numbers
  ascending; strings and other lists as Python sorts them.
- A name, such as a tag, is a string of 1 to 20 ASCII letters, digits and "-"
  once the spaces at both ends are removed, else BadName is raised, also for a
  non-string. Only this cleaned form, in small letters, is stored, compared and
  returned.
- Returned lists and dicts belong to the caller, and a list passed as an
  argument stays theirs: changing either later changes nothing in this module.
"""

import re
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from functools import wraps
from inspect import isfunction
from itertools import combinations

_TIME_PATTERN = re.compile(r"20[0-9]{2}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}")
_TIME_FORMAT = "%Y-%m-%d %H:%M"
_LAST_DAY = date(2099, 12, 31)
_NAME_PATTERN = re.compile(r"[A-Za-z0-9-]{1,20}")
_CLOCK_PATTERN = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]|24:00")
# What stands in the text form for the characters of a title that it escapes.
_ESCAPES = {"\\": "\\\\", "\n": "\\n", "\r": "\\r"}
_UNESCAPES = {written: char for char, written in _ESCAPES.items()}
_DAY = timedelta(days=1)
_MINUTE = timedelta(minutes=1)


class SpansError(Exception):
    """Base class of all errors raised by this module."""


class BadValue(SpansError):
    """An argument has the wrong type or is outside the allowed values."""


class BadTime(SpansError):
    """A value is not a time of the form YYYY-MM-DD HH:MM, or HH:MM for hours."""


class BadSpan(SpansError):
    """A start is not before its end."""


class NotFound(SpansError):
    """There is no entry with the id or tag, or the group has no such name."""


class BadName(SpansError):
    """A value is not a name."""


class Locked(SpansError):
    """The calendar is locked against changes of its contents."""


class BadText(SpansError):
    """A string is not the text form of any calendar."""


def _check_time_form(value, pattern):
    if not isinstance(value, str):
        # Not the value itself: repr() can raise, e.g. for a huge integer.
        raise BadTime(f"not a time but of type {type(value).__name__}")
    if not pattern.fullmatch(value):
        raise BadTime(f"not a time: {value!r}")


def _parse_time(value):
    _check_time_form(value, _TIME_PATTERN)
    try:
        return datetime.strptime(value, _TIME_FORMAT)
    except ValueError:
        raise BadTime(f"no such time: {value!r}") from None


def _parse_clock(value):
    """Return the time of day HH:MM, up to 24:00, as the time since midnight."""
    _check_time_form(value, _CLOCK_PATTERN)
    hour, minute = value.split(":")
    return timedelta(hours=int(hour), minutes=int(minute))


def _parse_hours(start, end):
    """Return working hours as a (start, end) pair of times since midnight."""
    first, last = _parse_clock(start), _parse_clock(end)
    if first == _DAY:
        raise BadTime("only an end may be 24:00")
    _check_order(first, last, _format_clock)
    return first, last


def _format_clock(since_midnight):
    hour, minute = divmod(since_midnight // _MINUTE, 60)
    return f"{hour:02}:{minute:02}"


def _check_order(first, last, format_value=None):
    if first >= last:
        format_value = format_value or _format_time
        start, end = format_value(first), format_value(last)
        raise BadSpan(f"start {start!r} is not before end {end!r}")


def _format_time(moment):
    return moment.strftime(_TIME_FORMAT)


def _check_id(value):
    if isinstance(value, bool) or not isinstance(value, int):
        raise BadValue(f"not an id but of type {type(value).__name__}")


def _check_title(value):
    if not isinstance(value, str):
        raise BadValue(f"not a title but of type {type(value).__name__}")


def _check_positive(value, what):
    """Check that the argument named what is an integer of at least 1."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise BadValue(f"not {what} but of type {type(value).__name__}")
    if value < 1:
        # Without the value: a huge integer cannot be turned into text.
        raise BadValue(f"{what} is less than 1")


def _check_weekday(value):
    _check_positive(value, "a weekday")
    if value > 7:
        raise BadValue("a weekday is more than 7")


def _check_flag(value):
    if not isinstance(value, bool):
        raise BadValue(f"not True or False but of type {type(value).__name__}")


def _clean_name(value):
    """Return the form of a name in which it is stored and compared."""
    if not isinstance(value, str):
        raise BadName(f"not a name but of type {type(value).__name__}")
    name = value.strip(" ")
    if not _NAME_PATTERN.fullmatch(name):
        raise BadName(f"not a name: {value!r}")
    return name.lower()


def _parse_tags(value):
    """Return the set of cleaned tags in a list or tuple of tags."""
    if not isinstance(value, (list, tuple)):
        raise BadValue(f"not tags but of type {type(value).__name__}")
    return frozenset(_clean_name(tag) for tag in value)


def _parse_tag_filter(tag):
    """Return the cleaned tag to look for, or None to look at all entries."""
    return None if tag is None else _clean_name(tag)


def _parse_changes(start, end, title, tags, tentative):
    """Check the arguments of a change; return the given ones by field name."""
    changes = {}
    if start is not None:
        changes["start"] = _parse_time(start)
    if end is not None:
        changes["end"] = _parse_time(end)
    if title is not None:
        _check_title(title)
        changes["title"] = title
    if tags is not None:
        changes["tags"] = _parse_tags(tags)
    if tentative is not None:
        _check_flag(tentative)
        changes["tentative"] = tentative
    if "start" in changes and "end" in changes:
        _check_order(changes["start"], changes["end"])
    return changes


def _join(spans):
    """Join (start, end) spans that overlap or touch; return them in order."""
    joined = []
    for start, end in sorted(map(tuple, spans)):
        if joined and start <= joined[-1][1]:
            joined[-1][1] = max(joined[-1][1], end)
        else:
            joined.append([start, end])
    return joined


def _gaps(first, last, taken):
    """Return the (start, end) spans from first to last around the taken ones.

    The taken spans must be in order, apart from each other and between first
    and last. A returned span is empty where a taken one reaches first or last.
    """
    edges = [first, *(moment for span in taken for moment in span), last]
    return zip(edges[::2], edges[1::2])


def _format_pairs(spans):
    return [[_format_time(a), _format_time(b)] for a, b in spans]


def _long_gaps(first, last, taken, minutes):
    """Return the gaps around the taken spans that last at least minutes."""
    # Counted in whole minutes: a huge integer does not fit a timedelta.
    gaps = _gaps(first, last, taken)
    return [(a, b) for a, b in gaps if (b - a) // _MINUTE >= minutes]


def _total_minutes(spans):
    """Return how many minutes the (start, end) spans last together."""
    return sum((end - start for start, end in spans), timedelta()) // _MINUTE


def _escape_title(title):
    """Return the title as it stands in the text form, on one line."""
    return title.translate(str.maketrans(_ESCAPES))


def _unescape_title(written):
    """Return the title that stands in the text form as written."""
    # A backslash that starts no escape is kept; from_text then rejects the text.
    return re.sub(r"\\[\\nr]", lambda found: _UNESCAPES[found[0]], written)


def _hours_line(weekday, start, end):
    return f"hours|{weekday}|{start}|{end}"


def _entry_line(entry):
    """Return the line of the text form for an entry given as a dict."""
    fields = (
        "entry",
        str(entry["id"]),
        entry["start"],
        entry["end"],
        "tentative" if entry["tentative"] else "firm",
        ",".join(entry["tags"]),
        _escape_title(entry["title"]),
    )
    return "|".join(fields)


def _allowed_when_locked(method):
    """Mark a method that cannot change the contents of a calendar."""
    method.allowed_when_locked = True
    return method


def _no_step(method):
    """Mark a method whose changes of the contents are not recorded as a step."""
    method.no_step = True
    return method


def _record_step(method):
    """Make all that one call of the method changes a single step to undo."""

    @wraps(method)
    def recorded(self, /, *args, **kwargs):
        # A method called by another one is part of the outer call's step.
        if self._recording:
            return method(self, *args, **kwargs)
        before = [dict(table) for table in self._contents()]
        self._recording = True
        try:
            result = method(self, *args, **kwargs)
        finally:
            self._recording = False
        self._remember(before)
        return result

    return recorded


def _refuse_when_locked(method):
    @wraps(method)
    def guarded(self, /, *args, **kwargs):
        if self.locked():
            raise Locked("the calendar is locked")
        return method(self, *args, **kwargs)

    return guarded


def _lockable(cls):
    """Guard every public method that is not marked as allowed when locked.

    Unless marked with _no_step, a guarded method also records its changes.
    """
    for name, member in list(vars(cls).items()):
        public = not name.startswith("_") and isfunction(member)
        if public and not hasattr(member, "allowed_when_locked"):
            step = member if hasattr(member, "no_step") else _record_step(member)
            setattr(cls, name, _refuse_when_locked(step))
    return cls


@dataclass(frozen=True)
class _Entry:
    id: int
    start: datetime
    end: datetime
    title: str
    tags: frozenset
    tentative: bool

    def has_tag(self, tag):
        """Tell whether the entry has the tag; every entry has the tag None."""
        return tag is None or tag in self.tags

    def overlaps(self, start, end):
        """Tell whether the entry shares any time with start up to end."""
        return self.start < end and start < self.end

    def moved(self, offset):
        """Return the same entry, later by offset."""
        return replace(self, start=self.start + offset, end=self.end + offset)

    def renamed_tag(self, old, new):
        """Return the same entry, with the tag new in place of old."""
        return replace(self, tags=self.tags - {old} | {new})

    def outside(self, start, end):
        """Return the parts of the entry before start and after end, in order."""
        parts = (self.start, min(self.end, start)), (max(self.start, end), self.end)
        return [replace(self, start=a, end=b) for a, b in parts if a < b]

    def sort_key(self):
        return self.start, self.end, self.id

    def as_dict(self):
        return {
            "id": self.id,
            "start": _format_time(self.start),
            "end": _format_time(self.end),
            "title": self.title,
            "tags": sorted(self.tags),
            "tentative": self.tentative,
        }


@_lockable
class Calendar:
    """A collection of entries, independent of all other calendars."""

    def __init__(self):
        self._entries = {}  # id -> _Entry
        self._hours = {}  # weekday 1 to 7 -> (start, end) since midnight
        self._last_id = 0  # never lowered, so that no id is given twice
        self._locked = False
        # Per step, what to restore: (table, key, value), where the value None
        # stands for a key that the table did not have.
        self._steps = []
        self._recording = False

    @_allowed_when_locked
    def lock(self):
        """Refuse changes of the contents from now on."""
        self._locked = True

    @_allowed_when_locked
    def unlock(self):
        """Allow changes of the contents again."""
        self._locked = False

    @_allowed_when_locked
    def locked(self):
        """Tell whether the calendar is locked."""
        return self._locked

    def add(self, start, end, title="", tags=(), tentative=False):
        """Store an entry from start up to, not including, end; return its id."""
        first, last = _parse_time(start), _parse_time(end)
        _check_title(title)
        names = _parse_tags(tags)
        _check_flag(tentative)
        _check_order(first, last)
        return self._store_new(_Entry(None, first, last, title, names, tentative))

    def repeat(self, id, days, count):
        """Copy an entry count times, days apart; return the new ids."""
        _check_id(id)
        _check_positive(days, "days")
        _check_positive(count, "count")
        original = self._find(id)
        # Checked before copying: the numbers may be too large for any loop.
        if days * count > (_LAST_DAY - original.end.date()).days:
            raise BadTime("a copy would be after the year 2099")
        return [
            self._store_new(original.moved(timedelta(days=days * number)))
            for number in range(1, count + 1)
        ]

    def change(
        self, id, start=None, end=None, title=None, tags=None, tentative=None
    ):
        """Change the parts of an entry that are not None; return its new dict."""
        _check_id(id)
        given = _parse_changes(start, end, title, tags, tentative)
        changed = replace(self._find(id), **given)
        _check_order(changed.start, changed.end)
        self._entries[changed.id] = changed
        return changed.as_dict()

    @_no_step
    def undo(self):
        """Take back the latest step; return False if there is none left."""
        if not self._steps:
            return False
        for table, key, value in self._steps.pop():
            if value is None:
                del table[key]
            else:
                table[key] = value
        return True

    def _contents(self):
        """Return the dicts that together hold the contents of the calendar."""
        return self._entries, self._hours

    def _remember(self, before):
        """Record a step if the contents differ from the dicts before."""
        step = [
            (table, key, old.get(key))
            for table, old in zip(self._contents(), before)
            for key in old.keys() | table.keys()
            if old.get(key) != table.get(key)
        ]
        if step:
            self._steps.append(step)

    def set_hours(self, weekday, start, end):
        """Set the working hours of a weekday, 1 for Monday to 7 for Sunday."""
        _check_weekday(weekday)
        self._hours[weekday] = _parse_hours(start, end)

    def clear_hours(self, weekday):
        """Take the working hours of a weekday away, if it has any."""
        _check_weekday(weekday)
        self._hours.pop(weekday, None)

    @_allowed_when_locked
    def hours(self):
        """Return [weekday, start, end] for each weekday with working hours."""
        return [
            [weekday, _format_clock(start), _format_clock(end)]
            for weekday, (start, end) in sorted(self._hours.items())
        ]

    @_allowed_when_locked
    def to_text(self):
        """Return the contents and the next id as lines of text."""
        lines = [f"spans|{self._last_id + 1}"]
        lines += [_hours_line(*hours) for hours in self.hours()]
        lines += [_entry_line(entry) for entry in self.entries()]
        return "".join(f"{line}\n" for line in lines)

    def _read_line(self, line):
        """Store what a line of the text form, other than the first, holds."""
        kind, rest = line.split("|", 1)
        if kind == "hours":
            self._read_hours(rest)
        else:
            self._read_entry(rest)

    def _read_hours(self, fields):
        weekday, start, end = fields.split("|")
        number = int(weekday)
        _check_weekday(number)
        self._hours[number] = _parse_hours(start, end)

    def _read_entry(self, fields):
        # The title comes last, as it may hold "|" itself.
        id, start, end, status, tags, title = fields.split("|", 5)
        number = int(id)
        _check_positive(number, "an id")
        if number > self._last_id:
            raise BadText("an id is not below the next id")
        first, last = _parse_time(start), _parse_time(end)
        _check_order(first, last)
        self._entries[number] = _Entry(
            number,
            first,
            last,
            _unescape_title(title),
            _parse_tags(tags.split(",") if tags else []),
            status == "tentative",
        )

    @_allowed_when_locked
    def get(self, id):
        """Return the entry with this id as a dict."""
        return self._find(id).as_dict()

    def remove(self, id):
        """Delete the entry with this id and return the dict it had."""
        entry = self._find(id)
        del self._entries[entry.id]
        return entry.as_dict()

    def clear(self, start, end, tag=None):
        """Empty the time from start up to end; return the ids of hit entries.

        With a tag, only the entries that have it are touched. An entry that
        reaches out on both sides keeps its id before start, and its part after
        end becomes a new entry.
        """
        first, last = _parse_time(start), _parse_time(end)
        wanted = _parse_tag_filter(tag)
        _check_order(first, last)
        hit = sorted(
            (e for e in self._tagged(wanted) if e.overlaps(first, last)),
            key=lambda e: e.id,  # new ids follow the order of the split ones
        )
        for entry in hit:
            self._cut(entry, first, last)
        return [entry.id for entry in hit]

    def _cut(self, entry, start, end):
        """Keep only what the entry has outside the time from start to end."""
        parts = entry.outside(start, end)
        if not parts:
            del self._entries[entry.id]
            return
        self._entries[entry.id] = parts[0]
        for part in parts[1:]:
            self._store_new(part)

    def _store_new(self, entry):
        """Store the entry under an id never used before; return that id."""
        self._last_id += 1
        self._entries[self._last_id] = replace(entry, id=self._last_id)
        return self._last_id

    def _find(self, id):
        _check_id(id)
        if id not in self._entries:
            # Without the id: a huge integer cannot be turned into text.
            raise NotFound("no entry with this id")
        return self._entries[id]

    @_allowed_when_locked
    def entries(self, tag=None):
        """Return the entries, or those with the tag, as dicts in order."""
        wanted = self._tagged(_parse_tag_filter(tag))
        ordered = sorted(wanted, key=_Entry.sort_key)
        return [entry.as_dict() for entry in ordered]

    @_allowed_when_locked
    def tags(self):
        """Return the tags that the entries have, each once."""
        return sorted(set().union(*(entry.tags for entry in self._entries.values())))

    def rename_tag(self, old, new):
        """Replace the tag old by new; return the ids of the entries that had old."""
        before, after = _clean_name(old), _clean_name(new)
        hit = self._tagged(before)
        if not hit:
            raise NotFound("no entry has this tag")
        for entry in hit:
            self._entries[entry.id] = entry.renamed_tag(before, after)
        return sorted(entry.id for entry in hit)

    @_allowed_when_locked
    def busy(self, start, end, tag=None, tentative=True):
        """Return the busy [start, end] pairs between start and end, in order.

        With a tag, only the entries that have it make time busy. With tentative
        False, tentative entries make no time busy.
        """
        first, last = _parse_time(start), _parse_time(end)
        wanted = _parse_tag_filter(tag)
        _check_flag(tentative)
        _check_order(first, last)
        return _format_pairs(self._busy_spans(first, last, wanted, tentative))

    @_allowed_when_locked
    def free(self, start, end, minutes=1, tentative=True):
        """Return the free [start, end] pairs of at least minutes, in order.

        If any weekday has working hours, only time inside them can be free. With
        tentative False, the time of tentative entries can be free.
        """
        first, last = _parse_time(start), _parse_time(end)
        _check_positive(minutes, "minutes")
        _check_flag(tentative)
        _check_order(first, last)
        unfree = self._unfree_spans(first, last, tentative)
        return _format_pairs(_long_gaps(first, last, unfree, minutes))

    @_allowed_when_locked
    def totals(self, start, end):
        """Return {tag: minutes} covered between start and end, leaving out 0."""
        first, last = _parse_time(start), _parse_time(end)
        _check_order(first, last)
        minutes = {
            tag: _total_minutes(self._busy_spans(first, last, tag, tentative=True))
            for tag in self.tags()
        }
        return {tag: total for tag, total in minutes.items() if total}

    @_allowed_when_locked
    def conflicts(self):
        """Return the [id, id] pairs of entries that overlap, in order."""
        pairs = combinations(self._entries.values(), 2)
        return sorted(
            sorted([one.id, other.id])
            for one, other in pairs
            if one.overlaps(other.start, other.end)
        )

    def _tagged(self, tag):
        """Return the entries with the tag, or all entries if it is None."""
        return [entry for entry in self._entries.values() if entry.has_tag(tag)]

    def _busy_spans(self, first, last, tag, tentative):
        """Return the joined busy spans, cut at first and last, in order."""
        clipped = [
            (max(entry.start, first), min(entry.end, last))
            for entry in self._tagged(tag)
            if (tentative or not entry.tentative) and entry.overlaps(first, last)
        ]
        return _join(clipped)

    def _unfree_spans(self, first, last, tentative):
        """Return the joined spans that are not free, cut at first and last."""
        busy = self._busy_spans(first, last, None, tentative)
        if not self._hours:
            return busy
        closed = _gaps(first, last, self._working_spans(first, last))
        return _join([*busy, *closed])

    def _working_spans(self, first, last):
        """Return the joined working time, cut at first and last, in order."""
        spans = []
        midnight = datetime.combine(first.date(), datetime.min.time())
        while midnight < last:
            hours = self._hours.get(midnight.isoweekday())
            if hours:
                start = max(midnight + hours[0], first)
                end = min(midnight + hours[1], last)
                if start < end:
                    spans.append((start, end))
            midnight += _DAY
        return _join(spans)


def _read_calendar(text):
    """Return a calendar with what the lines of the text hold.

    This accepts more than to_text writes, such as lines in any order.
    """
    # Only "\n" ends a line: a title may hold other line separators.
    header, *lines = text.split("\n")[:-1]
    _, next_id = header.split("|")
    number = int(next_id)
    _check_positive(number, "a next id")
    calendar = Calendar()
    calendar._last_id = number - 1
    for line in lines:
        calendar._read_line(line)
    return calendar


def from_text(text):
    """Return a new calendar with the contents and next id that the text holds."""
    if not isinstance(text, str):
        raise BadValue(f"not a text but of type {type(text).__name__}")
    try:
        calendar = _read_calendar(text)
        # The one test of order, spelling and repeats: writing gives the text.
        written = calendar.to_text()
    except (ValueError, SpansError) as error:
        raise BadText(f"not the text of a calendar: {error}") from None
    if written != text:
        raise BadText("not the text of a calendar: to_text writes it otherwise")
    return calendar


class Group:
    """Calendars under names; the group holds the calendars themselves."""

    def __init__(self):
        self._calendars = {}  # cleaned name -> Calendar

    def put(self, name, calendar):
        """Store a calendar under the name, in place of any that had it."""
        key = _clean_name(name)
        if not isinstance(calendar, Calendar):
            raise BadValue(f"not a calendar but of type {type(calendar).__name__}")
        self._calendars[key] = calendar

    def drop(self, name):
        """Take the calendar with this name out of the group."""
        key = _clean_name(name)
        if key not in self._calendars:
            raise NotFound(f"no calendar with the name {key!r}")
        del self._calendars[key]

    def names(self):
        """Return the names of the calendars."""
        return sorted(self._calendars)

    def free(self, start, end, minutes=1):
        """Return the [start, end] pairs of at least minutes that all have free."""
        first, last = _parse_time(start), _parse_time(end)
        _check_positive(minutes, "minutes")
        _check_order(first, last)
        unfree = _join(
            span
            for calendar in self._calendars.values()
            for span in calendar._unfree_spans(first, last, tentative=True)
        )
        return _format_pairs(_long_gaps(first, last, unfree, minutes))

    def available(self, start, end):
        """Return the names of the calendars free all the time from start to end."""
        first, last = _parse_time(start), _parse_time(end)
        _check_order(first, last)
        return [
            name
            for name in self.names()
            if self._is_free(self._calendars[name], first, last)
        ]

    @staticmethod
    def _is_free(calendar, first, last):
        unfree = calendar._unfree_spans(first, last, tentative=True)
        # Not "not unfree": working hours can leave empty spans at the edges.
        return _long_gaps(first, last, unfree, 1) == [(first, last)]
