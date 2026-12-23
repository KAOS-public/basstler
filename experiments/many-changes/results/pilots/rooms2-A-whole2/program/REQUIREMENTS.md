# Requirements in force

All of them stay in force unless a new requirement changes them. Add each new one
at the end, and note there what it changes above.

Already changed: section 18 changes the order of room lists given in section 2,
and lets gaps count towards blocks (against the last sentence of section 11).

## 1. Rooms and bookings
Build a program that books rooms. It is started with `python3 main.py`, reads one JSON object per line from standard input and writes one JSON object per line to standard output, the answer to that command, before it reads the next line. It keeps everything in memory and uses only the Python standard library.

The field `do` names the command. An accepted command answers `{"ok": true}` plus exactly the fields named here. A refused command answers `{"ok": false, "error": "<code>"}`. Times are whole minutes counted from the beginning of day 0; a day has 1440 minutes.

- `{"do": "add_room", "room": "blue"}` adds a room. A name in use is refused with `exists`.
- `{"do": "book", "room": "blue", "start": 540, "end": 600, "person": "ann"}` books a room from `start` up to, not including, `end`, and answers with `booking`, its number: 1, 2, 3, ...
- `{"do": "cancel", "booking": 1}` cancels a booking.
- `{"do": "bookings", "room": "blue"}` answers with `bookings`, the list of `{"booking": 1, "start": 540, "end": 600, "person": "ann"}` in that room, sorted by `start`.

Times must be whole numbers with `start` at least 0 and `end` greater than `start`, otherwise `bad_value`. A room that does not exist is `unknown_room`, a booking that does not exist or was cancelled `unknown_booking`. Two bookings in one room may touch but not overlap, otherwise `taken`. Any other `do` is `unknown_command`. You may assume that every command has the fields it needs, that names are text, those of persons not empty, and that JSON `true` is never given for a number.

Whenever a command makes a room, also a command added later, blanks around its name are dropped, and a name that is then empty or longer than 12 characters is `bad_value`.

Every command that only reads and whose answer has a list, also those added later, can carry `first`, a whole number of at least 1, otherwise `bad_value`: the list in the answer then holds only its first so many entries, and all else stays the same. A list of things that have a number, also those added later, begins with the highest number, unless its requirement names another order.

When several errors apply to one command, answer with the one that comes first in this order: `unknown_command`, `bad_value`, `unknown_room`, `unknown_booking`, `exists`, `taken`. This holds for every command, also for those added later; later requirements say where a new error stands in the order.

## 2. Seats
A room now has seats: `{"do": "add_room", "room": "blue", "seats": 8}`, a whole number of at least 1, otherwise `bad_value`. `book` can carry `people`, a whole number of at least 1, otherwise `bad_value`; without the field it is 1. More people than seats is refused with the new error `too_small`, directly after `exists`. The items that `bookings` lists now also have the field `people`.

- `{"do": "rooms"}` answers with `rooms`, the list of `{"room": "blue", "seats": 8}` for all rooms.

Every list of rooms in any answer, also in those added later, is sorted by seats, the smallest first, and rooms with equally many seats by name.

## 3. Opening hours
From now on a booking must lie within one day and within the opening hours, otherwise it is refused with the new error `outside_hours`, directly after `too_small`. A booking that ends exactly at the end of its day lies within that day.

- `{"do": "set_hours", "open": 480, "close": 1080}` sets the hours for every day, in minutes from the beginning of the day; whole numbers with `open` at least 0, `close` greater than `open` and at most 1440, otherwise `bad_value`. At the start they are 0 and 1440.

Every command whose name begins with `set_`, also those added later, answers with `before`, the value that was valid until then; here that is `{"open": 0, "close": 1440}`.

Wherever a command takes a `day`, or later a `week`, it is a whole number of at least 0, otherwise `bad_value`, and it can be left out: then it is the day, or week, of the present time. For now the present time is always 0.

Bookings that already exist stay when the hours change. But no command, also none added later, may put a booking to a time outside the hours.

## 4. Moving
- `{"do": "move", "booking": 1, "room": "red", "start": 600, "end": 660}` gives a booking a new place and time. It keeps its number, person and people. All rules for a new booking hold for the new place and time; the booking's own old time is no obstacle.

Every command that gives bookings a place and time, also those added later, answers with `minutes`, in addition to its other fields: how many minutes the persons of these bookings then have booked altogether, over all rooms and all times, each person counted once. This also holds for `book`.

A refused command changes nothing at all.

