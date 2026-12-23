# Room booking

Run with `python3 main.py`, test with `python3 -m pytest`.

| File | Holds |
| --- | --- |
| `main.py` | the start of the program |
| `protocol.py` | the read and answer loop, `first` |
| `commands.py` | one function per command and the command table |
| `booking.py` | what a booking holds, the list of waiting requests |
| `blocks.py` | the times for which rooms are closed |
| `numbered.py` | the numbering and ending shared by waiting requests and blocks |
| `rooms.py` | what a room is, which rooms are in each other's way |
| `store.py` | the rooms and bookings in memory, the rules for placing them |
| `messages.py` | the messages to persons about their bookings |
| `spans.py` | stretches of time and what is left free between them |
| `hours.py` | the length of a day and of a week, the opening hours |
| `fields.py` | checks on values, naming of new rooms |
| `errors.py` | the refusal and the order of error codes |

# Requirements in force

A later requirement changes these only where it says so. Keep this section up
to date, because whoever makes the next change sees only this folder.

## General

- Python 3 standard library only; everything is kept in memory.
- One JSON object per line on standard input, one JSON object per line on
  standard output, each answered before the next line is read.
- The field `do` names the command. An accepted command answers `{"ok": true}`
  plus exactly the fields named for it. A refused one answers
  `{"ok": false, "error": "<code>"}`.
- A refused command changes nothing at all.
- Times are whole minutes counted from the beginning of day 0; a day has 1440
  minutes.
- You may assume that every command has the fields it needs, that names are
  text, those of persons not empty, and that JSON `true` is never given for a
  number.

## Rules that also hold for commands added later

- Whenever a command makes a room, blanks around its name are dropped, and a
  name that is then empty or longer than 12 characters is `bad_value`.
- Whatever is kept for a room ends when the room is removed.
  `Store._remove_one_room` does this. Removing a part also removes, in the same
  way, every joined room it belongs to.
- Whatever is kept for a person follows a new name of theirs.
  `Store.rename_person` does this.
- Two rooms are in each other's way when they are the same, when one is a part
  of the other, or when they have a part in common (`Room.in_way_of`). Whoever
  uses a joined room uses its parts, and the other way round: a booking or a
  block in one room counts for all rooms in its way. `bookings`, `waiting` and
  `blocks` still list only what was booked for exactly that room.
- Every command that only reads and whose answer has a list can carry `first`,
  a whole number of at least 1, otherwise `bad_value`: the list then holds only
  its first so many entries, and all else stays the same.
- A list of things that have a number begins with the highest number, unless
  its requirement names another order.
- Every list of rooms in any answer is sorted by seats, the most first, and
  rooms with equally many seats by name (`sort_rooms` in `commands.py`). Its
  entries in `rooms` look like `{"room": "blue", "seats": 8}`, made by
  `describe_rooms`, unless its requirement names other fields (`usage`).
- Every command whose name begins with `set_` answers with `before`, the value
  that was valid until then.
- Wherever a command takes a `day` or a `week`, it is a whole number of at
  least 0, otherwise `bad_value`, and it can be left out: then it is the day, or
  week, of the present time (see `now`). `read_day` and `read_week` in
  `fields.py` read them.
- No command, also none added later, may book, move or block to a time that
  starts before the present time (`past`); a start equal to it is allowed.
  `Store._check_placement` and `Store.block` make this check, and
  `Store.free_stretches` counts it.
- A booking that started before the present time can no longer be cancelled,
  moved, swapped or confirmed (`past`); `Store._find_to_change` makes this
  check.
  `cancel_series` and `block` leave such bookings as they are, without counting
  them, and a series that has only such bookings left is `unknown_series`.
  `remove_room` removes them without a message.
- A booking that gets a new place or time by any command must be confirmed
  again; one that is "moved" to the place and time it has stays confirmed.
  `Store._keep` sees to this.
- A waiting request whose start is before the present time ends without a
  message (`Store.set_now`).
- No command may put a booking to a time that does not lie within one day and
  within the opening hours (`outside_hours`). `Store._check_placement` makes
  this check. Bookings that already exist stay when the hours change.
