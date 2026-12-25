"""A small calendar of entries that last from a start time to an end time.

Calendars can be put in a group, to find the time that they share.
"""

import bisect
import collections
import functools
import itertools
import re
from datetime import date, datetime, timedelta

# [0-9] rather than \d, which also matches the digits of other scripts.
_TIME_FORM = re.compile(r"(20[0-9]{2})-([0-9]{2})-([0-9]{2}) ([0-9]{2}):([0-9]{2})")
# How to_text writes a title, so that it stays on one line.
_ESCAPES = {"\\": r"\\", "\n": r"\n", "\r": r"\r"}
_UNESCAPES = {written: char for char, written in _ESCAPES.items()}
# Spelled out, as \w and ignoring case would also allow other letters and digits.
_NAME_FORM = re.compile(r"[A-Za-z0-9-]{1,20}")
_LAST_DATE = date(2099, 12, 31)  # the last one that _TIME_FORM allows
# The times of day `HH:MM` that working hours can start and end at.
_OPENING_FORM = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")
_CLOSING_FORM = re.compile(rf"{_OPENING_FORM.pattern}|24:00")


class SpansError(Exception):
    """Base class of all errors of this module."""


class BadValue(SpansError):
    """An argument of the wrong type or outside the allowed values.

    For arguments that have no more telling error of their own.
    """


class BadTime(SpansError):
    """A value is not a time."""


class BadSpan(SpansError):
    """The start of a span is not before its end."""


class BadName(SpansError):
    """A value is not a name."""


class NotFound(SpansError):
    """There is no entry with the id or tag, or no calendar with the name."""


class Locked(SpansError):
    """The calendar is locked, so its contents cannot be changed."""


class BadText(SpansError):
    """A value is not the text of a calendar."""


# The rule for locking, which holds for every method of Calendar:
# - A method that is able to change the contents is marked with
#   _changes_contents, which puts the lock before every other rule below.
#   undo is the one exception: it is marked with _needs_unlocked only.
#
# The rules for undo:
# - _changes_contents makes each call that changes the contents one step, also
#   if it calls other methods that change them.
# - A stored entry and its lists are never changed, only replaced or deleted,
#   as the steps to undo still hold them. So never hand one out, only a copy.
# - The contents are what the dicts of _contents hold: the entries and the
#   working hours. The ids already used are not part of them, so undo never
#   gives an id back.
#
# The rules for errors, which hold for every call of Calendar and Group:
# - A call that raises changes nothing and uses up no id, so make every check
#   before the first change.
# - Check each argument by itself in the order of the signature, then the
#   arguments against each other, then against what is stored.
# - An integer is never a bool or a float.
#
# The rules for results, which hold for every call of Calendar and Group:
# - Every list, also one inside another result, is sorted: entries by start,
#   end and id, everything else as Python sorts it.
# - Lists and dicts are new ones, and no list given as an argument is kept.
# - A str subclass can compare in its own way, so keep and compare only the
#   plain strings that _clean_arguments returns.
#
# Everything called a name, such as a tag, goes through _clean_name, and only
# what that returns is stored, compared and returned.


def _describe(value):
    """Name value in an error message, without ever failing on it."""
    # The repr of a huge int or of a deeply nested list raises an error.
    if isinstance(value, str):
        return str.__repr__(value)
    return f"a value of type {type(value).__name__}"


def _plain(value):
    """Return the characters of a string as a str."""
    # str(value) would call the __str__ of a subclass.
    return str.__str__(value)


def _clean_time(value):
    """Return value as a str if it is a real `YYYY-MM-DD HH:MM` time."""
    match = _TIME_FORM.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise BadTime(f"not a time: {_describe(value)}")
    try:
        datetime(*map(int, match.groups()))
    except ValueError as error:
        raise BadTime(f"not a time: {_describe(value)}") from error
    return _plain(value)


def _clean_title(value):
    """Return value as a str if it is a string."""
    if not isinstance(value, str):
        raise BadValue(f"not a title: {_describe(value)}")
    return _plain(value)


def _clean_name(value):
    """Return the name in value, without spaces at its ends and in lower case."""
    name = _plain(value).strip(" ") if isinstance(value, str) else None
    if name is None or not _NAME_FORM.fullmatch(name):
        raise BadName(f"not a name: {_describe(value)}")
    return name.lower()