## 5. Gaps
- `{"do": "set_gap", "room": "blue", "minutes": 15}` asks for a gap between bookings in this room, for cleaning; a whole number of at least 0, otherwise `bad_value`; at the start 0.

From then on a booking that would leave less than the gap between itself and another booking of the room, before or after, is refused with `taken`. Existing bookings stay.

## 6. Free times
- `{"do": "free", "room": "blue", "day": 0}` answers with `free`, the list of `{"start": 480, "end": 540}` on that day: the longest possible stretches of time in which any booking would be accepted, earliest first.

All rules about when a booking is possible count here, also those added later, except rules about people. (Seats and persons do not matter for `free`.)

## 7. Messages
- `{"do": "messages", "person": "ann"}` answers with `messages`, the list of `{"kind": "booked", "booking": 1, "room": "blue", "start": 540, "end": 600}` sent to that person, oldest first. A person nobody heard of has an empty list.

Whenever any command, also one added later, creates, moves or ends a booking, its person gets one message, with the kind `booked`, `moved` or `cancelled` and the room and time that the booking has afterwards (for `cancelled`: had last). When one command affects several bookings, the messages are sent in the order of the booking numbers.

## 8. Series
- `{"do": "book_series", "room": "blue", "start": 540, "end": 600, "person": "ann", "people": 2, "every": 7, "times": 3}` books the same time several times, `every` that many days, and answers with `series`, its number (1, 2, 3, ...), and `bookings`, the list of the booking numbers in the order of time. `every` and `times` are whole numbers of at least 1, otherwise `bad_value`; `people` can be left out as in `book`.
- `{"do": "cancel_series", "series": 1}` cancels all bookings of the series that still exist and answers with `cancelled`, how many there were.

The bookings are made in the order of time, and each must meet all rules, given the ones before. When one is refused, the whole command is refused with the error of the first one that is refused, and nothing is booked. A series that does not exist, or has no booking left, is refused with the new error `unknown_series`, directly after `unknown_booking`.

## 9. Quotas
- `{"do": "set_quota", "person": "ann", "minutes": 300}` limits how many minutes a person can have booked in one week; a whole number of at least 0, otherwise `bad_value`, or `null` for no limit, as at the start. Week 0 is day 0 to 6, week 1 is day 7 to 13, and so on.

No command, also none added later, may create or move a booking so that its person has more minutes than that in the week of the booking: new error `over_quota`, directly before `taken`. Existing bookings stay when a quota changes.

## 10. Waiting
`book` can carry `"wait": true`. When such a booking would be refused with `taken`, it is instead accepted as a waiting request, and the answer is `{"ok": true, "waiting": 1}` with its number: 1, 2, 3, ... Every other error refuses it as before.

- `{"do": "waiting", "room": "blue"}` answers with `waiting`, the list of `{"waiting": 1, "start": 540, "end": 600, "person": "ann", "people": 1}` for that room.
- `{"do": "cancel_waiting", "waiting": 1}` ends a waiting request. One that does not exist or has ended is refused with the new error `unknown_waiting`, directly after `unknown_series`.

After every accepted command, whatever command it was, also one added later, all waiting requests are tried once, in the order of their numbers. Each that can now be booked under all rules becomes a normal booking with the next booking number and ends as a waiting request. The others keep waiting. The answer of the command does not mention this.

## 11. Blocking
- `{"do": "block", "room": "blue", "start": 600, "end": 720}` closes a room for some time, for repairs; the times follow the rule of requirement 1 and may span several days. It answers with `block`, its number: 1, 2, 3, ... Every booking in the room that overlaps this time is cancelled.
- `{"do": "unblock", "block": 1}` ends it. A block that does not exist or has ended is refused with the new error `unknown_block`, directly after `unknown_waiting`.
- `{"do": "blocks", "room": "blue"}` answers with `blocks`, the list of `{"block": 1, "start": 600, "end": 720}` for that room that have not ended.

No booking may overlap a block of its room: new error `blocked`, directly after `outside_hours`. Gaps do not matter towards a block.

## 12. Removing rooms
- `{"do": "remove_room", "room": "blue"}` removes a room. Its bookings are cancelled, its waiting requests and blocks end. The name can then be used again for a new room, which has nothing of the old one.

## 13. Swapping
- `{"do": "swap", "first": 1, "second": 2}` lets two bookings exchange their rooms and times. Each keeps its number, person and people. All rules for a new booking hold for both new places; the old places of the two are no obstacle. The same booking twice is `bad_value`.