- No command may put a booking to a time that overlaps a block of its room
  or of a room in its way, or that would leave less than the gap between itself
  and such a block (`blocked`). `Store._check_placement` makes this check.
- `find` offers only times that `free` lists, in rooms with enough seats.
- `free` follows all rules about when a booking is possible, except rules about
  people (seats, persons and their quotas). A new such rule must count in
  `Store._check_placement` and in `Store.free_stretches` alike.
- No command may create or move a booking so that its person then has more
  minutes booked in the week of the booking than their quota (`over_quota`),
  counted over all rooms. Week 0 is day 0 to 6, week 1 is day 7 to 13, and so
  on. `Store._check_placement` makes this check too. Bookings that already exist
  stay when a quota changes.
- Every command that gives bookings a place and time answers with `minutes`, in
  addition to its other fields: how many minutes the persons of these bookings
  then have booked altogether, over all rooms and all times, each person counted
  once. `people` does not multiply the minutes. `count_minutes` in
  `commands.py` makes this field.
- Whenever any command creates, moves or ends a booking, its person gets one
  message (except when a booking that has started is removed), with the kind `booked`, `moved` or `cancelled` and the room and time
  that the booking has afterwards (for `cancelled`: had last). When one command
  affects several bookings, the messages are sent in the order of the booking
  numbers. `Store._keep` and `Store._end` note the changes, so change bookings
  only through them; `protocol.run` sends the messages after the command.
- After every accepted command, whatever it is, all waiting requests are tried
  once, in the order of their numbers. Each that can then be booked under all
  rules becomes a normal booking (of no series) with the next booking number and
  ends as a waiting request; the others keep waiting. The answer of the command
  does not mention this, also not in `minutes`. Its person gets the `booked`
  message. `protocol.run` does this for every command, through `Store.book`.
  A refused command does not try them.
- When several errors apply, answer the first in this order:
  `unknown_command`, `bad_value`, `unknown_room`, `unknown_booking`,
  `unknown_series`, `unknown_waiting`, `unknown_block`, `exists`, `past`,
  `too_small`,
  `outside_hours`, `blocked`, `over_quota`, `taken`, `nothing_free`. Later requirements say where a new
  error stands in this order.

## Commands

- `{"do": "now", "time": 600}` tells the program the present time: a whole
  number not smaller than the one before, otherwise `bad_value`. At the start it
  is 0. While `set_confirm` is set, each `now` (also one with the same time as
  before) cancels all bookings that are not confirmed and start less than that
  many minutes after the new time, but not those that started before the new
  time.
- `{"do": "set_confirm", "minutes": 120}` asks people to confirm in time: a
  whole number of at least 1, otherwise `bad_value`, or `null`, as at the start,
  when no confirmation is needed. It answers with `before`, the value until
  then, for example `null`. By itself it cancels nothing.
- `{"do": "confirm", "booking": 1}` confirms a booking, also one that is
  confirmed already, and also while no confirmation is needed. It sends no
  message.
- `{"do": "add_room", "room": "blue", "seats": 8}` adds a room with so many
  seats, a whole number of at least 1, otherwise `bad_value`. A name in use is
  `exists`.
- `{"do": "join", "room": "hall", "parts": ["blue", "red"]}` adds a room that
  consists of other rooms with the wall between them opened. Its seats are the
  sum of the seats of its parts, its gap is 0 (`set_gap` can change it). `parts`
  is a list of room names; a name given twice counts once. There must be at
  least two different parts, none of which is itself a joined room, otherwise
  `bad_value`. A part that does not exist is `unknown_room`, a name in use
  `exists`. Bookings and blocks that the parts already have stay and count for
  the joined room.
- `{"do": "remove_room", "room": "blue"}` removes a room. Its bookings are
  cancelled (with the `cancelled` message, also those of a series), its waiting
  requests and blocks end. The name can then be used again for a new room, which
  has nothing of the old one. Messages already sent stay, and numbers are not
  used again.