def _clean_tags(value):
    """Return the tags of a list or tuple as a new sorted list without repeats."""
    if not isinstance(value, (list, tuple)):
        raise BadValue(f"not a list or tuple of tags: {_describe(value)}")
    return sorted({_clean_name(tag) for tag in value})


def _clean_clock(value, form):
    """Return value as a str if it is a time of day of the given form."""
    clock = _plain(value) if isinstance(value, str) else ""
    if not form.fullmatch(clock):
        raise BadTime(f"not a time of day: {_describe(value)}")
    return clock


def _is_integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _clean_number(value, of):
    """Return value as an int if it is an integer of at least 1."""
    # int.__index__ drops a subclass, which could compute in its own way.
    if not _is_integer(value) or int.__index__(value) < 1:
        raise BadValue(f"not a number of {of}: {_describe(value)}")
    return int.__index__(value)


def _clean_weekday(value):
    """Return value as an int if it is an integer from 1 to 7."""
    if not _is_integer(value) or int.__index__(value) not in range(1, 8):
        raise BadValue(f"not a weekday: {_describe(value)}")
    return int.__index__(value)


def _clean_tentative(value):
    """Return value if it is True or False."""
    if not isinstance(value, bool):
        raise BadValue(f"not True or False: {_describe(value)}")
    return value


def _clean_calendar(value):
    """Return value if it is a calendar."""
    if not isinstance(value, Calendar):
        raise BadValue(f"not a calendar: {_describe(value)}")
    return value


_CLEANERS = {
    "start": _clean_time,
    "end": _clean_time,
    "title": _clean_title,
    "minutes": functools.partial(_clean_number, of="minutes"),
    "days": functools.partial(_clean_number, of="days"),
    "count": functools.partial(_clean_number, of="copies"),
    "tag": _clean_name,
    "tags": _clean_tags,
    "old": _clean_name,
    "new": _clean_name,
    "tentative": _clean_tentative,
    "name": _clean_name,
    "calendar": _clean_calendar,
}


def _check_order(start, end):
    """Raise BadSpan unless the time start is before the time end."""
    # Times of one fixed form sort as text in the order of time.
    if start >= end:
        raise BadSpan(f"start {start} is not before end {end}")


def _given(**arguments):
    """Return the arguments that are not None, by name and in their order."""
    return {name: value for name, value in arguments.items()
            if value is not None}


def _clean_arguments(arguments):
    """Check and clean the arguments by name, given in the order of the signature.

    Each is checked by itself first, then start against end if both are there.
    Return them by name, each in the form to store and compare.
    """
    cleaned = {name: _CLEANERS[name](value)
               for name, value in arguments.items()}
    if "start" in cleaned and "end" in cleaned:
        _check_order(cleaned["start"], cleaned["end"])
    return cleaned


def _check_id(value):
    """Raise BadValue unless value is an integer."""
    if not _is_integer(value):
        raise BadValue(f"not an id: {_describe(value)}")


def _check_last_date(time, days):
    """Raise BadTime if days after time is after the year 2099."""
    # Compared as numbers of days, as a timedelta cannot hold a huge one.
    if days > (_LAST_DATE - datetime.fromisoformat(time).date()).days:
        raise BadTime("a copy would be after the year 2099")


def _later(time, days):
    """Return the time that is the given number of days after time."""
    later = datetime.fromisoformat(time) + timedelta(days=days)
    return later.isoformat(sep=" ", timespec="minutes")


def _moved(entry, days):
    """Return a copy of a stored entry, the given number of days later."""
    return {**_copy(entry), "start": _later(entry["start"], days),
            "end": _later(entry["end"], days)}


def _sort_key(entry):
    return entry["start"], entry["end"], entry["id"]


def _copy(entry):
    """Return a copy of a stored entry that shares no list with it."""
    return {**entry, "tags": list(entry["tags"])}


def _with_renamed_tag(entry, old, new):
    """Return a stored entry with the tag old replaced by new."""
    # A set, so that new is there only once if the entry had it already.
    tags = {new if tag == old else tag for tag in entry["tags"]}
    return {**entry, "tags": sorted(tags)}


def _clip(pairs, start, end):
    """Yield the part of each pair that lies between start and end, if any."""
    for first, last in pairs:
        first, last = max(first, start), min(last, end)
        if first < last:
            yield first, last


def _outside(first, last, start, end):
    """Return the parts from first to last before start and after end, if any."""
    parts = (first, min(last, start)), (max(first, end), last)
    return [(begin, stop) for begin, stop in parts if begin < stop]


