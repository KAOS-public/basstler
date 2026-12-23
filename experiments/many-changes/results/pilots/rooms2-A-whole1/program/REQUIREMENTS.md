# Requirements

All requirements so far, in force together. Where a later one changed an earlier
one, the text says so.

## General

- Python 3 standard library only, everything in memory. One JSON object per input
  line, one answer per line, written before the next line is read.
- `do` names the command. Accepted: `{"ok": true}` plus exactly the named fields.
  Refused: `{"ok": false, "error": "<code>"}`. A refused command changes nothing.
- Times are whole minutes from the beginning of day 0; a day has 1440 minutes.
- Every command has the fields it needs, names are text, names of persons are not
  empty, and `true` is never given for a number.
- When several errors apply, answer with the first in this order (also for later
  commands; later requirements say where a new error stands): `unknown_command`,
  `bad_value`, `unknown_room`, `unknown_booking`, `unknown_series`,
  `unknown_waiting`, `unknown_block`, `exists`, `past`, `too_small`,
  `outside_hours`, `blocked`, `over_quota`, `taken`, `nothing_free`.
- Whenever a command makes a room (also later ones), blanks around its name are
  dropped; a name then empty or longer than 12 characters is `bad_value`.
- Every command that only reads and whose answer has a list (also later ones) can
  carry `first` (whole, >= 1, else `bad_value`): the list then holds only its
  first so many entries, all else stays.
- A list of things that have a number (also later ones) begins with the highest
  number, unless its requirement names another order.
- Every list of rooms in any answer (also later ones): most seats first (changed
  by 18; was smallest first), equal seats by name.
- Every command whose name begins with `set_` (also later ones) answers `before`,
  the value valid until then.
- Where a command takes a `day` or `week`: whole, >= 0, else `bad_value`; if left
  out, the day or week of the present time (see 16). Week 0 is days 0-6.
- Every command that gives bookings a place and time (also later ones) also
  answers `minutes`: what the persons of these bookings then have booked
  altogether, over all rooms and times, each person counted once.
- No command (also later ones) may put a booking outside the opening hours, make
  or move one so that its person exceeds the quota, or book, move or block to a
  time that starts before now.

## 1. Rooms and bookings

- `add_room` {room, seats}: name in use is `exists`.
- `book` {room, start, end, person}: from `start` up to, not including, `end`.
  Answers `booking`, its number 1, 2, 3, ... (and `minutes`).
- `cancel` {booking}.
- `bookings` {room}: `bookings`, list of {booking, start, end, person, people},
  sorted by `start`.
- `start` >= 0 and `end` > `start`, whole, else `bad_value`. Missing room
  `unknown_room`; missing or cancelled booking `unknown_booking`. Bookings of one
  room may touch but not overlap (`taken`). Any other `do`: `unknown_command`.

## 2. Seats

- `add_room` has `seats`, whole >= 1. `book` can carry `people` (whole >= 1,
  default 1); more people than seats is `too_small`.
- `rooms`: `rooms`, list of {room, seats} for all rooms.

## 3. Opening hours

- A booking must lie within one day and within the opening hours, else
  `outside_hours`. Ending exactly at the end of its day is within the day.
- `set_hours` {open, close}: every day, minutes from the start of the day, whole,
  `open` >= 0, `open` < `close` <= 1440. Start: 0 and 1440.
  `before` is {open, close}.
- Existing bookings stay when hours change.

## 4. Moving

- `move` {booking, room, start, end}: new place and time; number, person and
  people stay. All rules for a new booking hold; its own old time is no obstacle.

## 5. Gaps

- `set_gap` {room, minutes}: gap between bookings of the room, whole >= 0, start
  0. A booking leaving less than the gap before or after another is `taken`.
  Existing bookings stay.

## 6. Free times

- `free` {room, day}: `free`, list of {start, end}: the longest stretches on that
  day in which any booking would be accepted, earliest first. All rules on when a
  booking is possible count (also later ones), except rules about people (seats
  and persons do not matter).

## 7. Messages

- `messages` {person}: `messages`, list of {kind, booking, room, start, end} sent
  to that person, oldest first; unknown person: empty.
- Whenever any command (also later ones) creates, moves or ends a booking, its
  person gets one message, kind `booked`, `moved` or `cancelled`, with the room
  and time the booking has afterwards (`cancelled`: had last). Several bookings in
  one command: in the order of booking numbers.

## 8. Series

- `book_series` {room, start, end, person, people?, every, times}: the same time
  `times` times, `every` that many days (both whole >= 1). Answers `series` (1, 2,
  ...), `bookings` (the booking numbers) and `minutes`. Made in order of time,
  each meeting all rules given those before; if one is refused, the whole command
  is refused with the error of the first refused one, and nothing is booked.