- `{"do": "rooms"}` answers with `rooms`, the list of all rooms.
- `{"do": "usage", "week": 0}` answers with `rooms`, a list with
  `{"room": "blue", "minutes": 120}` for every room: how many minutes of that
  week it is booked, also by bookings that have started. A booking of a joined
  room counts for that room and for each of its parts; a booking of a part does
  not count for the joined room. Waiting requests, blocks and gaps do not count.
  `week` follows the rule above, as does the order of the rooms.
- `{"do": "set_hours", "open": 480, "close": 1080}` sets the opening hours for
  every day, in minutes from the beginning of the day: whole numbers with `open`
  at least 0, `close` greater than `open` and at most 1440, otherwise
  `bad_value`. It answers with `before`, for example
  `{"open": 0, "close": 1440}`, which are also the hours at the start.
- `{"do": "set_gap", "room": "blue", "minutes": 15}` asks for a gap between
  bookings in this room, for cleaning: a whole number of at least 0, otherwise
  `bad_value`; every room starts with 0. It answers with `before`, the room's
  gap until then, for example `0`. From then on a booking that would leave less
  than the gap between itself and another booking of the room, before or after,
  is `taken`. Between bookings of two different rooms that are in each other's
  way, the larger gap of the two rooms must be kept. This also holds for `move`,
  where the booking's own old time is no obstacle. The same gap must be kept
  from blocks, before and after them (between a booking and a block of two
  different rooms in each other's way, the larger gap of the two rooms); a
  booking that would leave less is `blocked`. Existing bookings stay.
- `{"do": "set_quota", "person": "ann", "minutes": 300}` limits how many
  minutes a person can have booked in one week: a whole number of at least 0,
  otherwise `bad_value`, or `null` for no limit, as every person has at the
  start. It answers with `before`, the person's quota until then, for example
  `null`.
- `{"do": "rename_person", "person": "ann", "name": "anna"}` gives a person a
  new name everywhere: bookings (also those that have started), waiting
  requests, messages and quota. When the new name already belongs to someone,
  the two become one person: the messages of both are listed in the order in
  which they were sent, and the quota of the new name stays; only when it has
  none does the old one's quota count. The old name is then unknown. It sends
  no message, and bookings stay confirmed. A person nobody heard of, or the
  same name twice, is no error.
- `{"do": "book", "room": "blue", "start": 540, "end": 600, "person": "ann"}`
  books a room from `start` up to, not including, `end`, and answers with
  `booking`, its number: 1, 2, 3, ..., and `minutes`. It can carry `people`, a whole number of
  at least 1, otherwise `bad_value`; without the field it is 1. More people
  than the room has seats is `too_small`.
- `book` can carry `"wait": true`. When such a booking would be refused with
  `taken`, it is instead accepted as a waiting request, and the answer is only
  `{"ok": true, "waiting": 1}` with its number: 1, 2, 3, ... Every other error
  refuses it as before. A waiting request is no booking: it blocks no time,
  counts for no quota or `minutes` and sends no message. Any other `wait` than
  `true` is as if it were left out.
- `{"do": "waiting", "room": "blue"}` answers with `waiting`, the list of
  `{"waiting": 1, "start": 540, "end": 600, "person": "ann", "people": 1}` for
  that room, the highest number first.
- `{"do": "cancel_waiting", "waiting": 1}` ends a waiting request. One that does
  not exist or has ended (cancelled or booked) is `unknown_waiting`.
- `{"do": "move", "booking": 1, "room": "red", "start": 600, "end": 660}` gives
  a booking a new place and time and answers with `minutes`. It keeps its
  number, person and people. All rules for a new booking hold for the new place
  and time; the booking's own old time is no obstacle.
- `{"do": "swap", "first": 1, "second": 2}` lets two bookings exchange their
  rooms and times, and answers with `minutes`. Each keeps its number, person and
  people (and stays in its series). All rules for a new booking hold for both
  new places, each with the other booking in its new place (so a gap or quota
  set since can refuse it); the old places of the two are no obstacle. Of all
  errors of both places, the first in the order above is answered. Both get the
  `moved` message. The same booking twice is `bad_value`, also if there is no
  such booking.
- `{"do": "cancel", "booking": 1}` cancels a booking.
- `{"do": "book_series", "room": "blue", "start": 540, "end": 600, "person":
  "ann", "people": 2, "every": 7, "times": 3}` books the same time several
  times, `every` that many days, and answers with `series`, its number (1, 2, 3,
  ...), `bookings`, the list of the booking numbers in the order of time, and
  `minutes`. `every` and `times` are whole numbers of at least 1, otherwise
  `bad_value`; `people` can be left out as in `book`. The bookings are made in
  the order of time, and each must meet all rules, given the ones before. When
  one is refused, the whole command is refused with the error of the first one
  that is refused, and nothing is booked (no booking or series number is used
  up). Each booking is an ordinary one: it can be moved or cancelled alone, and
  a moved one stays in its series.
- `{"do": "cancel_series", "series": 1}` cancels all bookings of the series that
  still exist and answers with `cancelled`, how many there were. A series that
  does not exist, or has no booking left, is `unknown_series`.
- `{"do": "block", "room": "blue", "start": 600, "end": 720}` closes a room for
  some time, for repairs, and answers with `block`, its number: 1, 2, 3, ...
  `start` and `end` must be whole numbers as for a booking (`bad_value`), but a
  block may span several days and does not depend on the opening hours. Every
  booking in the room, or in a room in its way, that overlaps this time is
  cancelled (one that only touches it, or is closer to it than the gap, stays).
  Blocks may overlap each other.
- `{"do": "unblock", "block": 1}` ends a block. One that does not exist or has
  ended is `unknown_block`. Cancelled bookings do not come back.
- `{"do": "blocks", "room": "blue"}` answers with `blocks`, the list of
  `{"block": 1, "start": 600, "end": 720}` for that room that have not ended,
  the highest number first.
- `{"do": "bookings", "room": "blue"}` answers with `bookings`, the list of
  `{"booking": 1, "start": 540, "end": 600, "person": "ann", "people": 1}` in
  that room, sorted by `start`.
- `{"do": "plan", "day": 0}` answers with `bookings`, all bookings of that day
  in all rooms, also those that have started, each as
  `{"booking": 1, "room": "blue", "start": 540, "end": 600, "person": "ann",
  "people": 1, "confirmed": false}`, sorted by `start`, those with the same
  start in the order that lists of rooms have. `room` is the room that was
  booked: a booking of a joined room is listed once, not also for its parts.
  `confirmed` says whether the booking is confirmed, whether or not
  confirmation is needed. `day` follows the rule above.
- `{"do": "free", "room": "blue", "day": 0}` answers with `free`, the list of
  `{"start": 480, "end": 540}` on that day: the longest possible stretches of
  time in which any booking would be accepted, earliest first. Like all times,
  `start` and `end` count from the beginning of day 0. A day with no such
  stretch gives an empty list. Seats and persons do not matter.
- `{"do": "find", "people": 4, "minutes": 60, "day": 0}` looks for the earliest
  time on that day at which some room with enough seats can be booked for that
  long, and answers with `room` and `start`. When several rooms are possible at
  that time, it is the first in the order that lists of rooms have. `people` and
  `minutes` are whole numbers of at least 1, otherwise `bad_value`. When there
  is no such time, the error is `nothing_free`. Persons and their quotas do not
  matter.
- `{"do": "messages", "person": "ann"}` answers with `messages`, the list of
  `{"kind": "booked", "booking": 1, "room": "blue", "start": 540, "end": 600}`
  sent to that person, oldest first. A person nobody heard of has an empty list.

Times must be whole numbers with `start` at least 0 and `end` greater than
`start`, otherwise `bad_value`. A booking must lie within one day and within
the opening hours, otherwise `outside_hours`; one that ends exactly at the end
of its day lies within that day. A room that does not exist is `unknown_room`, a
booking that does not exist or was cancelled `unknown_booking`. Two bookings in
one room, or in two rooms that are in each other's way, must not overlap and
must leave the gap between them (with a gap of 0 they may touch), otherwise
`taken`. Any other `do` is
`unknown_command`.