def _join(pairs):
    """Join pairs, sorted by start, that overlap or touch."""
    joined = []
    for first, last in pairs:
        if joined and first <= joined[-1][1]:
            joined[-1][1] = max(joined[-1][1], last)
        else:
            joined.append([first, last])
    return joined


def _gaps(pairs, start, end):
    """Return the pairs between start, the sorted separate pairs and end.

    The first or last of them is empty if a given pair reaches start or end.
    """
    edges = [start, *itertools.chain.from_iterable(pairs), end]
    return [list(gap) for gap in zip(edges[::2], edges[1::2])]


def _dates(start, end):
    """Yield each date from that of the time start to that of the time end."""
    first = datetime.fromisoformat(start).date()
    last = datetime.fromisoformat(end).date()
    for number in range((last - first).days + 1):
        yield first + timedelta(days=number)


def _time_on(day, clock):
    """Return the time at the time of day clock on the date day."""
    hour, minute = map(int, clock.split(":"))
    # Added to midnight, so that 24:00 is 00:00 of the next day.
    time = datetime(day.year, day.month, day.day) + timedelta(
        hours=hour, minutes=minute)
    return time.isoformat(sep=" ", timespec="minutes")


def _working_times(hours, start, end):
    """Yield the working time of each date from start to end, in order.

    The hours are (start, end) pairs of times of day by weekday.
    """
    for day in _dates(start, end):
        if day.isoweekday() in hours:
            yield tuple(_time_on(day, clock)
                        for clock in hours[day.isoweekday()])


def _closed(hours, start, end):
    """Return the pairs between start and end that are not working time.

    Without any working hours, no time is closed. Some pairs may be empty.
    """
    if not hours:
        return []
    # Joined, so that working time goes on across midnight.
    working = _join(_clip(_working_times(hours, start, end), start, end))
    return _gaps(working, start, end)


def _stretches(taken, start, end, minutes):
    """Return the pairs from start to end that no taken pair covers.

    Only those that last at least the given number of minutes, which must be at
    least 1. The taken pairs may be in any order, overlap and be empty, but
    none may reach before start or after end.
    """
    # As minutes is at least 1, this also drops the empty gaps.
    return [gap for gap in _gaps(_join(sorted(taken)), start, end)
            if _minutes_between(*gap) >= minutes]


def _overlapping_ids(entries):
    """Yield the sorted ids of each two entries that share at least one minute.

    The entries must be sorted by start.
    """
    starts = [entry["start"] for entry in entries]
    for index, entry in enumerate(entries):
        # Of the later ones, those that start before this one ends overlap it.
        stop = bisect.bisect_left(starts, entry["end"], index + 1)
        for later in entries[index + 1:stop]:
            yield sorted((entry["id"], later["id"]))


def _minutes_between(first, last):
    """Return the number of minutes from the time first to the time last."""
    length = datetime.fromisoformat(last) - datetime.fromisoformat(first)
    # An integer, so that it compares with an integer of any size.
    return length // timedelta(minutes=1)


def _pairs_by_tag(entries):
    """Return the (start, end) pairs of the entries by each of their tags.

    The pairs of a tag are in the order of the entries.
    """
    pairs = collections.defaultdict(list)
    for entry in entries:
        for tag in entry["tags"]:
            pairs[tag].append((entry["start"], entry["end"]))
    return pairs


def _covered_minutes(pairs):
    """Return how many minutes the pairs, sorted by start, cover together."""
    return sum(_minutes_between(*pair) for pair in _join(pairs))


def _replaced(before, after):
    """Return what turns the dict after back into the dict before.

    That is, by each key whose value differs, the value before or None.
    """
    return {key: before.get(key)
            for key in before.keys() | after.keys()
            if before.get(key) != after.get(key)}


def _put_back(table, replaced):
    """Store each replaced value under its key, or delete the key if None."""
    for key, value in replaced.items():
        if value is None:
            del table[key]
        else:
            table[key] = value


def _entry_line(entry):
    """Return the line of a stored entry in the text of a calendar."""
    firmness = "tentative" if entry["tentative"] else "firm"
    return "|".join(
        ["entry", str(entry["id"]), entry["start"], entry["end"], firmness,
         ",".join(entry["tags"]),
         entry["title"].translate(str.maketrans(_ESCAPES))])


