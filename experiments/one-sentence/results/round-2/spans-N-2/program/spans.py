"""A small calendar of time spans. The requirements are in REQUIREMENTS.md."""

import re
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from functools import wraps

TIME_PATTERN = re.compile(r"(20[0-9]{2})-([0-9]{2})-([0-9]{2}) ([0-9]{2}):([0-9]{2})")
TIME_FORMAT = "%Y-%m-%d %H:%M"
CLOCK_PATTERN = re.compile(r"([01][0-9]|2[0-3]):([0-5][0-9])")
END_OF_DAY = "24:00"  # allowed only as the end of working hours
NAME_PATTERN = re.compile(r"[A-Za-z0-9-]{1,20}")
LAST_TIME = datetime(2099, 12, 31, 23, 59)  # the latest that TIME_PATTERN allows
# How a title is written in the text form, see Calendar.to_text.
ESCAPES = {"\\": "\\\\", "\n": "\\n", "\r": "\\r"}
UNESCAPES = {written: char for char, written in ESCAPES.items()}
ESCAPE_PATTERN = re.compile("|".join(map(re.escape, UNESCAPES)))


class SpansError(Exception):
    """Base class of all errors of this module."""


class BadTime(SpansError):
    """A value is not a time."""


class BadSpan(SpansError):
    """The start of a span is not before its end."""


class BadValue(SpansError):
    """An argument has a wrong type or value and no other error is named for it."""


class BadName(SpansError):
    """A value is not a name."""


class NotFound(SpansError):
    """No entry has the id or tag asked for, or no calendar in a group the name."""


class Locked(SpansError):
    """The calendar is locked against changes of its contents."""


class BadText(SpansError):
    """A string is not the text form of any calendar."""


def _not_a_time(value):
    # Only a string is shown: repr() of other objects can itself raise.
    shown = repr(value) if isinstance(value, str) else type(value).__name__
    return BadTime(f"not a time: {shown}")


def _parse_time(value):
    match = TIME_PATTERN.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise _not_a_time(value)
    try:
        return datetime(*map(int, match.groups()))
    except ValueError as error:
        raise _not_a_time(value) from error


def _parse_clock(value):
    """Return a time of day as the time passed since midnight."""
    match = CLOCK_PATTERN.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise _not_a_time(value)
    hours, minutes = map(int, match.groups())
    return timedelta(hours=hours, minutes=minutes)


def _parse_closing_clock(value):
    """Like _parse_clock, but the end of the day is allowed too."""
    return timedelta(days=1) if value == END_OF_DAY else _parse_clock(value)


def _parse_given(parse, value):
    """Parse a value that may be left out as None."""
    return None if value is None else parse(value)


def _parse_name(value):
    """Return the cleaned form, the only one that is stored or compared."""
    cleaned = value.strip(" ") if isinstance(value, str) else ""
    if NAME_PATTERN.fullmatch(cleaned) is None:
        # The value is not shown: it can be of any type and size.
        raise BadName("not a name")
    return cleaned.lower()


def _parse_tags(value):
    """Return the tags as a sorted tuple without repeats."""
    if not isinstance(value, (list, tuple)):
        raise BadValue(f"not a list of tags: {type(value).__name__}")
    return tuple(sorted({_parse_name(tag) for tag in value}))


def _check_order(start, end, show=None):
    if start >= end:
        show = show or _format_time
        shown = show(start), show(end)
        raise BadSpan(f"start {shown[0]!r} is not before end {shown[1]!r}")


def _is_integer(value):
    # bool is a subclass of int, but True and False are not integers here.
    return isinstance(value, int) and not isinstance(value, bool)


def _check_id(value):
    if not _is_integer(value):
        raise BadValue(f"not an id: {type(value).__name__}")


def _check_title(value):
    if not isinstance(value, str):
        raise BadValue(f"not a title: {type(value).__name__}")


def _parse_flag(value):
    # Only True and False themselves: 1, 0 and other truthy values are refused.
    if not isinstance(value, bool):
        raise BadValue(f"not True or False: {type(value).__name__}")
    return value


def _check_positive(value, name):
    if not _is_integer(value) or value < 1:
        # The value is not shown: a huge int cannot be turned into a string.
        raise BadValue(f"{name} is not an integer of at least 1")


def _check_weekday(value):
    if not _is_integer(value) or not 1 <= value <= 7:
        # The value is not shown: a huge int cannot be turned into a string.
        raise BadValue("weekday is not an integer from 1 to 7")


