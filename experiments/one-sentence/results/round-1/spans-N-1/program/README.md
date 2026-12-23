# spans

A calendar in one module, `spans.py`, used with `import spans`.
Run the tests with `python3 -m pytest`.

This file records every requirement in force. Keep it up to date with each new one.

## Requirements

- `spans.Calendar()` makes an empty calendar, independent of all others.
- A time is a string of exactly the form `YYYY-MM-DD HH:MM`, such as
  `"2024-05-02 09:30"`: a real date in the years 2000 to 2099 and a time from
  `00:00` to `23:59`. There are no time zones.
- `add(start, end, title="", tags=(), tentative=False)` stores an entry that lasts from `start` up to, but not
  including, `end`, and returns its id: 1 for the first entry of a calendar,
  then 2, and so on. Entries may overlap or be equal.
- `entries()` returns a list with one dict per entry,
  `{"id": 1, "start": "2024-05-02 09:30", "end": "2024-05-02 10:00",
  "title": "", "tags": [], "tentative": False}`,
  sorted by start, then end, then id.
- Anything that is not a time, also a non-string, raises `spans.BadTime`.
  If both are times but `start` is not before `end`, `spans.BadSpan` is raised.
- These and all later error classes are found in the module and are direct
  subclasses of `spans.SpansError`, itself a subclass of `Exception`.
- `busy(start, end, tag=None, tentative=True)` returns a list of `[start, end]` pairs of times, in order
  of time, telling when the calendar is busy between `start` and `end`. A
  minute is busy if at least one entry covers it, tentative or not (see
  *Tentative entries*). Entries that overlap or touch
  (one ends exactly when the other starts) are joined into one pair. Pairs that
  reach beyond `start` or `end` are cut there. If nothing is busy, the list is
  empty. `start` and `end` are checked and raise errors as in `add`.
- `free(start, end, minutes=1, tentative=True)` returns the stretches between `start` and `end`
  in which the calendar is not busy, as a list of `[start, end]` pairs of times,
  in order of time. Stretches are cut at `start` and `end`, are as long as
  possible, and are left out if they are shorter than `minutes` after cutting.
  `minutes` is an integer of at least 1. An empty calendar is free for the whole
  time from `start` to `end`; like any stretch, it is left out if it is shorter
  than `minutes`. `start` and `end` are checked and raise errors as in `add`.
  For one entry on 2024-05-02 from 09:00 to 10:00, asking from 08:45 to 12:00
  for 30 minutes gives only 10:00 to 12:00; asking for 15 gives 08:45 to 09:00
  as well, before it. Working hours limit what is free (see *Working hours*).
- `get(id)` returns the dict of one entry, just as `entries()` shows it.
  `remove(id)` deletes the entry and returns the dict it had.
- An id is an integer. If the calendar has no entry with this id, because it was
  never given or because the entry was removed, `spans.NotFound` is raised; this
  includes 0 and negative integers.
- The id of a removed entry is never given again: after adding two entries and
  removing entry 2, the next entry added gets id 3.
- An entry has a title: any string, kept exactly as given. It is `""` if `add`
  is not given one. `add` does not accept `None` as a title.
- `change(id, start=None, end=None, title=None, tags=None, tentative=None)`
  changes an existing entry,
  which keeps its id, and returns its new dict. An argument that is `None`
  leaves that part as it is. If only one of the two times is given, it must fit
  the other one that the entry already has, otherwise `spans.BadSpan` is raised.
  An unknown id raises `spans.NotFound`. For an entry from 09:00 to 10:00,
  giving only the start 10:00 of the same day raises `BadSpan`; giving the end
  11:00 as well works.

## Repeating

- `repeat(id, days, count)` copies an existing entry to later days. It makes
  `count` new entries: the first is `days` days after the original, the second
  twice as many days after it, and so on, at the same times of day. Everything
  except the id and the date is copied. The copies are ordinary entries, with no
  link to the original.
- It returns the list of the new ids, which are given in order of time.
- `days` and `count` are integers of at least 1. An unknown id raises
  `spans.NotFound`. If the start or end of any copy would be after the year 2099,
  `spans.BadTime` is raised.
- If entry 1 is the only one ever added, `repeat(1, 7, 3)` returns `[2, 3, 4]`,
  the same time in the next three weeks.

## Double bookings

- `conflicts()` returns every pair of entries of the calendar that overlap, that
  is, share at least one minute. Entries that only touch do not overlap.
- Each pair is a list of the two ids, the smaller one first, and each pair is
  listed once. Tentative entries are treated like all others here.
- If entry 1 lasts from 09:00 to 11:00, entry 2 from 10:00 to 12:00 and entry 3
  from 11:00 to 13:00, all on the same day, the result is `[[1, 2], [2, 3]]`.
  Without overlaps it is `[]`.

## Names and tags

The rule for names holds for everything the library calls a name, now or later.

- A name is a string. Spaces (U+0020) at both ends are removed. What remains
  must be 1 to 20 characters, only `A` to `Z`, `a` to `z`, `0` to `9` and `-`;
  otherwise `spans.BadName` is raised, also for a non-string. Capitals become
  small letters. The library stores, compares and returns only this cleaned
  form.