def _unescape(title):
    """Return the title that is written as the given text in an entry line."""
    # What is not an escape of to_text stays, so from_text sees a difference.
    return re.sub(r"\\.", lambda found: _UNESCAPES.get(found[0], found[0]),
                  title)


def _read_id(field):
    """Return the id written in a field."""
    return _clean_number(int(field), of="an id")


def _read_hours(calendar, rest):
    """Store the working hours of an hours line, given without its first word."""
    weekday, start, end = rest.split("|")
    calendar.set_hours(int(weekday), start, end)


def _read_entry(calendar, rest):
    """Store the entry of an entry line, given without its first word."""
    # The title comes last, as it can contain the separator.
    number, start, end, firmness, tags, title = rest.split("|", 5)
    entry_id = _read_id(number)
    # Any other word than the two is written back differently by to_text.
    calendar._entries[entry_id] = {**_clean_arguments(
        {"start": start, "end": end, "title": _unescape(title),
         "tags": tags.split(",") if tags else [],
         "tentative": firmness == "tentative"}), "id": entry_id}


_LINE_READERS = {"hours": _read_hours, "entry": _read_entry}


def _read_calendar(text):
    """Return a calendar with what the lines of the text say.

    Lines that to_text would write in another way or order are accepted here.
    """
    # The part after the last line feed is not a line.
    header, *lines = text.split("\n")[:-1]
    word, number = header.split("|")
    if word != "spans":
        raise BadText("the first line does not start with spans")
    calendar = Calendar()
    calendar._next_id = _read_id(number)
    for line in lines:
        kind, _, rest = line.partition("|")
        _LINE_READERS[kind](calendar, rest)
    if any(entry_id >= calendar._next_id for entry_id in calendar._entries):
        raise BadText("an id is not below the next id")
    # Reading is not a change that can be undone.
    calendar._history.clear()
    return calendar


def from_text(text):
    """Return a new calendar with the contents and next id that text holds.

    The text must be one that to_text of a calendar could return.
    """
    if not isinstance(text, str):
        raise BadText(f"not a text of a calendar: {_describe(text)}")
    text = _plain(text)
    try:
        calendar = _read_calendar(text)
        # Only the one way of writing that to_text uses is accepted.
        written = calendar.to_text()
    except (KeyError, ValueError, SpansError) as error:
        raise BadText("not a text of a calendar") from error
    if written != text:
        raise BadText("not written as to_text writes it")
    return calendar


def _needs_unlocked(method):
    """Make a method of Calendar raise Locked while the calendar is locked."""
    # Any arguments are taken, so that not even a wrong call gets past the lock.
    @functools.wraps(method)
    def guarded(self, /, *args, **kwargs):
        if self.locked():
            raise Locked("the calendar is locked")
        return method(self, *args, **kwargs)

    return guarded


def _changes_contents(method):
    """Mark a method of Calendar that is able to change the contents.

    It raises Locked while the calendar is locked, and what one call of it
    changes is one step for undo.
    """
    @functools.wraps(method)
    def recorded(self, /, *args, **kwargs):
        before = [dict(table) for table in self._contents()]
        steps_before = len(self._history)
        result = method(self, *args, **kwargs)
        # Steps of methods called by this one are part of its own step.
        del self._history[steps_before:]
        # One dict of replaced values for each dict of the contents.
        step = list(map(_replaced, before, self._contents()))
        if any(step):
            self._history.append(step)
        return result

    return _needs_unlocked(recorded)