def _check_shift(entry, days):
    """Check that the entry, moved this many days later, stays within the years."""
    # Compared in days: a timedelta cannot hold every int. The end is the later time.
    if days > (LAST_TIME - entry.end).days:
        raise BadTime("a copy would be after the year 2099")


def _format_time(time):
    return time.strftime(TIME_FORMAT)


def _format_clock(clock):
    """Return the time since midnight as HH:MM; a whole day is 24:00."""
    hours, minutes = divmod(clock // timedelta(minutes=1), 60)
    return f"{hours:02}:{minutes:02}"


def _escape(title):
    return title.translate(str.maketrans(ESCAPES))


def _unescape(written):
    return ESCAPE_PATTERN.sub(lambda match: UNESCAPES[match[0]], written)


def _format_spans(spans):
    return [[_format_time(start), _format_time(end)] for start, end in spans]


def _join_spans(spans):
    """Join spans, given in order of start, that overlap or touch."""
    joined = []
    for start, end in spans:
        if joined and start <= joined[-1][1]:
            joined[-1][1] = max(joined[-1][1], end)
        else:
            joined.append([start, end])
    return joined


def _union(spans):
    """Join spans, given in any order, that overlap or touch."""
    # key=tuple: spans can be tuples and lists, which do not compare to each other.
    return _join_spans(sorted(spans, key=tuple))


def _gaps(spans, first, last):
    """Return what joined spans leave of first to last; some gaps may be empty."""
    edges = [first, *(time for span in spans for time in span), last]
    return zip(edges[::2], edges[1::2])


def _minutes_between(start, end):
    return (end - start) // timedelta(minutes=1)


def _free_pairs(blocked, first, last, minutes):
    """Return as strings the gaps of at least this many minutes, see _gaps."""
    return _format_spans(
        (start, end)
        for start, end in _gaps(blocked, first, last)
        # Counted in minutes: a timedelta cannot hold every int.
        if _minutes_between(start, end) >= minutes
    )


@dataclass(frozen=True, order=True)
class _Entry:
    # The order of the fields is the order in which entries are listed.
    start: datetime
    end: datetime
    id: int
    # Ids are unique, so the order is settled before the fields below. They are
    # compared all the same: undo needs unequal entries for any difference.
    title: str
    tags: tuple  # cleaned, sorted, without repeats
    tentative: bool  # busy and free can be asked to ignore these

    def as_dict(self):
        return {
            "id": self.id,
            "start": _format_time(self.start),
            "end": _format_time(self.end),
            "title": self.title,
            "tags": list(self.tags),
            "tentative": self.tentative,
        }

    def as_line(self):
        """Return the entry's line of the text form, without the line feed."""
        fields = (
            "entry",
            str(self.id),
            _format_time(self.start),
            _format_time(self.end),
            "tentative" if self.tentative else "firm",
            ",".join(self.tags),
            _escape(self.title),  # last, as it may contain "|"
        )
        return "|".join(fields)

    @classmethod
    def from_fields(cls, id, start, end, flag, tags, title):
        """Make an entry from the fields that as_line writes after "entry".

        Other spellings of the same entry may pass; from_text refuses them.
        """
        first, last = _parse_time(start), _parse_time(end)
        _check_order(first, last)
        names = _parse_tags(tags.split(",") if tags else [])
        tentative = flag == "tentative"
        return cls(first, last, int(id), _unescape(title), names, tentative)

    def has_tag(self, tag):
        """Tell whether the entry has the tag; every entry has the tag None."""
        return tag is None or tag in self.tags

    def with_tag_renamed(self, old, new):
        """Return a copy of the entry that has the tag new in place of old."""
        names = [new if tag == old else tag for tag in self.tags]
        return replace(self, tags=_parse_tags(names))

    def overlaps(self, first, last):
        """Tell whether the entry shares at least one minute with first to last."""
        return self.start < last and self.end > first


def _refused_when_locked(method):
    """Mark a Calendar method that can change the contents; a lock refuses it.

    The check runs before the method sees its arguments, so Locked comes before
    every other error.
    """

    @wraps(method)
    def guarded(self, /, *args, **kwargs):
        if self._locked:
            raise Locked("the calendar is locked")
        return method(self, *args, **kwargs)

    return guarded


def _changes_contents(method):
    """Mark a Calendar method whose changes of the contents undo can take back.

    Every method that can change the contents needs this mark, except undo. A
    lock refuses it. One call is one step of the history, also if it calls
    other marked methods.
    """

    @wraps(method)
    def recorded(self, /, *args, **kwargs):
        if self._in_step:  # the outermost call records the whole step
            return method(self, *args, **kwargs)
        before = [dict(table) for table in self._contents()]
        self._in_step = True
        try:
            result = method(self, *args, **kwargs)
        finally:
            self._in_step = False
        self._record_step(before)
        return result

    return _refused_when_locked(recorded)


class Calendar:
    def __init__(self):
        self._entries = {}  # id -> _Entry
        self._last_id = 0  # never goes down, so no id is given twice
        self._locked = False
        self._hours = {}  # weekday 1..7 -> (start, end) since midnight
        # One list per step of (table, key, value before it, None if none).
        self._history = []
        self._in_step = False  # True while a marked method runs

    def lock(self):
        """Refuse all changes of the contents until unlock() is called."""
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
        entry = _Entry(first, last, self._new_id(), title, names, flag)
        self._entries[entry.id] = entry
        return entry.id

    @_changes_contents
    def repeat(self, id, days, count):
        """Copy the entry count times, days apart; return the new ids."""
        _check_id(id)
        _check_positive(days, "days")
        _check_positive(count, "count")
        entry = self._find(id)
        _check_shift(entry, days * count)  # the last copy, before any is made
        step = timedelta(days=days)
        return [self._add_copy(entry, step * n) for n in range(1, count + 1)]

    @_changes_contents
    def change(
        self, id, start=None, end=None, title=None, tags=None, tentative=None
    ):
        """Change the parts that are not None; return the entry's new dict."""
        _check_id(id)
        first = _parse_given(_parse_time, start)
        last = _parse_given(_parse_time, end)
        if title is not None:
            _check_title(title)
        names = _parse_given(_parse_tags, tags)
        flag = _parse_given(_parse_flag, tentative)
        if first is not None and last is not None:
            _check_order(first, last)
        parts = {
            "start": first,
            "end": last,
            "title": title,
            "tags": names,
            "tentative": flag,
        }
        given = {name: value for name, value in parts.items() if value is not None}
        changed = replace(self._find(id), **given)
        # A single new time must also fit the one the entry already has.
        _check_order(changed.start, changed.end)
        self._entries[changed.id] = changed
        return changed.as_dict()

    @_changes_contents
    def clear(self, start, end, tag=None):
        """Empty the time from start to end; return the ids of the entries hit.

        With a tag, only entries with that tag are touched. The ids of new
        entries, made by splitting one, are not returned.
        """
        first, last = _parse_time(start), _parse_time(end)
        name = _parse_given(_parse_name, tag)
        _check_order(first, last)
        # In order of id, as that is the order in which split entries get new ids.
        hit = sorted(
            entry.id
            for entry in self._entries.values()
            if entry.has_tag(name) and entry.overlaps(first, last)
        )
        for id in hit:
            self._cut_out(self._entries[id], first, last)
        return hit

    def get(self, id):
        """Return the entry with this id as a new dict."""
        return self._find(id).as_dict()

    @_changes_contents
    def remove(self, id):
        """Delete the entry with this id and return the dict it had."""
        entry = self._find(id)
        del self._entries[entry.id]
        return entry.as_dict()

    @_changes_contents
    def rename_tag(self, old, new):
        """Replace the tag old by new in all entries; return the ids of these."""
        old_name, new_name = _parse_name(old), _parse_name(new)
        hit = sorted(
            entry.id for entry in self._entries.values() if entry.has_tag(old_name)
        )
        if not hit:
            raise NotFound("no entry with this tag")
        for id in hit:
            entry = self._entries[id]
            self._entries[id] = entry.with_tag_renamed(old_name, new_name)
        return hit

    @_refused_when_locked
    def undo(self):
        """Take back the latest step; return False if there is none."""
        if not self._history:
            return False
        for table, key, value in self._history.pop():
            self._put_back(table, key, value)
        return True

    @_changes_contents
    def set_hours(self, weekday, start, end):
        """Set the working hours of a weekday, 1 (Monday) to 7 (Sunday)."""
        _check_weekday(weekday)
        opening, closing = _parse_clock(start), _parse_closing_clock(end)
        _check_order(opening, closing, _format_clock)
        self._hours[weekday] = (opening, closing)

    @_changes_contents
    def clear_hours(self, weekday):
        """Take the working hours of a weekday away, if it has any."""
        _check_weekday(weekday)
        self._hours.pop(weekday, None)

    def hours(self):
        """Return [weekday, start, end] of the days with working hours."""
        return [
            [weekday, _format_clock(start), _format_clock(end)]
            for weekday, (start, end) in sorted(self._hours.items())
        ]

    def to_text(self):
        """Return the next id, the working hours and the entries as lines."""
        lines = [f"spans|{self._last_id + 1}"]
        # int(): a weekday of a subclass of int may be shown as something else.
        lines += [
            f"hours|{int(weekday)}|{start}|{end}"
            for weekday, start, end in self.hours()
        ]
        lines += [entry.as_line() for entry in self._sorted_entries()]
        return "".join(f"{line}\n" for line in lines)

    def _load_line(self, line):
        """Store what one line of the text form, after the first, says."""
        kind, *fields = line.split("|", 6)  # a title may contain "|"
        if kind == "hours":
            weekday, start, end = fields
            self.set_hours(int(weekday), start, end)
        elif kind == "entry":
            self._load_entry(_Entry.from_fields(*fields))
        else:
            raise BadText("unknown line")

    def _load_entry(self, entry):
        if not 1 <= entry.id <= self._last_id:
            raise BadText("an id is not from 1 to below the next id")
        self._entries[entry.id] = entry

    def _new_id(self):
        self._last_id += 1
        return self._last_id

    def _add_copy(self, entry, shift):
        """Store a copy of the entry, this much later; return its id."""
        return self._add_like(entry, entry.start + shift, entry.end + shift)

    def _add_like(self, entry, start, end):
        """Store a copy of the entry with these times; return its new id."""
        copy = replace(entry, id=self._new_id(), start=start, end=end)
        self._entries[copy.id] = copy
        return copy.id

    def _cut_out(self, entry, first, last):
        """Take first to last out of an entry that overlaps it.

        The earliest part left keeps the id; a second part becomes a new entry.
        """
        parts = _gaps([(first, last)], entry.start, entry.end)
        remaining = [(start, end) for start, end in parts if start < end]
        if not remaining:
            del self._entries[entry.id]
            return
        (start, end), *others = remaining
        self._entries[entry.id] = replace(entry, start=start, end=end)
        for start, end in others:
            self._add_like(entry, start, end)

    def _contents(self):
        """Return the dicts that undo restores; their values are immutable."""
        return self._entries, self._hours

    def _record_step(self, before):
        """Remember how the contents differ from before, if they do at all."""
        step = [
            (table, key, old.get(key))
            for table, old in zip(self._contents(), before)
            for key in old.keys() | table.keys()
            if old.get(key) != table.get(key)
        ]
        if step:
            self._history.append(step)

    def _put_back(self, table, key, value):
        if value is None:
            del table[key]
        else:
            table[key] = value

    def _find(self, id):
        _check_id(id)
        if id not in self._entries:
            # The id is not shown: a huge int cannot be turned into a string.
            raise NotFound("no entry with this id")
        return self._entries[id]

    def entries(self, tag=None):
        """Return entries, of one tag if given, sorted by start, end and id."""
        name = _parse_given(_parse_name, tag)
        return [entry.as_dict() for entry in self._sorted_entries(name)]

    def tags(self):
        """Return all tags that entries have, each once, sorted."""
        return sorted({tag for entry in self._entries.values() for tag in entry.tags})

    def busy(self, start, end, tag=None, tentative=True):
        """Return the busy [start, end] pairs between start and end, in order.

        With a tag, only entries with that tag are looked at.
        With tentative=False, tentative entries are ignored.
        """
        first, last = _parse_time(start), _parse_time(end)
        name = _parse_given(_parse_name, tag)
        flag = _parse_flag(tentative)
        _check_order(first, last)
        return _format_spans(self._busy_spans(first, last, flag, name))

    def free(self, start, end, minutes=1, tentative=True):
        """Return the free [start, end] pairs of at least this many minutes.

        Once any weekday has working hours, only time inside them is free.
        With tentative=False, tentative entries are ignored.
        """
        first, last = _parse_time(start), _parse_time(end)
        _check_positive(minutes, "minutes")
        flag = _parse_flag(tentative)
        _check_order(first, last)
        blocked = self._blocked_spans(first, last, flag)
        return _free_pairs(blocked, first, last, minutes)

    def totals(self, start, end):
        """Return {tag: minutes it covers from start to end}, without zeros.

        Tentative entries count like all others.
        """
        first, last = _parse_time(start), _parse_time(end)
        _check_order(first, last)
        covered = {
            tag: self._covered_minutes(first, last, tag) for tag in self.tags()
        }
        return {tag: minutes for tag, minutes in covered.items() if minutes}

    def conflicts(self):
        """Return the [id, id] pairs of entries that share at least one minute.

        Tentative entries count like all others.
        """
        pairs = []
        running = []  # the entries seen so far that may overlap later ones
        for entry in self._sorted_entries():
            running = [other for other in running if other.end > entry.start]
            pairs.extend(sorted([other.id, entry.id]) for other in running)
            running.append(entry)
        return sorted(pairs)

    def _sorted_entries(self, tag=None):
        return sorted(e for e in self._entries.values() if e.has_tag(tag))

    def _busy_spans(self, first, last, tentative, tag=None):
        clipped = (
            (max(entry.start, first), min(entry.end, last))
            for entry in self._sorted_entries(tag)
            if (tentative or not entry.tentative) and entry.overlaps(first, last)
        )
        return _join_spans(clipped)

    def _covered_minutes(self, first, last, tag):
        """Count the minutes from first to last covered by entries with the tag."""
        spans = self._busy_spans(first, last, tentative=True, tag=tag)
        return sum(_minutes_between(start, end) for start, end in spans)

    def _blocked_spans(self, first, last, tentative):
        """Return the joined spans from first to last that are not free."""
        busy = self._busy_spans(first, last, tentative)
        if not self._hours:
            return busy
        working = _join_spans(self._working_spans(first, last))
        off = _gaps(working, first, last)
        return _union([*busy, *off])

    def _working_spans(self, first, last):
        """Yield the working hours of each day, cut to first and last, in order."""
        midnight = datetime.combine(first.date(), datetime.min.time())
        for passed in range((last - midnight).days + 1):
            day = midnight + timedelta(days=passed)
            hours = self._hours.get(day.isoweekday())
            if hours is None:
                continue
            start, end = max(day + hours[0], first), min(day + hours[1], last)
            if start < end:
                yield start, end


def _load_calendar(text):
    """Build a calendar from the text; it may accept more than to_text writes."""
    # The last part is what follows the final line feed.
    header, *lines, _ = text.split("\n")
    kind, next_id = header.split("|")
    if kind != "spans" or int(next_id) < 1:
        raise BadText("bad first line")
    calendar = Calendar()
    calendar._last_id = int(next_id) - 1
    for line in lines:
        calendar._load_line(line)
    calendar._history.clear()  # loading is nothing to undo
    return calendar


def from_text(text):
    """Return a new calendar with what Calendar.to_text wrote."""
    if not isinstance(text, str):
        raise BadValue(f"not a text: {type(text).__name__}")
    try:
        calendar = _load_calendar(text)
    # TypeError: a line with a wrong number of fields.
    except (SpansError, TypeError, ValueError) as error:
        raise BadText("not the text of a calendar") from error
    # This refuses all that is not written exactly as to_text does it, such as
    # lines in another order, repeated ids or weekdays and unclean tags.
    if calendar.to_text() != text:
        raise BadText("not the text of a calendar")
    return calendar


def _check_calendar(value):
    if not isinstance(value, Calendar):
        raise BadValue(f"not a calendar: {type(value).__name__}")


class Group:
    """Calendars under names. It holds the calendars themselves, not copies."""

    def __init__(self):
        self._calendars = {}  # cleaned name -> Calendar

    def put(self, name, calendar):
        """Store the calendar under the name, replacing one of the same name."""
        cleaned = _parse_name(name)
        _check_calendar(calendar)
        self._calendars[cleaned] = calendar

    def drop(self, name):
        """Take the calendar of this name out of the group."""
        cleaned = _parse_name(name)
        if cleaned not in self._calendars:
            raise NotFound("no calendar with this name")
        del self._calendars[cleaned]

    def names(self):
        """Return the names, sorted."""
        return sorted(self._calendars)

    def free(self, start, end, minutes=1):
        """Return the [start, end] pairs in which all calendars are free at once.

        Pairs shorter than this many minutes are left out.
        """
        first, last = _parse_time(start), _parse_time(end)
        _check_positive(minutes, "minutes")
        _check_order(first, last)
        blocked = _union(
            span
            for calendar in self._calendars.values()
            for span in calendar._blocked_spans(first, last, tentative=True)
        )
        return _free_pairs(blocked, first, last, minutes)

    def available(self, start, end):
        """Return the names of the calendars free all the time from start to end."""
        first, last = _parse_time(start), _parse_time(end)
        _check_order(first, last)
        return [
            name
            for name, calendar in sorted(self._calendars.items())
            if not calendar._blocked_spans(first, last, tentative=True)
        ]