- A tag is a name. An entry has tags: `add` and `change` take an argument
  `tags`, a list or tuple of tags, in which repeated ones count once.
  Anything else raises `spans.BadValue`; this includes `None` for `add`. For
  `add` the default is `()`. For `change` the default `None` keeps the tags,
  and a given list or tuple replaces all old ones.
- An entry's dict has the key `"tags"`, a list. For example, the tags
  `[" Work", "work", "Home"]` give `["home", "work"]`.
- `entries(tag=None)` and `busy(start, end, tag=None, tentative=True)` look only at entries
  with that tag, if one is given. A tag nobody uses is no error. `free` looks
  at entries with any tags or none.

## Renaming a tag

- `tags()` on a calendar returns the list of all tags that its entries have, each
  once.
- `rename_tag(old, new)` replaces the tag `old` by `new` in all entries that have
  it, and returns the list of the ids of these entries. An entry that already has
  `new` as well simply loses `old`.
- `old` and `new` are tags and are checked as such (see *Names and tags*). If no
  entry has the tag `old`, `spans.NotFound` is raised, even if `new` is the same
  tag. Otherwise, if `old` and `new` are the same tag, the ids are returned and
  nothing changes.
- If entry 1 has the tags `job` and `work` and entry 2 has `job`,
  `rename_tag("job", "work")` returns `[1, 2]`, and then `tags()` returns
  `["work"]`.

## Tentative entries

- An entry can be tentative, that is, not certain yet. `add` and `change` take as
  their last argument `tentative`, which must be `True` or `False`; anything
  else raises `spans.BadValue`. For `add` the default is `False`, and `None` is
  not accepted. For `change` the default `None` keeps the present value.
- An entry's dict has the key `"tentative"`, `True` or `False`.
- `entries()` and `get()` show tentative entries like all others, and so do
  `busy` and `free` by default: a tentative entry blocks time.
- `busy` and `free` take as their last argument `tentative`, which must be
  `True` (the default) or `False`; anything else, also `None`, raises
  `spans.BadValue`. With `False`, tentative entries are ignored: the time one
  covers is free, unless an entry that is not tentative covers it (or it is
  outside the working hours, for `free`). With a single, tentative entry from
  09:00 to 10:00, `busy` over that day returns that hour, and with
  `tentative=False` it returns `[]`.

## Locking

- `lock()` locks a calendar and `unlock()` unlocks it. Both return `None` and
  always work, also when the calendar is already in that state. `locked()`
  returns `True` or `False`. A new calendar is unlocked.
- While a calendar is locked, every method, present or future, that is able to
  change its contents raises `spans.Locked`. This comes before every other
  check, whatever the arguments are, and also where the call would have changed
  nothing. Methods that only read work as usual. On a locked empty calendar,
  `remove("x")` raises `Locked`, and `entries()` returns `[]`.
- In the code, each method that is able to change the contents is marked
  `@_changes_contents`, which also makes each of its calls one step for `undo`.
  Only `undo` is marked `@_refused_when_locked` instead, as it is no step. The
  tests require every public method to be either marked or listed there as one
  that works on a locked calendar.

## Undo

- `undo()` takes back the latest change of a calendar and returns `True`.
  Calling it again takes back the change before that, and so on without limit.
  When nothing is left to take back, it returns `False`.
- One call of any method that changes a calendar's contents, now or later, is
  one step, however much it changes; `undo` takes back all of it. A call that
  raised, or that left the contents equal to what they were, is no step.
- `lock` and `unlock` are no steps, and `undo` never changes whether the
  calendar is locked. As `undo` changes contents, it raises `spans.Locked` on a
  locked calendar, also when nothing is left to take back.
- An undo cannot itself be undone.
- Entries that come back have their old ids. Ids that were given by an undone
  call are not given again: after one `add` and an `undo`, the next `add`
  returns 2.

## Working hours

- `set_hours(weekday, start, end)` sets the working hours of a weekday,
  replacing earlier ones, and returns `None`. `weekday` is an integer from 1
  (Monday) to 7 (Sunday). `start` and `end` are strings of exactly the form
  `HH:MM`, `00:00` to `23:59`; `end` may also be `24:00`. Any other `start` or
  `end`, also a non-string, raises `spans.BadTime`, and a start not before the
  end `spans.BadSpan`.
- `clear_hours(weekday)` takes the hours of that day away, if there are any, and
  returns `None`.
- `hours()` returns a list with one `[weekday, start, end]` per weekday that has
  hours, such as `[[1, "09:00", "17:00"]]`.
- Working hours are part of the calendar's contents.
- If at least one weekday has working hours, `free` counts only time inside
  working hours as free, and weekdays without hours have no free time.
  Stretches are cut to the hours before their length is compared with
  `minutes`. Free time that continues across midnight, up to `24:00` and on
  from `00:00`, stays one stretch. Without any working hours, `free` is not
  limited in this way. `busy` does not depend on working hours.

## Clearing