class Calendar:
    """A set of entries, numbered from 1 in the order they were added."""

    def __init__(self):
        self._entries = {}  # by id
        self._hours = {}  # (start, end) by weekday, of days that have some
        self._next_id = 1
        self._history = []  # steps to undo, the latest one last
        self._locked = False

    def _contents(self):
        """Return the dicts that hold the contents."""
        return self._entries, self._hours

    def lock(self):
        """Forbid changes of the contents until unlock is called."""
        self._locked = True

    def unlock(self):
        """Allow changes of the contents again."""
        self._locked = False

    def locked(self):
        """Return True if the calendar is locked, else False."""
        return self._locked

    @_changes_contents
    def add(self, start, end, title="", tags=(), tentative=False):
        """Store an entry from start up to, not including, end; return its id."""
        fields = _clean_arguments(
            {"start": start, "end": end, "title": title, "tags": tags,
             "tentative": tentative})
        return self._store(fields)

    def _store(self, fields):
        """Store a new entry with these clean fields; return its id."""
        entry_id = self._next_id
        self._next_id += 1
        self._entries[entry_id] = {**fields, "id": entry_id}
        return entry_id

    @_changes_contents
    def repeat(self, id, days, count):
        """Copy an entry count times, each days later than the one before.

        Return the ids of the copies, in the order of time.
        """
        _check_id(id)
        given = _clean_arguments({"days": days, "count": count})
        entry = self._find(id)
        days, count = given["days"], given["count"]
        # The end of the last copy is the latest time of all of them.
        _check_last_date(entry["end"], days * count)
        # Not through add, which as a step of its own would copy all entries.
        return [self._store(_moved(entry, days * number))
                for number in range(1, count + 1)]

    @_changes_contents
    def change(self, id, start=None, end=None, title=None, tags=None,
               tentative=None):
        """Change the parts of an entry that are not None; return its copy."""
        _check_id(id)
        given = _given(start=start, end=end, title=title, tags=tags,
                       tentative=tentative)
        cleaned = _clean_arguments(given)
        changed = {**self._find(id), **cleaned}
        # A single new time must also fit the stored one.
        _check_order(changed["start"], changed["end"])
        self._entries[changed["id"]] = changed
        return _copy(changed)

    def _find(self, id):
        """Return the stored entry with this id."""
        _check_id(id)
        if id not in self._entries:
            # No id in the message: a huge int cannot be turned into text.
            raise NotFound("no entry with this id")
        return self._entries[id]

    def get(self, id):
        """Return a copy of the entry with this id."""
        return _copy(self._find(id))

    @_changes_contents
    def remove(self, id):
        """Delete the entry with this id and return it."""
        entry = self._find(id)
        del self._entries[entry["id"]]
        return _copy(entry)

    @_changes_contents
    def clear(self, start, end, tag=None):
        """Empty the time from start to end; return the ids of what it touched.

        Those are the ids of the entries that were removed, shortened or split,
        not the new ids of the parts split off. If a tag is given, only the
        entries that have it are touched.
        """
        given = _clean_arguments(
            {"start": start, "end": end, **_given(tag=tag)})
        start, end = given["start"], given["end"]
        touched = [entry for entry in self._select(given.get("tag"))
                   if entry["start"] < end and start < entry["end"]]
        # In the order of the ids, which is the order of the new ids.
        touched.sort(key=lambda entry: entry["id"])
        for entry in touched:
            self._cut(entry, start, end)
        return [entry["id"] for entry in touched]

    def _cut(self, entry, start, end):
        """Take the time from start to end out of an entry that overlaps it.

        The first part that is left keeps the id, a second one gets a new id.
        """
        parts = [{**entry, "start": first, "end": last} for first, last
                 in _outside(entry["start"], entry["end"], start, end)]
        if not parts:
            del self._entries[entry["id"]]
            return
        self._entries[entry["id"]] = parts[0]
        for part in parts[1:]:
            self._store(part)

    @_changes_contents
    def rename_tag(self, old, new):
        """Replace the tag old by new; return the ids of the entries with old.

        An entry that already has new as well just loses old.
        """
        given = _clean_arguments({"old": old, "new": new})
        old, new = given["old"], given["new"]
        ids = sorted(entry["id"] for entry in self._select(old))
        if not ids:
            raise NotFound(f"no entry with the tag {old!r}")
        for entry_id in ids:
            self._entries[entry_id] = _with_renamed_tag(
                self._entries[entry_id], old, new)
        return ids

    @_needs_unlocked
    def undo(self):
        """Take back the latest step; return False if there is none left."""
        if not self._history:
            return False
        for table, replaced in zip(self._contents(), self._history.pop()):
            _put_back(table, replaced)
        return True

    @_changes_contents
    def set_hours(self, weekday, start, end):
        """Set the working hours of a weekday, from 1 for Monday to 7."""
        weekday = _clean_weekday(weekday)
        start = _clean_clock(start, _OPENING_FORM)
        end = _clean_clock(end, _CLOSING_FORM)
        _check_order(start, end)
        self._hours[weekday] = (start, end)

    @_changes_contents
    def clear_hours(self, weekday):
        """Take the working hours of a weekday away, if it has any."""
        self._hours.pop(_clean_weekday(weekday), None)

    def hours(self):
        """Return the [weekday, start, end] of the working hours, in order."""
        return [[weekday, *times]
                for weekday, times in sorted(self._hours.items())]

    def tags(self):
        """Return the tags that the entries have, each once, in order."""
        return sorted(_pairs_by_tag(self._entries.values()))

    def entries(self, tag=None):
        """Return copies of the entries, sorted by start, end and id.

        If a tag is given, only those of the entries that have it.
        """
        return self._select(**_clean_arguments(_given(tag=tag)))

    def _select(self, tag=None):
        """Do the work of entries for a tag that is already clean."""
        found = [entry for entry in self._entries.values()
                 if tag is None or tag in entry["tags"]]
        return [_copy(entry) for entry in sorted(found, key=_sort_key)]

    def to_text(self):
        """Return the next id, working hours and entries as lines of text."""
        lines = [f"spans|{self._next_id}"]
        lines += ["|".join(["hours", str(weekday), start, end])
                  for weekday, start, end in self.hours()]
        lines += map(_entry_line, self._select())
        return "".join(f"{line}\n" for line in lines)

    def conflicts(self):
        """Return the [id, id] pairs of the entries that overlap, in order.

        Entries that only touch do not overlap. Tentative entries count.
        """
        ordered = sorted(self._entries.values(), key=_sort_key)
        return sorted(_overlapping_ids(ordered))

    def busy(self, start, end, tag=None, tentative=True):
        """Return the busy [start, end] pairs between start and end, in order.

        If a tag is given, only the entries that have it count. If tentative
        is False, tentative entries do not count.
        """
        given = _clean_arguments(
            {"start": start, "end": end, **_given(tag=tag),
             "tentative": tentative})
        counted = [(entry["start"], entry["end"])
                   for entry in self._select(given.get("tag"))
                   if given["tentative"] or not entry["tentative"]]
        return _join(_clip(counted, given["start"], given["end"]))

    def totals(self, start, end):
        """Return the minutes between start and end that each tag covers.

        By tag, without the tags that cover none. Tentative entries count.
        """
        given = _clean_arguments({"start": start, "end": end})
        start, end = given["start"], given["end"]
        minutes = {tag: _covered_minutes(_clip(pairs, start, end))
                   for tag, pairs in _pairs_by_tag(self._select()).items()}
        return {tag: number for tag, number in minutes.items() if number}

    def free(self, start, end, minutes=1, tentative=True):
        """Return the free [start, end] pairs between start and end, in order.

        Only those that last at least the given number of minutes. If there
        are working hours, only time inside them is free. If tentative is
        False, tentative entries take no time.
        """
        given = _clean_arguments(
            {"start": start, "end": end, "minutes": minutes,
             "tentative": tentative})
        start, end = given["start"], given["end"]
        busy = self.busy(start, end, tentative=given["tentative"])
        taken = busy + _closed(self._hours, start, end)
        return _stretches(taken, start, end, given["minutes"])