## 14. Finding a time
- `{"do": "find", "people": 4, "minutes": 60, "day": 0}` looks for the earliest time on that day at which some room with enough seats can be booked for that long, and answers with `room` and `start`. When several rooms are possible at that time, it is the first in the order that lists of rooms have. `people` and `minutes` are whole numbers of at least 1, otherwise `bad_value`. When there is no such time, the new error is `nothing_free`, the very last in the order.

Persons and their quotas do not matter here.

## 15. Joined rooms
- `{"do": "join", "room": "hall", "parts": ["blue", "red"]}` adds a room that consists of other rooms with the wall between them opened. Its seats are the sum of the seats of its parts, its gap is 0. There must be at least two different parts, none of which is itself a joined room, otherwise `bad_value`.

From then on, whoever uses the joined room uses its parts, and the other way round: two rooms are in each other's way when they are the same, when one is a part of the other, or when they have a part in common. A booking or a block in one room counts for all rooms that are in its way: nothing overlapping can be booked there (`taken` or `blocked`), and a new block also cancels the overlapping bookings of those rooms. Between bookings of two different rooms that are in each other's way, the larger gap of the two rooms must be kept. `bookings`, `waiting` and `blocks` still list only what was booked for exactly that room.

Removing a part also removes every joined room it belongs to, in the same way.

## 16. The clock
- `{"do": "now", "time": 600}` tells the program the present time; a whole number not smaller than the one before, otherwise `bad_value`. At the start it is 0.

Nothing can be booked, moved or blocked to a time that starts before now, by any command, also none added later: new error `past`, directly before `too_small`. A booking that started before now can no longer be cancelled, moved or swapped, also `past`. `cancel_series` and `block` leave such bookings as they are, without counting them, and a series that has only such bookings left is `unknown_series`. `remove_room` removes them without a message. A waiting request whose start is before now ends without a message.

## 17. Confirming
- `{"do": "confirm", "booking": 1}` confirms a booking, also one that is confirmed already. One that started before now is refused with `past`. It sends no message.
- `{"do": "set_confirm", "minutes": 120}` asks people to confirm in time; a whole number of at least 1, otherwise `bad_value`, or `null`, as at the start, when no confirmation is needed.

While this is set, each `now` cancels all bookings that are not confirmed and start less than that many minutes after the new time, but not those that started before the new time. A booking that gets a new place or time by any command must be confirmed again.

## 18. Blocks and big rooms
Two rules change:
- The gap that a booking must keep from other bookings it must now also keep from blocks, otherwise it is refused with `blocked`. Existing bookings stay, and `block` still cancels only bookings that overlap the block.
- Every list of rooms now begins with the room that has the most seats; rooms with equally many seats are still sorted by name.

## 19. Usage
- `{"do": "usage", "week": 0}` answers with `rooms`, a list with `{"room": "blue", "minutes": 120}` for every room: how many minutes of that week it is booked. A booking of a joined room counts for that room and for each of its parts; a booking of a part does not count for the joined room.

## 20. Renaming persons
- `{"do": "rename_person", "person": "ann", "name": "anna"}` gives a person a new name everywhere: bookings, waiting requests, messages, quota. When the new name already belongs to someone, the two become one person: the messages of both are listed in the order in which they were sent, and the quota of the new name stays; only when it has none does the old one's quota count. The old name is then unknown. It sends no message.

## 21. Day plan
- `{"do": "plan", "day": 0}` answers with `bookings`, all bookings of that day in all rooms, each with `booking`, `room`, `start`, `end`, `person`, `people`, `confirmed` (true or false), sorted by start, and those with the same start in the order that lists of rooms have.

---

## Choices made where the requirements are silent
- "Whole number" means a JSON integer: `540.0` is `bad_value`.
- Only `"wait": true` makes a request wait; any other value counts as absent.
- Blanks around names are dropped only when a room is made, not when one is named.
- Repeated entries in `parts` count once.
- A `move` to the place and time the booking already has sends `moved` but
  keeps the confirmation, since it gets no new place or time.
- `swap` checks each booking against the other one in its new place, so a gap
  set since they were made can refuse it.

## Where things are
- `main.py` reads and writes lines; `booker/desk.py` lists all commands (and in
  `LISTS` those that accept `first`).
- `booker/commands/` holds the commands; `booker/errors.py` the error order.
- `booker/rules.py` decides where a booking may be; `booker/changes.py` is the
  only place that creates, moves or cancels bookings and sends the messages.
  (Silent removal of started bookings is in `commands/rooms.py`.)
- Tests: `python3 -m pytest`. `tests/test_code_shape.py` checks the code limits.