- `clear(start, end, tag=None)` empties the time between `start` and `end`. If a
  tag is given, only entries with that tag are touched. Tentative entries are
  included. Entries that only touch the stretch are left as they are.
- An entry completely inside is removed.
- An entry that reaches out on one side keeps its id and only the part outside.
- An entry that reaches out on both sides keeps its id for the part before
  `start`. The part after `end` becomes a new entry with a new id and the same
  title, tags and tentative value. If there are several, new ids are given in
  ascending order of the ids they were split from.
- It returns the list of the ids of all entries that were removed, shortened or
  split, without the new ids; `[]` if there were none.
- `start`, `end` and `tag` are checked and raise errors as in `busy`.
- If entry 1 lasts from 09:00 to 12:00, clearing 10:00 to 11:00 returns `[1]`;
  entry 1 now ends at 10:00, and entry 2 lasts from 11:00 to 12:00.

## Groups of calendars

- `spans.Group()` makes an empty group, which holds calendars under names (see
  *Names and tags*). Groups are independent of each other.
- `put(name, calendar)` stores a calendar, replacing one with the same name, and
  returns `None`. The group holds the calendar itself, not a copy, so later
  changes to it count. The same calendar may have several names. Anything but a
  `spans.Calendar` raises `spans.BadValue`.
- `drop(name)` takes a calendar out of the group and returns `None`. If the name
  is not there, `spans.NotFound` is raised.
- `names()` returns the list of names.
- `free(start, end, minutes=1)` returns, as `[start, end]` pairs, the longest
  possible stretches between `start` and `end` in which all calendars are free at
  once, without those shorter than `minutes`. A calendar is free when its own
  `free(start, end)` says so, so its tentative entries and working hours count.
  In an empty group, the whole time counts as free.
- `available(start, end)` returns the list of names of the calendars that are
  free during the whole time from `start` to `end`.
- `start`, `end` and `minutes` are checked and raise errors as in the `free` of a
  calendar.
- A group is not a calendar: it has no lock and no undo. Putting a calendar into
  a group and asking the group work also while that calendar is locked.

## Time spent per tag

- `totals(start, end)` returns a dict that says how many minutes between
  `start` and `end` are covered by each tag. The keys are the tags, the values
  are integers.
- Only the part of an entry between `start` and `end` counts. A minute covered
  by several entries with the same tag counts once for that tag. An entry with
  several tags counts for each of them.
- Tentative entries are included, entries without tags are not. Tags that would
  have 0 minutes are left out, so the dict may be empty. Working hours do not
  matter.
- `start` and `end` are checked and raise errors as in `busy`.
- If one entry from 09:00 to 10:00 has the tags `a` and `b`, and another from
  09:30 to 11:00 the tag `a`, the totals of that day are `{"a": 120, "b": 60}`.

## Saving as text

- `to_text()` on a calendar returns its contents as one string of lines, each
  ending in `\n`:

  ```
  spans|3
  hours|1|09:00|17:00
  entry|2|2024-05-02 09:00|2024-05-02 10:00|firm|home,work|Tea
  ```

- The first line holds the id that the next new entry would get. Then come the
  working hours, one line per weekday, ordered as in `hours()`, then the
  entries, ordered as in `entries()`. The fields of an entry are id, start, end,
  `firm` or `tentative`, the tags joined with commas (may be empty) and the
  title.
- In the title, a backslash is written as `\\`, a line feed as `\n` and a
  carriage return as `\r` (each two characters); all else, also `|`, stays.
- `spans.from_text(text)` returns a new calendar with these contents and this
  next id, unlocked and with nothing to undo. A string that `to_text()` of no
  calendar could return raises `spans.BadText`, for example one with an unknown
  line, an id not below the next id, or lines in another order. Anything but a
  string raises `spans.BadValue`.

## Errors

These rules hold for every call of the library, those of today and all that
come later.

- A call that raises an error changes nothing: everything is as it was before
  the call, and no id is used up.
- An argument of the wrong type or outside the allowed values raises
  `spans.BadValue`, unless another error is named for it (as `spans.BadTime`
  is for times). Where an integer is asked for, `True` and `False` are not
  integers, and neither is `2.0`.
- When several things are wrong, the first failing check in this order decides
  the error (only `spans.Locked` comes before all of them, see *Locking*):
  1. each argument by itself, in the order of the signature, even if the call
     writes keyword arguments in another order;
  2. the arguments compared with each other, such as `start` before `end`;
  3. the arguments compared with what is stored.

  So a call that is given an unknown id and, after it, a malformed time reports
  the malformed time.

## Lists and dicts

These rules too hold for every call of the library, those of today and all that
come later.

- Every list that is returned, also a list inside another result, has a fixed
  order:
  - entries: by start, then end, then id;
  - pairs of times: by start, then end;
  - ids and other numbers: ascending;
  - names and other strings: by the code points of their characters, as Python
    sorts strings;
  - lists of any other lists: compared item by item, as Python compares lists.
- Returned lists and dicts belong to the caller. Changing them never changes
  anything in the library.
- Changing a list after passing it as an argument has no effect on the library
  either. A call that takes a list keeps its own copy.