class Group:
    """Calendars under names, to find the time that they share."""

    def __init__(self):
        self._calendars = {}  # by name; the calendars themselves, not copies

    def put(self, name, calendar):
        """Store a calendar under a name, replacing one with the same name."""
        given = _clean_arguments({"name": name, "calendar": calendar})
        self._calendars[given["name"]] = given["calendar"]

    def drop(self, name):
        """Take the calendar with this name out of the group."""
        name = _clean_arguments({"name": name})["name"]
        if name not in self._calendars:
            raise NotFound(f"no calendar with the name {name!r}")
        del self._calendars[name]

    def names(self):
        """Return the names of the calendars, in order."""
        return sorted(self._calendars)

    def free(self, start, end, minutes=1):
        """Return the [start, end] pairs in which all calendars are free.

        Only those between start and end that last at least the given number of
        minutes, in order. In an empty group, all of the time is free.
        """
        given = _clean_arguments(
            {"start": start, "end": end, "minutes": minutes})
        start, end = given["start"], given["end"]
        # What is not free for one calendar is taken for the group.
        taken = [gap for calendar in self._calendars.values()
                 for gap in _gaps(calendar.free(start, end), start, end)]
        return _stretches(taken, start, end, given["minutes"])

    def available(self, start, end):
        """Return the names of the calendars free all the time, in order."""
        given = _clean_arguments({"start": start, "end": end})
        start, end = given["start"], given["end"]
        return [name for name in self.names()
                if self._calendars[name].free(start, end) == [[start, end]]]