- `cancel_series` {series}: cancels all its bookings that still exist, answers
  `cancelled` (how many). No such series, or no booking left: `unknown_series`.

## 9. Quotas

- `set_quota` {person, minutes}: limit of booked minutes per week, whole >= 0, or
  `null` for none (start). Exceeding it: `over_quota`. Existing bookings stay.

## 10. Waiting

- `book` can carry `"wait": true`: if it would be refused with `taken`, it is
  accepted as a waiting request, answering only `waiting` (1, 2, ...). Other
  errors refuse as before.
- `waiting` {room}: `waiting`, list of {waiting, start, end, person, people}.
- `cancel_waiting` {waiting}: missing or ended is `unknown_waiting`.
- After every accepted command (also later ones) all waiting requests are tried
  once, in order of their numbers. Each that can be booked under all rules becomes
  a normal booking with the next booking number and ends as a request. The
  command's answer does not mention this.

## 11. Blocking

- `block` {room, start, end}: times as in 1, may span days. Answers `block` (1, 2,
  ...). Cancels every booking of the room overlapping it.
- `unblock` {block}: missing or ended is `unknown_block`.
- `blocks` {room}: `blocks`, list of {block, start, end} not ended.
- A booking overlapping a block of its room is `blocked`.

## 12. Removing rooms

- `remove_room` {room}: its bookings are cancelled, its waiting requests and
  blocks end. The name can be reused; the new room has nothing of the old one.

## 13. Swapping

- `swap` {first, second}: two bookings exchange rooms and times; number, person
  and people stay. All rules for a new booking hold for both new places; the two
  old places are no obstacle. Same booking twice: `bad_value`. (Here `first` is a
  booking number, not the list limit.)

## 14. Finding a time

- `find` {people, minutes, day} (both whole >= 1): earliest time on the day at
  which a room with enough seats can be booked that long; answers `room`, `start`.
  Several rooms: first in room order. None: `nothing_free`. Persons and quotas do
  not matter.

## 15. Joined rooms

- `join` {room, parts}: a room of other rooms with the wall opened. Seats are the
  sum of the parts', gap 0. At least two different parts, none itself joined,
  else `bad_value`.
- Rooms are in each other's way if they are the same, one is a part of the other,
  or they share a part. A booking or block in one counts for all in its way
  (`taken` / `blocked`), and a new block also cancels their overlapping bookings.
  Between bookings of two such rooms the larger gap applies. `bookings`,
  `waiting`, `blocks` list only what was booked for exactly that room.
- Removing a part also removes every joined room it belongs to, in the same way.

## 16. The clock

- `now` {time}: the present time, whole, not smaller than before. Start: 0.
- Nothing can be booked, moved or blocked to a time starting before now: `past`.
  A booking that started before now cannot be cancelled, moved or swapped
  (`past`). `cancel_series` and `block` leave such bookings, without counting
  them; a series with only such left is `unknown_series`. `remove_room` removes
  them without a message. A waiting request starting before now ends without a
  message.

## 17. Confirming

- `confirm` {booking}: confirms, also if already confirmed; started before now:
  `past`. No message.
- `set_confirm` {minutes}: whole >= 1, or `null` (start: none needed).
- While set, each `now` cancels all unconfirmed bookings starting less than that
  many minutes after the new time, but not those started before the new time.
- A booking given a new place or time by any command must be confirmed again.

## 18. Blocks and big rooms

- The gap a booking keeps from bookings it must also keep from blocks, else
  `blocked`. Existing bookings stay; `block` still cancels only overlapping ones.
- Lists of rooms: most seats first (see General).

## 19. Usage

- `usage` {week}: `rooms`, list of {room, minutes} for every room: minutes booked
  in that week. A booking of a joined room counts for it and each of its parts; a
  booking of a part does not count for the joined room.

## 20. Renaming persons

- `rename_person` {person, name}: new name in bookings, waiting requests,
  messages, quota. If the new name already belongs to someone, both become one:
  messages listed in the order sent; the new name's quota stays, and only if it
  has none does the old one's count. The old name is then unknown. No message.

## 21. Day plan

- `plan` {day}: `bookings`, all bookings of the day in all rooms, each {booking,
  room, start, end, person, people, confirmed}, sorted by start, equal starts in
  room order.

## Readings chosen where the text leaves room

- Whole numbers must be JSON integers (`60.0` is `bad_value`).
- Repeated names in `parts` count once, so `["a","a","b"]` joins `a` and `b`.
- The booking numbers answered by `book_series` are highest first (general rule
  for lists of numbered things).
- Only `add_room` and `join` strip names; other commands take names as given.
- A `move` to the same room and time sends `moved` but keeps the confirmation.
