# Statements

The program books rooms. Commands so far: `add_room`, `join`, `remove_room`, `book`, `cancel`, `bookings`, `rooms`, `set_hours`, `move`, `set_gap`, `free`, `messages`, `book_series`, `cancel_series`, `set_quota`, `waiting`, `cancel_waiting`, `block`, `unblock`, `blocks`, `swap`, `find`, `now`, `confirm`, `set_confirm`, `usage`, `rename_person`, `plan`.

## Running and answering

### line protocol (standing)
`python3 main.py` reads one JSON object per line from standard input and writes, for each, one JSON object on one line to standard output before it reads the next line. The field `do` names the command. It ends when the input ends.
- add_room, join, remove_room, book, cancel, bookings, rooms, set_hours, move, set_gap, free, messages, book_series, cancel_series, set_quota, waiting, cancel_waiting, block, unblock, blocks, swap, find, now, confirm, set_confirm, usage, rename_person, plan: one answer line each

### answer shape (standing)
An accepted command answers `{"ok": true}` plus exactly the fields its statements name. A refused command answers exactly `{"ok": false, "error": "<code>"}`.
- add_room: `{"ok": true}`
- join: `{"ok": true}` (added with joined rooms)
- remove_room: `{"ok": true}`
- book: `ok`, `booking` and `minutes` (`minutes` was added with moving); when it is accepted as a waiting request, `ok` and `waiting` only (added with waiting)
- cancel: `{"ok": true}`
- bookings: `ok` and `bookings`
- rooms: `ok` and `rooms`
- set_hours: `ok` and `before`
- move: `ok` and `minutes`
- set_gap: `ok` and `before`
- set_quota: `ok` and `before`
- free: `ok` and `free`
- messages: `ok` and `messages`
- book_series: `ok`, `series`, `bookings` and `minutes`
- cancel_series: `ok` and `cancelled`
- waiting: `ok` and `waiting`
- cancel_waiting: `{"ok": true}`
- block: `ok` and `block`
- unblock: `{"ok": true}`
- blocks: `ok` and `blocks`
- swap: `ok` and `minutes`
- find: `ok`, `room` and `start`
- now: `{"ok": true}`
- confirm: `{"ok": true}`
- set_confirm: `ok` and `before`
- usage: `ok` and `rooms`
- rename_person: `{"ok": true}`
- plan: `ok` and `bookings`

### refused changes nothing (standing)
A refused command changes nothing.
- add_room: no room is added
- join: no joined room is added
- remove_room: the room stays with its bookings, waiting requests, blocks and gap, and no message is sent
- book: nothing is booked, no waiting request is made and no booking or waiting number is used up
- cancel: no booking is removed
- bookings: does not concern it, it only reads
- rooms: does not concern it, it only reads
- set_hours: the hours stay as they were
- move: the booking keeps its old room and time
- set_gap: the room keeps its gap
- set_quota: the person keeps their quota
- free: does not concern it, it only reads
- messages: does not concern it, it only reads (a refused command also sends no message)
- book_series: nothing is booked, no booking number and no series number is used up and no message is sent, also when earlier bookings of the series were fine
- cancel_series: no booking is removed
- waiting: does not concern it, it only reads
- cancel_waiting: the waiting request stays
- block: no block is made, no block number is used up, no booking is cancelled and no message is sent
- unblock: the block stays
- blocks: does not concern it, it only reads
- swap: both bookings keep their old rooms and times and no message is sent
- find: does not concern it, it only reads
- now: the present time stays, no waiting request ends and no booking is cancelled
- confirm: the booking stays unconfirmed
- set_confirm: the setting stays as it was
- usage: does not concern it, it only reads
- rename_person: does not concern it, it is never refused
- plan: does not concern it, it only reads

### memory only
Everything is kept in memory and is gone when the program ends. Only the Python standard library is used.

### given fields
It may be assumed that every command has the fields it needs, that names are text, those of persons (also the `name` of `rename_person`; added with renaming) not empty, and that JSON `true` is never given for a number.

## Errors

### error order (standing)
When several errors apply, the answer is the one first in this order: `unknown_command`, `bad_value`, `unknown_room`, `unknown_booking`, `unknown_series`, `unknown_waiting`, `unknown_block`, `exists`, `past`, `too_small`, `outside_hours`, `blocked`, `over_quota`, `taken`, `nothing_free`. A later requirement that adds an error says where it stands in this order. (`too_small` was added with seats, directly after `exists`; `outside_hours` was added with opening hours, directly after `too_small`; `unknown_series` was added with series, directly after `unknown_booking`; `over_quota` was added with quotas, directly before `taken`; `unknown_waiting` was added with waiting, directly after `unknown_series`; `unknown_block` was added with blocking, directly after `unknown_waiting`, and `blocked`, directly after `outside_hours`; `nothing_free` was added with finding a time, the very last; `past` was added with the clock, directly before `too_small`.)
- add_room: `bad_value` before `exists`
- join: `bad_value` (for the name, and for `parts`, also a part that is a joined room) before `unknown_room` (a part no room has) before `exists`
- remove_room: only `unknown_room`
- book: `bad_value` before `unknown_room` before `past` before `too_small` before `outside_hours` before `blocked` before `over_quota` before `taken`
- cancel: `unknown_booking` before `past`
- confirm: `unknown_booking` before `past`
- set_confirm: only `bad_value`
- bookings: `bad_value` (for `first`) before `unknown_room`
- rooms: only `bad_value` (for `first`)
- set_hours: only `bad_value`
- move: `bad_value` (for `start`, `end`) before `unknown_room` before `unknown_booking` before `past` before `too_small` before `outside_hours` before `blocked` before `over_quota` before `taken`
- set_gap: `bad_value` (for `minutes`) before `unknown_room`
- set_quota: only `bad_value` (for `minutes`)
- free: `bad_value` (for `day`, `first`) before `unknown_room`
- messages: only `bad_value` (for `first`)
- book_series: `bad_value` (for `start`, `end`, `people`, `every`, `times`) before `unknown_room`; then the error of the first booking in time that is refused (`past`, `too_small`, `outside_hours`, `blocked`, `over_quota`, `taken`, in this order for that booking; `over_quota` was added with quotas, `blocked` with blocking, `past` with the clock)
- cancel_series: only `unknown_series`
- waiting: `bad_value` (for `first`) before `unknown_room`
- cancel_waiting: only `unknown_waiting`
- block: `bad_value` (for `start`, `end`) before `unknown_room` before `past`
- unblock: only `unknown_block`
- blocks: `bad_value` (for `first`) before `unknown_room`
- swap: `bad_value` (the same booking twice) before `unknown_booking` before `past` before `too_small` before `outside_hours` before `blocked` before `over_quota` before `taken`; the order holds over both new places together: with `taken` for one and `too_small` for the other, the answer is `too_small`, whichever is `first`
- find: `bad_value` (for `people`, `minutes`, `day`) before `nothing_free`
- now: only `bad_value`
- usage: only `bad_value` (for `week`, `first`)
- rename_person: no error of its own: with all its fields it is always accepted
- plan: only `bad_value` (for `day`, `first`)

### unknown command
A `do` that is not one of the commands is `unknown_command`.

## Values

### time
A time is a whole number of minutes counted from the beginning of day 0. A day has 1440 minutes, so day n covers the minutes from n\*1440 up to, not including, (n+1)\*1440. There is no upper limit.

### whole number
A whole number is a JSON number without a fractional part; `540.0` counts as 540 and is answered as `540`. Text, `null`, `1.5` and infinite values are not whole numbers.

## Rooms

### new room names (standing)
Whenever a command makes a room, blanks (all white space) around the name are dropped; a name that is then empty or longer than 12 characters is `bad_value`. The shortened name is the room's name, and `exists` is judged on it. Names are otherwise compared exactly (case matters).
- add_room: applies
- join: applies to the new joined room; the names in `parts` are taken as given (see room lookup)
- remove_room: does not concern it, it makes no room; it takes the name as given (see room lookup)
- book: does not concern it, it makes no room
- cancel: does not concern it, it makes no room
- bookings: does not concern it, it makes no room
- rooms: does not concern it, it makes no room
- set_hours: does not concern it, it makes no room
- move: does not concern it, it makes no room
- set_gap: does not concern it, it makes no room
- set_quota: does not concern it, it makes no room
- free: does not concern it, it makes no room
- messages: does not concern it, it makes no room
- book_series: does not concern it, it makes no room
- cancel_series: does not concern it, it makes no room
- waiting: does not concern it, it makes no room
- cancel_waiting: does not concern it, it makes no room
- block: does not concern it, it makes no room
- unblock: does not concern it, it makes no room
- blocks: does not concern it, it makes no room
- swap: does not concern it, it makes no room
- find: does not concern it, it makes no room
- now: does not concern it, it makes no room
- confirm: does not concern it, it makes no room
- set_confirm: does not concern it, it makes no room
- usage: does not concern it, it makes no room
- rename_person: does not concern it, it makes no room
- plan: does not concern it, it makes no room

### room lookup
A command that names an existing room takes the name exactly as given, without dropping blanks. A name no room has is `unknown_room`.

### add room
`{"do": "add_room", "room": "blue", "seats": 8}` adds a room with that many seats. A name in use is `exists`. (`seats` was added when rooms got seats.)

### join
`{"do": "join", "room": "hall", "parts": ["blue", "red"]}` adds a joined room: rooms with the wall between them opened. It answers `{"ok": true}`. Its seats are the sum of the seats of its parts, its gap is 0 (`set_gap` can change it like any room's). `parts` must be a list with at least two different names (a repeated name counts once, also for the seats), none of them a joined room, otherwise `bad_value`; a name no room has is `unknown_room`. A joined room is a room like any other for every command (it is listed in `rooms`, can be booked, blocked, found and removed), except that it cannot be a part. A room can be a part of several joined rooms. Existing bookings, blocks and waiting requests of the parts stay as they are.

### remove room
`{"do": "remove_room", "room": "blue"}` removes the room and answers `{"ok": true}`. The name is taken as given (see room lookup); a name no room has, also one already removed, is `unknown_room`. Every joined room that has it as a part is removed with it, in the same way (added with joined rooms); removing a joined room leaves its parts. All bookings then in the removed rooms are cancelled, also those of a series, moved into it, or outside the opening hours; each counts as cancelled in every way (message, `unknown_booking`, minutes, quota), except that a booking that started before the present time is removed without a message (added with the clock). All waiting requests for the removed rooms end without being booked, and all their blocks end. Afterwards a command naming the room gets `unknown_room`, and it is not in `rooms`. All other rooms keep everything, also bookings that were moved out of the removed room and the other bookings of a series that had some in it; a series with no booking left is `unknown_series`. What belongs to no room stays: messages already sent (with the old room name), quotas, opening hours.

### nothing left of a removed room (standing)
`add_room` can use the name of a removed room again. That is a new room with nothing of the old one: its own seats, gap 0, no bookings, waiting requests or blocks. Whatever a command, also a later one, keeps for a room ends when the room is removed. Booking, series, waiting and block numbers used before are not used again.
- add_room: makes a room with nothing from an earlier one of that name
- join: makes a joined room with nothing from an earlier one of that name; what it keeps (its parts) ends with it and it ends with any of its parts
- remove_room: ends all that is kept for the room
- book: its booking or waiting request ends with the room
- cancel: keeps nothing for a room
- bookings: keeps nothing, it only reads
- rooms: keeps nothing, it only reads
- set_hours: keeps nothing for a room, the hours are for all rooms and stay
- move: the booking ends with the room it is in now, not one it was in before
- set_gap: the gap ends with the room
- set_quota: keeps nothing for a room, quotas are of persons and stay
- free: keeps nothing, it only reads
- messages: keeps nothing for a room; sent messages belong to persons and stay
- book_series: each of its bookings ends with the room it is in; the series number stays used
- cancel_series: keeps nothing for a room
- waiting: keeps nothing, it only reads
- cancel_waiting: keeps nothing for a room
- block: the block ends with the room
- unblock: keeps nothing for a room
- blocks: keeps nothing, it only reads
- swap: each booking ends with the room it is in now, not the one it was in before
- find: keeps nothing, it only reads
- now: keeps nothing for a room, the present time is for all rooms and stays
- confirm: the confirmation is kept with the booking and ends with it
- set_confirm: keeps nothing for a room, the setting is for all rooms and stays
- usage: keeps nothing, it only reads; the minutes of the cancelled bookings no longer count, also not for the parts of a removed joined room
- rename_person: keeps nothing for a room
- plan: keeps nothing, it only reads; the cancelled bookings of a removed room are not listed

### seats
`seats` of a room is a whole number of at least 1, otherwise `bad_value`.

### rooms list
`{"do": "rooms"}` answers `rooms`, all rooms, each as `{"room": "blue", "seats": 8}`, in the rooms order. With no room the list is empty.

### rooms order (standing)
Every list of rooms in any answer is sorted by seats, the most first, and rooms with equally many seats by name (compared character code by character code, so `Z` comes before `a`). (The smallest came first until big rooms were wanted first.)
- add_room: does not concern it, no list
- join: does not concern it, no list (the order of `parts` means nothing)
- remove_room: does not concern it, no list
- book: does not concern it, no list
- cancel: does not concern it, no list
- bookings: does not concern it, it lists bookings, not rooms
- rooms: sorts `rooms` so
- set_hours: does not concern it, no list
- move: does not concern it, no list
- set_gap: does not concern it, no list
- set_quota: does not concern it, no list
- free: does not concern it, it lists times, not rooms
- messages: does not concern it, it lists messages, not rooms
- book_series: does not concern it, it lists booking numbers, not rooms
- cancel_series: does not concern it, no list
- waiting: does not concern it, it lists waiting requests, not rooms
- cancel_waiting: does not concern it, no list
- block: does not concern it, no list
- unblock: does not concern it, no list
- blocks: does not concern it, it lists blocks, not rooms
- swap: does not concern it, no list
- find: lists no rooms, but of several rooms possible at the same time it answers the first in this order
- now: does not concern it, no list
- confirm: does not concern it, no list
- set_confirm: does not concern it, no list
- usage: sorts `rooms` so
- rename_person: does not concern it, no list
- plan: lists bookings, not rooms; those with the same `start` come in this order of their rooms

## Bookings

### book
`{"do": "book", "room": "blue", "start": 540, "end": 600, "person": "ann"}` books the room for the person from `start` up to, not including, `end`, and answers `booking`, the booking's number. The booking lies within one day and within the opening hours (see opening hours). (It could span several days until opening hours were added, which require one day.)

### booking times
For `book`, `move`, `book_series` and `block` (added with blocking), `start` and `end` must be whole numbers with `start` at least 0 and `end` greater than `start`, otherwise `bad_value`.

### booking numbers
Accepted bookings are numbered 1, 2, 3, ... in the order made, one count for all rooms. A number is never used again, also after a cancel. The bookings of a series are numbered in the order of time.

### no overlap
Two bookings in one room may not overlap, and a booking being placed must keep the room's gap (see gap between bookings), otherwise `taken` (a `book` with `wait` then waits instead, see wait for a taken time; added with waiting). With a gap of 0 they may touch (one ends where the other starts). (Touching was always allowed until rooms got gaps.) (Since joined rooms) this holds also between bookings of different rooms that are in each other's way. A booking being moved does not count against itself (see move), and two bookings being swapped do not count at their old places (see swap; added with swapping). Bookings in rooms that are not in each other's way do not affect each other. (All different rooms were so until rooms could be joined.)

### cancel
`{"do": "cancel", "booking": 1}` cancels the booking; its time is free again. A number no booking has, a cancelled one, or a value that is no booking number at all is `unknown_booking`.

### move
`{"do": "move", "booking": 1, "room": "red", "start": 600, "end": 660}` gives the booking a new place and time: that room, from `start` up to, not including, `end`. The room may be the one it is in or another. The booking keeps its number, person and people (a `people` or `person` field is ignored), and no booking number is used up. A `booking` that names no booking (as for cancel) is `unknown_booking`. Afterwards the old time is free and the booking is listed in the new room only.

### new booking rules hold for move
All rules for a new booking, also those added later, hold for the new place and time of a moved booking (booking times, one day and opening hours, `too_small`, blocks, quota, no overlap, gap). The booking's own old time is no obstacle (nor do its old minutes count for the quota), so the new time may overlap it, lie closer to it than the gap, or be the same. (Staying the same is still refused when another rule forbids that time now: the opening hours or, since rooms got gaps, a neighbour or, since gaps to blocks, a block closer than the gap or, since quotas were added, a quota the person is over.) A booking now outside the opening hours can be moved to a time within them, unless it has started (see started bookings are fixed; added with the clock).

### booked minutes (standing)
Every command that gives bookings a place and time answers, in addition to its other fields, `minutes`: take the persons of the bookings it has just placed, each person once, and add up the length (`end` - `start`) of all bookings of these persons that exist after the command, in all rooms and at all times, also those outside the present opening hours, not those cancelled. Bookings made from waiting requests after the command (see waiting requests are tried) are not counted in its answer, and waiting requests never count (added with waiting). `people` does not multiply the minutes. Persons are compared exactly. It is one number, also when several bookings or persons are concerned.
- add_room: does not concern it, it places no booking
- join: does not concern it, it places no booking
- remove_room: does not concern it, it places no booking (the bookings it cancels no longer count)
- book: answers `minutes` for the person of the new booking; a waiting request is no booking, so then it answers no `minutes`
- cancel: does not concern it, it only removes a booking
- bookings: does not concern it, it only reads
- rooms: does not concern it, it only reads
- set_hours: does not concern it, it moves no booking
- move: answers `minutes` for the person of the moved booking
- set_gap: does not concern it, it places no booking (its field `minutes` is the gap, and it answers no `minutes`)
- set_quota: does not concern it, it places no booking (its field `minutes` is the quota, and it answers no `minutes`)
- free: does not concern it, it only reads
- messages: does not concern it, it only reads
- book_series: answers `minutes` for the person of the series, over all their bookings, the new ones included
- cancel_series: does not concern it, it only removes bookings
- waiting: does not concern it, it only reads
- cancel_waiting: does not concern it, it places no booking
- block: does not concern it, it places no booking (the bookings it cancels no longer count)
- unblock: does not concern it, it places no booking
- blocks: does not concern it, it only reads
- swap: answers `minutes` for the persons of the two bookings, each person once (one number)
- find: does not concern it, it only reads (its field `minutes` in the command is the length wanted)
- now: does not concern it, it places no booking (the bookings it cancels no longer count)
- confirm: does not concern it, it places no booking
- set_confirm: does not concern it, it places no booking (its field `minutes` is the time to confirm, and it answers no `minutes`)
- usage: does not concern it, it only reads (its field `minutes` is that of one room in one week, see usage)
- rename_person: does not concern it, it places no booking (and answers no `minutes`, also when two persons become one)
- plan: does not concern it, it only reads

### bookings list
`{"do": "bookings", "room": "blue"}` answers `bookings`, the room's bookings that are not cancelled, each as `{"booking": 1, "start": 540, "end": 600, "person": "ann", "people": 1}` (`people` was added with seats), sorted by `start`, lowest first.

### people
`book` and `book_series` can carry `people`, a whole number of at least 1, otherwise `bad_value` (also when it is `null`); without the field it is 1. (`book_series` was added with series.)

### too small
A booking with more `people` than the room has seats is refused with `too_small`; as many people as seats is accepted.

### day plan
`{"do": "plan", "day": 0}` answers `bookings`, all bookings of that day, of all rooms (joined rooms included), that are not cancelled, each as `{"booking": 1, "room": "blue", "start": 540, "end": 600, "person": "ann", "people": 1, "confirmed": false}`. The day of a booking is the day of its `start` (see time). `day` is as in day and week fields. Waiting requests and blocks are not listed.

### day plan order
The list of `plan` is sorted by `start`, lowest first, and bookings with the same `start` by their rooms in the rooms order.

### day plan confirmed
`confirmed` in `plan` is JSON `true` or `false`: whether the booking is confirmed now (see confirm, and confirm again after a new place or time), also while no confirmation is needed.

## Swapping

### swap
`{"do": "swap", "first": 1, "second": 2}` lets two bookings exchange their rooms and times: `first` gets the room, `start` and `end` that `second` had, and `second` those of `first`. Each keeps its number, person, people and series; no booking number is used up. It answers `minutes` (see booked minutes). The bookings may be of the same or different persons and rooms.

### swap arguments
When `first` and `second` are numbers of equal value (`1` and `1.0` are equal), it is `bad_value`, also when no booking has that number. Otherwise each must name a booking as for cancel, else `unknown_booking`.

### new booking rules hold for swap
All rules for a new booking, also those added later, hold for both new places, each with the person and people of the booking that gets it (`too_small`, one day and opening hours, blocks, quota, no overlap, gap). They are judged on the state after the exchange: the two old places are no obstacle and their old minutes do not count, but each new booking counts against the other (gap, and quota when the person is the same). So two bookings in one room that are closer than a gap raised later cannot be swapped. When one new place is refused, neither booking changes.

## Series

### book series
`{"do": "book_series", "room": "blue", "start": 540, "end": 600, "person": "ann", "people": 2, "every": 7, "times": 3}` books the same time `times` times, `every` days apart: the k-th booking (k = 0, 1, ..., `times` - 1) is from `start` + k\*`every`\*1440 to `end` + k\*`every`\*1440, in that room, for that person and `people`. It answers `series`, the series' number, and `bookings`, the booking numbers in the order of time (and `minutes`, see booked minutes). `every` and `times` are whole numbers of at least 1, otherwise `bad_value`. `start`, `end` and `people` are as for `book` (`people` can be left out, then 1).

### series all or nothing
The bookings of a series are made in the order of time, and each must meet all rules for a new booking, also those added later, given the bookings that exist and those of the series made before it. When one is refused, the whole command is refused with the error of the first refused one, and nothing is booked.

### series numbers
Accepted series are numbered 1, 2, 3, ... in the order made, one count for all rooms, separate from booking numbers. A number is never used again, also after all its bookings are gone.

### series membership
A booking of a series is a booking like any other: it is listed, can be moved and cancelled alone and gets messages. It belongs to its series as long as it exists, also after a move to another time or room. A booking made with `book` belongs to none.

### cancel series
`{"do": "cancel_series", "series": 1}` cancels all bookings of the series that still exist and did not start before the present time, also moved ones and those outside the present opening hours, and answers `cancelled`, how many it cancelled. Bookings that started before the present time stay and are not counted (added with the clock). A series that does not exist or has no booking left that did not start before the present time, and any value that is no series number (also `null`), is `unknown_series`.

## Days and opening hours

### opening hours
There is one pair of opening hours, `open` and `close`, in minutes from the beginning of a day, the same for every day and every room. At the start they are 0 and 1440.

### set hours
`{"do": "set_hours", "open": 480, "close": 1080}` sets the opening hours for every day. Both are whole numbers with `open` at least 0, `close` greater than `open` and at most 1440, otherwise `bad_value`.

### booking within hours
A booking from `start` to `end` is allowed only if it lies within one day and within the opening hours: with d = the day of `start` (`start` divided by 1440, rounded down), `start` >= d\*1440 + `open` and `end` <= d\*1440 + `close`. So a booking that ends exactly at the end of its day, (d+1)\*1440, lies within that day. Otherwise it is refused with `outside_hours`.

### never put outside hours (standing)
No command may put a booking to a time that is outside the opening hours valid then or that does not lie within one day (see booking within hours). This holds for making a booking and for any other way of giving a booking a time; such a command is refused with `outside_hours`.
- add_room: does not concern it, it puts no booking to a time
- join: does not concern it, it puts no booking to a time
- remove_room: does not concern it, it puts no booking to a time
- book: refuses such a time with `outside_hours`
- cancel: does not concern it, it only removes a booking
- bookings: does not concern it, it only reads
- rooms: does not concern it, it only reads
- set_hours: does not concern it, it moves no booking (see bookings stay)
- move: refuses such a new time with `outside_hours`
- set_gap: does not concern it, it moves no booking
- set_quota: does not concern it, it moves no booking
- free: puts no booking to a time; the stretches it answers lie within the opening hours of the day
- messages: does not concern it, it only reads; messages keep their times when the hours change
- book_series: refuses the whole series with `outside_hours` when a booking would be at such a time
- cancel_series: does not concern it, it only removes bookings
- waiting: does not concern it, it only reads; a waiting request now outside the hours is still listed
- cancel_waiting: does not concern it, it puts no booking to a time
- block: puts no booking to a time; the block itself need not lie within the hours or one day
- unblock: does not concern it, it puts no booking to a time
- blocks: does not concern it, it only reads; blocks outside the hours are listed
- swap: refuses with `outside_hours` when either new time is such a time
- find: puts no booking to a time; the time it answers lies within the opening hours of the day
- now: does not concern it, it puts no booking to a time
- confirm: does not concern it, it puts no booking to a time
- set_confirm: does not concern it, it puts no booking to a time
- usage: does not concern it, it only reads; bookings now outside the hours count
- rename_person: does not concern it, it puts no booking to a time
- plan: does not concern it, it only reads; bookings now outside the hours are listed

### bookings stay
Bookings that already exist stay, unchanged, when the opening hours change, also those now outside them. They are listed, can be cancelled and still block their time (`taken`) as before. (A booking that has started cannot be cancelled, see started bookings are fixed; added with the clock.)

## Gaps

### set gap
`{"do": "set_gap", "room": "blue", "minutes": 15}` sets the gap of that room: the minutes wanted between two of its bookings, for cleaning. `minutes` is a whole number of at least 0, otherwise `bad_value`. A booking keeps the gap also from blocks (see never over a block; added with gaps to blocks). Each room has its own gap (for rooms in each other's way see gap between bookings); at the start, also for every new room, it is 0. The gap may be raised or lowered, to any size, whatever bookings exist. The rooms list does not show it.

### gap between bookings (standing)
No command may give a booking a place and time that leaves less than the room's gap, valid then, between it and another booking of that room, before or after it; such a command is refused with `taken`. Exactly the gap is enough: with `other` an existing booking, the new one needs `start` >= `other.end` + gap or `end` + gap <= `other.start`. Since joined rooms, `other` is a booking of any room in the way of the new booking's room, and the gap is the larger of the gaps of the two rooms (for the same room, its gap). Times are counted through, so the gap also holds across the end of a day. Cancelled bookings and, for a moved booking, its own old time do not count; for swapped bookings neither old place counts (added with swapping). The same gap is kept to blocks, but there the refusal is `blocked` (see never over a block; added with gaps to blocks). No gap is wanted to the opening or closing hour.
- add_room: does not concern it, it places no booking (the new room's gap is 0)
- join: does not concern it, it places no booking (the joined room's gap is 0)
- remove_room: does not concern it, it places no booking; the room's gap ends with the room
- book: refuses with `taken`; with `"wait": true` it makes a waiting request instead (added with waiting)
- cancel: does not concern it, it only removes a booking
- bookings: does not concern it, it only reads
- rooms: does not concern it, it only reads
- set_hours: does not concern it, it moves no booking
- move: refuses with `taken`, judged by the gap of the new room
- set_gap: does not concern it, it moves no booking; existing bookings stay, also those closer than the new gap to a booking or block
- set_quota: does not concern it, it moves no booking
- free: places no booking; its stretches leave out every booking's time and the gap before and after it
- messages: does not concern it, it only reads
- book_series: refuses the whole series with `taken`, also when the gap is missing only between two bookings of the series (a gap may be longer than a day)
- cancel_series: does not concern it, it only removes bookings
- waiting: does not concern it, it only reads
- cancel_waiting: does not concern it, it places no booking
- block: places no booking; later placings keep the gap to the new block, but an existing booking that only comes within the gap of the block's time is not cancelled (no gap was kept to a block until gaps to blocks)
- unblock: does not concern it, it places no booking
- blocks: does not concern it, it only reads
- swap: refuses with `taken`, judged by the gap of each new room, also when the gap is missing between the two new places
- find: places no booking; the time it answers keeps the gap to every booking and block
- now: does not concern it, it places no booking
- confirm: does not concern it, it places no booking
- set_confirm: does not concern it, it places no booking
- usage: does not concern it, it only reads; gaps are not counted as booked
- rename_person: does not concern it, it places no booking
- plan: does not concern it, it only reads

### gap keeps existing bookings
Bookings that already exist stay, unchanged, when a gap changes, also those now closer than the gap to another booking or to a block (also a block made later). They are listed and can be cancelled as before, and the gap holds between each of them, and each block, and any booking placed later. (A booking that has started cannot be cancelled, see started bookings are fixed; added with the clock.)

### set answers before (standing)
Every command whose name begins with `set_` answers `before`, the value that was valid until then.
- add_room: does not concern it, not a `set_` command
- join: does not concern it, not a `set_` command
- remove_room: does not concern it, not a `set_` command
- book: does not concern it, not a `set_` command
- cancel: does not concern it, not a `set_` command
- bookings: does not concern it, not a `set_` command
- rooms: does not concern it, not a `set_` command
- set_hours: `before` is `{"open": ..., "close": ...}`, the hours until then; on the first call `{"open": 0, "close": 1440}`
- move: does not concern it, not a `set_` command
- set_gap: `before` is the room's gap until then, a number of minutes; on the first call for a room 0
- set_quota: `before` is the person's quota until then, a number of minutes or `null` for no limit; on the first call for a person `null`
- free: does not concern it, not a `set_` command
- messages: does not concern it, not a `set_` command
- book_series: does not concern it, not a `set_` command
- cancel_series: does not concern it, not a `set_` command
- waiting: does not concern it, not a `set_` command
- cancel_waiting: does not concern it, not a `set_` command
- block: does not concern it, not a `set_` command
- unblock: does not concern it, not a `set_` command
- blocks: does not concern it, not a `set_` command
- swap: does not concern it, not a `set_` command
- find: does not concern it, not a `set_` command
- now: does not concern it, not a `set_` command
- confirm: does not concern it, not a `set_` command
- set_confirm: `before` is the minutes set until then, a number or `null`; on the first call `null`
- usage: does not concern it, not a `set_` command
- rename_person: does not concern it, not a `set_` command
- plan: does not concern it, not a `set_` command

### present time
`{"do": "now", "time": 600}` tells the program the present time and answers `{"ok": true}`. `time` is a whole number not smaller than the present time until then (the same is accepted), otherwise `bad_value`. At the start it is 0. It changes only by this command, which also cancels unconfirmed bookings (see cancelled when not confirmed; added with confirming). The present day is the day of the present time and the present week the week of that day. (The present time was always 0 until the clock was added.)

### never into the past (standing)
No command may book, move or block to a time that starts before the present time; such a command is refused with `past`. A time that starts exactly at the present time is allowed.
- add_room: does not concern it, it puts nothing to a time
- join: does not concern it, it puts nothing to a time
- remove_room: does not concern it, it puts nothing to a time
- book: refuses such a `start` with `past`, also with `"wait": true`
- cancel: does not concern it, it puts nothing to a time
- bookings: does not concern it, it only reads; past bookings are listed
- rooms: does not concern it, it only reads
- set_hours: does not concern it, it puts nothing to a time
- move: refuses such a new `start` with `past`
- set_gap: does not concern it, it puts nothing to a time
- set_quota: does not concern it, it puts nothing to a time
- free: its stretches begin no earlier than the present time; a day that is over has none
- messages: does not concern it, it only reads
- book_series: refuses the whole series with `past` when its first booking starts in the past
- cancel_series: does not concern it, it puts nothing to a time
- waiting: does not concern it, it only reads
- cancel_waiting: does not concern it, it puts nothing to a time
- block: refuses such a `start` with `past`
- unblock: does not concern it, it puts nothing to a time; past blocks can be ended
- blocks: does not concern it, it only reads; past blocks are listed
- swap: each new place is the other booking's old one, so it is in the past only when that booking has started, which is refused with `past`
- find: answers no `start` before the present time; on a day that is over it is `nothing_free`
- now: does not concern it, it only sets the present time
- confirm: does not concern it, it puts nothing to a time (a started booking is refused, see started bookings are fixed)
- set_confirm: does not concern it, it puts nothing to a time
- usage: does not concern it, it only reads; past weeks can be asked
- rename_person: does not concern it, it puts nothing to a time
- plan: does not concern it, it only reads; past days can be asked and past bookings are listed

### started bookings are fixed (standing)
A booking that started before the present time (`start` < present time; one that starts exactly now has not) can no longer be cancelled, moved, swapped or confirmed. (Confirming was added to this list with confirming.) A command that names it for that is refused with `past`; a command that cancels several bookings leaves it as it is and does not count it. Only `remove_room` removes it, without a message. Otherwise it stays a booking like any other: it is listed, blocks its time and gap, and counts for quotas and `minutes`.
- add_room: does not concern it, it changes no booking
- join: does not concern it, it changes no booking
- remove_room: removes it, without a message
- book: does not concern it, it changes no existing booking
- cancel: refuses with `past`
- bookings: does not concern it, it only reads; it is listed
- rooms: does not concern it, it only reads
- set_hours: does not concern it, it changes no booking
- move: refuses with `past`, whatever the new place
- set_gap: does not concern it, it changes no booking
- set_quota: does not concern it, it changes no booking
- free: does not concern it, it only reads
- messages: does not concern it, it only reads; messages sent before stay
- book_series: does not concern it, it changes no existing booking
- cancel_series: leaves it and does not count it; a series with only such bookings is `unknown_series`
- waiting: does not concern it, it only reads
- cancel_waiting: does not concern it, it changes no booking
- block: leaves it, also when the block overlaps it
- unblock: does not concern it, it changes no booking
- blocks: does not concern it, it only reads
- swap: refuses with `past` when either booking has started
- find: does not concern it, it only reads
- now: makes more of them fixed; the unconfirmed ones it cancels (see cancelled when not confirmed) never include a started one
- confirm: refuses with `past`
- set_confirm: does not concern it, it changes no booking
- usage: does not concern it, it only reads; it counts them
- rename_person: renames also started bookings, as neither their place nor their time changes
- plan: does not concern it, it only reads; they are listed

### passed waiting requests
A waiting request whose start is before the present time ends without being booked and without a message. One that starts exactly at the present time keeps waiting.

### day and week fields (standing)
Wherever a command takes a `day` or a `week`, it is a whole number of at least 0, otherwise `bad_value` (also when it is `null`). It can be left out; then it is the day, or week, of the present time.
- add_room: does not concern it, takes neither
- join: does not concern it, takes neither
- remove_room: does not concern it, takes neither
- book: does not concern it, takes neither
- cancel: does not concern it, takes neither
- bookings: does not concern it, takes neither
- rooms: does not concern it, takes neither
- set_hours: does not concern it, takes neither; the hours are for every day
- move: does not concern it, takes neither
- set_gap: does not concern it, takes neither; the gap is for every day
- set_quota: does not concern it, takes neither; the quota is for every week
- free: takes `day`; without it the present day
- messages: does not concern it, takes neither
- book_series: does not concern it, takes neither (`every` is a number of days, not a day)
- cancel_series: does not concern it, takes neither
- waiting: does not concern it, takes neither
- cancel_waiting: does not concern it, takes neither
- block: does not concern it, takes neither (`start` and `end` are times)
- unblock: does not concern it, takes neither
- blocks: does not concern it, takes neither
- swap: does not concern it, takes neither
- find: takes `day`; without it the present day
- now: does not concern it, takes neither (`time` is a time; it decides what the present day is)
- confirm: does not concern it, takes neither
- set_confirm: does not concern it, takes neither; the setting is for every day
- usage: takes `week`; without it the present week
- rename_person: does not concern it, takes neither
- plan: takes `day`; without it the present day

## Free times

### free
`{"do": "free", "room": "blue", "day": 0}` answers `free`, a list of `{"start": 480, "end": 540}`: the longest possible stretches of time on that day in which any booking of that room would be accepted as a booking (not as a waiting request), earliest first. `start` and `end` are times (counted from the beginning of day 0, not of the asked day). Leaving people aside (seats and, since quotas were added, quotas), any booking with `start` < `end` inside one stretch would be booked, and no other on that day. Each stretch lies within the asked day and is not empty; with nothing possible the list is empty. `day` is as in day and week fields.

### free and find follow the booking rules (standing)
All rules about when a booking is possible count for `free` and `find`, also those added later, except rules about persons (`person`, and quotas with `over_quota`). Seats (`people`, `too_small`) do not matter for `free`, but do count for `find`. (`find` was added with finding a time.) At present these rules are: not before the present time (added with the clock), one day and opening hours, blocks (added with blocking), no overlap, and the gap, to bookings and (since gaps to blocks) to blocks. So the gap also cuts off time at the start or end of a day next to a booking of the neighbouring day, bookings now outside the opening hours still block their time and gap, and no gap is kept to the opening or closing hour.
- add_room: does not concern it, it sets no rule on times; a new room is free during all opening hours
- join: sets no rule of its own on times; `free` and `find` of the joined room leave out what bookings and blocks of its parts already take
- remove_room: sets no rule on times; `free` of the removed name is `unknown_room`, and a new room of that name is free during all opening hours
- book: what it books, leaving people aside, is what `free` shows (a waiting request, added with waiting, is not a booking); its new booking is no longer free
- cancel: the cancelled booking's time and gap no longer block
- bookings: does not concern it, it only reads
- rooms: does not concern it, it only reads
- set_hours: `free` follows the new hours
- move: `free` shows the old time free and the new one blocked; `free` counts every booking, though a moved booking's own time is no obstacle to its move
- set_gap: `free` follows the new gap, also around existing bookings and blocks
- set_quota: does not concern it, quotas are a rule about persons; `free` does not change
- free: applies
- messages: does not concern it, it only reads and sets no rule on times
- book_series: sets no rule of its own on times; each of its bookings is accepted as `book` would, and is then no longer free
- cancel_series: the cancelled bookings' times and gaps no longer block
- waiting: does not concern it, it only reads and sets no rule on times
- cancel_waiting: does not concern it, waiting requests block no time
- block: `free` leaves out the block's time and the gap before and after it; time of cancelled bookings outside that is free again
- unblock: the block's time and gap no longer close anything (other blocks and bookings still do)
- blocks: does not concern it, it only reads and sets no rule on times
- swap: sets no rule on times; `free` shows the new places blocked. It counts every booking, though the two old places are no obstacle to their swap
- find: applies; seats count for it, persons and quotas do not
- now: `free` and `find` leave out all time before the present time; the time of the bookings it cancels is free again
- confirm: does not concern it, confirmation sets no rule on times
- set_confirm: does not concern it, it sets no rule on when a booking is possible, also a time due for confirmation can be booked
- usage: does not concern it, it only reads and sets no rule on times
- rename_person: sets no rule on times; `free` does not change
- plan: does not concern it, it only reads and sets no rule on times

## Finding a time

### find
`{"do": "find", "people": 4, "minutes": 60, "day": 0}` looks for the earliest time on that day at which some room with enough seats (at least `people`) can be booked for `minutes` minutes, and answers `room` and `start`. `start` is a time counted from the beginning of day 0, not of the asked day. The booking from `start` to `start` + `minutes` must be one that would be accepted as a booking (not as a waiting request), judged as in free and find follow the booking rules. When several rooms are possible at that earliest time, `room` is the first of them in the rooms order. `people` and `minutes` are whole numbers of at least 1, otherwise `bad_value`; `day` is as in day and week fields. It books nothing and takes no account of persons or quotas.

### nothing free
When there is no such time on that day, also when no room has enough seats or there is no room, `find` is refused with `nothing_free`.

## Lists

### first (standing)
Every command that only reads and whose answer has a list can carry `first`, a whole number of at least 1, otherwise `bad_value` (also when it is `null`). The list in the answer then holds only its first so many entries (all, if there are fewer), and all else in the answer stays the same. Other commands ignore `first`.
- add_room: does not concern it, it changes things
- join: does not concern it, it changes things
- remove_room: does not concern it, it changes things
- book: does not concern it, it changes things
- cancel: does not concern it, it changes things
- bookings: cuts `bookings` after sorting
- rooms: cuts `rooms` after sorting
- set_hours: does not concern it, it changes things
- move: does not concern it, it changes things
- set_gap: does not concern it, it changes things
- set_quota: does not concern it, it changes things
- free: cuts `free`, so the earliest stretches remain
- messages: cuts `messages`, so the oldest remain
- book_series: does not concern it, it changes things; `bookings` is never cut
- cancel_series: does not concern it, it changes things
- waiting: cuts `waiting` after sorting, so the highest numbers remain
- cancel_waiting: does not concern it, it changes things
- block: does not concern it, it changes things
- unblock: does not concern it, it changes things
- blocks: cuts `blocks` after sorting, so the highest numbers remain
- swap: does not concern it, it changes things; its field `first` is a booking number, not a list limit
- find: does not concern it, it only reads but its answer has no list, so `first` is ignored
- now: does not concern it, it changes things
- confirm: does not concern it, it changes things
- set_confirm: does not concern it, it changes things
- usage: cuts `rooms` after sorting
- rename_person: does not concern it, it changes things
- plan: cuts `bookings` after sorting

### numbered lists (standing)
A list of things that have a number begins with the highest number, unless its requirement names another order.
- add_room: does not concern it, no list
- join: does not concern it, no list
- remove_room: does not concern it, no list
- book: does not concern it, no list
- cancel: does not concern it, no list
- bookings: its requirement names another order, by `start`
- rooms: does not concern it, rooms have no number
- set_hours: does not concern it, no list
- move: does not concern it, no list
- set_gap: does not concern it, no list
- set_quota: does not concern it, no list
- free: does not concern it, stretches have no number; its requirement names earliest first
- messages: its requirement names another order, oldest first (messages have no number of their own)
- book_series: its requirement names another order for `bookings`, the order of time
- cancel_series: does not concern it, no list
- waiting: `waiting` begins with the highest number, as its requirement names no order
- cancel_waiting: does not concern it, no list
- block: does not concern it, no list
- unblock: does not concern it, no list
- blocks: `blocks` begins with the highest number, as its requirement names no order
- swap: does not concern it, no list
- find: does not concern it, no list
- now: does not concern it, no list
- confirm: does not concern it, no list
- set_confirm: does not concern it, no list
- usage: does not concern it, rooms have no number
- rename_person: does not concern it, no list
- plan: its requirement names another order, by `start` and then the rooms order

## Quotas

### week
Week 0 is day 0 to 6, week 1 is day 7 to 13, and so on: week n covers the days 7n to 7n+6. The week of a booking is the week of its day.

### set quota
`{"do": "set_quota", "person": "ann", "minutes": 300}` limits how many minutes that person can have booked in any one week. `minutes` is a whole number of at least 0, or `null` for no limit; otherwise `bad_value`. Each person has their own quota, the same for every week; persons are compared exactly. At the start, for every person, there is no limit. A quota can be set for a person without bookings, and may be raised, lowered or removed whatever bookings exist. It answers `before` (see set answers before).

### never over quota (standing)
No command may create or move a booking so that afterwards its person has more minutes than their quota in the week of the booking (for a moved booking, the week of its new time); such a command is refused with `over_quota`. Exactly the quota is allowed. The minutes are the lengths (`end` - `start`) of all the person's bookings of that week in all rooms, the new one included, not those cancelled and, for a moved booking, not its old time (for swapped bookings, neither old time; added with swapping). `people` does not multiply them, and gaps do not count. So a person already over a lowered quota cannot book in that week, nor move a booking into or within it unless the result is at most the quota (also not to make it shorter, or to the same time).
- add_room: does not concern it, it places no booking
- join: does not concern it, it places no booking
- remove_room: does not concern it, it places no booking (the minutes of bookings it cancels no longer count)
- book: refuses with `over_quota`
- cancel: does not concern it, it only removes a booking (its minutes no longer count)
- bookings: does not concern it, it only reads
- rooms: does not concern it, it only reads
- set_hours: does not concern it, it moves no booking
- move: refuses with `over_quota`, judged by the week of the new time
- set_gap: does not concern it, it moves no booking
- free: does not concern it, quotas do not matter for it
- messages: does not concern it, it only reads
- book_series: refuses the whole series with `over_quota`; each booking counts those of the series made before it
- cancel_series: does not concern it, it only removes bookings
- set_quota: does not concern it, it places no booking
- waiting: does not concern it, it only reads
- cancel_waiting: does not concern it, it places no booking
- block: does not concern it, it places no booking (the minutes of bookings it cancels no longer count)
- unblock: does not concern it, it places no booking
- blocks: does not concern it, it only reads
- swap: refuses with `over_quota`, judged for each of the two persons in the week of their booking's new time
- find: does not concern it, persons and quotas do not matter for it
- now: does not concern it, it places no booking (the minutes of bookings it cancels no longer count)
- confirm: does not concern it, it places no booking
- set_confirm: does not concern it, it places no booking
- usage: does not concern it, it only reads; quotas do not matter for it
- rename_person: not refused, as it places no booking; a person may be over the quota afterwards (see quota keeps existing bookings)
- plan: does not concern it, it only reads

### quota keeps existing bookings
Bookings that already exist stay, unchanged, when a quota changes, also those of a person now over it (also over it because two persons became one; added with renaming). They are listed, can be cancelled and block their time as before. (A booking that has started cannot be cancelled, see started bookings are fixed; added with the clock.)

## Blocks

### block
`{"do": "block", "room": "blue", "start": 600, "end": 720}` closes the room from `start` up to, not including, `end`, for repairs, and answers `block`, the block's number. `start` and `end` are as in booking times. A block may span several days and take no notice of opening hours; blocks of a room may overlap each other or be the same. Every booking of that room that overlaps this time (`booking.start` < `end` and `start` < `booking.end`) is cancelled as a whole, also one of a series or outside the opening hours; one that only touches it stays, and so does one that started before the present time, though the block overlaps it (added with the clock). The same is done to the bookings of every room in the way of the blocked room (added with joined rooms). Bookings of other rooms and waiting requests are not touched.

### block numbers
Accepted blocks are numbered 1, 2, 3, ... in the order made, one count for all rooms, separate from booking, series and waiting numbers. A number is never used again.

### unblock
`{"do": "unblock", "block": 1}` ends that block. A number no block has, an ended one (also by `remove_room`, added with removing rooms), or a value that is no number at all is `unknown_block`.

### blocks list
`{"do": "blocks", "room": "blue"}` answers `blocks`, the blocks of that room that have not ended, each as `{"block": 1, "start": 600, "end": 720}`, the highest number first (see numbered lists). Blocks whose time is past are listed too: only `unblock` and `remove_room` end a block. (Only `unblock` did until rooms could be removed.)

### never over a block (standing)
No command may give a booking a time that overlaps a block of its room or of a room in its way (added with joined rooms), or that leaves less than the gap between it and such a block, before or after it; such a command is refused with `blocked`. The gap is the one kept between bookings: valid then, and the larger of the gaps of the booking's room and the block's room. Exactly the gap is enough: the booking needs `start` >= `block.end` + gap or `end` + gap <= `block.start`, also across the end of a day. So only with a gap of 0 may a booking end where a block starts or start where it ends (which was always allowed until gaps to blocks). A time refused for a block, also only for its gap, is not `taken`, so `wait` does not make a waiting request for it; a waiting request made before the block keeps waiting while the block is there.
- add_room: does not concern it, it places no booking (a new room has no block)
- join: does not concern it, it places no booking (blocks of the parts count for the joined room at once)
- remove_room: does not concern it, it gives no booking a time; the room's blocks end
- book: refuses with `blocked`, also with `"wait": true`
- cancel: does not concern it, it only removes a booking
- bookings: does not concern it, it only reads
- rooms: does not concern it, it only reads
- set_hours: does not concern it, it moves no booking
- move: refuses with `blocked`, judged by the blocks of the new room
- set_gap: moves no booking; the new gap counts towards blocks for every later placing, and bookings now closer to a block stay
- set_quota: does not concern it, it moves no booking
- free: its stretches leave out every block's time and the gap before and after it
- messages: does not concern it, it only reads
- book_series: refuses the whole series with `blocked`
- cancel_series: does not concern it, it only removes bookings
- waiting: does not concern it, it only reads; a request now blocked is still listed
- cancel_waiting: does not concern it, it places no booking
- block: cancels the bookings that overlap the new block, not those only within its gap, except those that started before the present time, which stay (added with the clock)
- unblock: does not concern it, it moves no booking
- blocks: does not concern it, it only reads
- swap: refuses with `blocked` when either new place overlaps a block of its room or is closer to it than the gap
- find: places no booking; the time it answers overlaps no block of its room and keeps the gap to it
- now: does not concern it, it gives no booking a time
- confirm: does not concern it, it gives no booking a time
- set_confirm: does not concern it, it gives no booking a time
- usage: does not concern it, it only reads; blocked time is not booked
- rename_person: does not concern it, it gives no booking a time
- plan: does not concern it, it only reads; blocks are not listed

## Joined rooms

### rooms in the way (standing)
Whoever uses a joined room uses its parts, and the other way round. Two rooms are in each other's way when they are the same, when one is a part of the other, or when they have a part in common (two parts of one joined room are not, for that alone). A booking or a block in one room counts for all rooms in its way: nothing overlapping can be booked there (`taken` or `blocked`), and a new block also cancels the overlapping bookings of those rooms (not those that have started, see started bookings are fixed; added with the clock). Between bookings of two different rooms in each other's way, and between a booking and a block of two such rooms (added with gaps to blocks), the larger gap of the two is kept. Lists of what was booked for a room hold only what was made for exactly that room. `usage` is no such list and counts otherwise (see usage; added with usage).
- add_room: does not concern it, a new room is in no other's way
- join: puts the new room in the way of its parts and of the joined rooms that share a part; it cancels nothing
- remove_room: ends the removed room and the joined rooms it is a part of; what they took is free for the rooms that were in their way
- book: refuses with `taken` or `blocked` for what rooms in the way hold; with `wait` it can wait for a time taken in such a room
- cancel: the time is free again in all rooms in the way
- bookings: lists only the bookings of exactly that room
- rooms: does not concern it, it lists joined rooms like others
- set_hours: does not concern it, the hours are for all rooms
- move: judged by the bookings, blocks and gaps of all rooms in the new room's way
- set_gap: the room's gap also counts towards bookings and blocks of rooms in its way, when it is the larger one
- set_quota: does not concern it, quotas are of persons
- free: leaves out what bookings and blocks of all rooms in the way take, with the larger gap
- messages: does not concern it, a message names the booking's own room
- book_series: each booking is judged as in `book`
- cancel_series: the times are free again in all rooms in the way
- waiting: lists only the requests for exactly that room
- cancel_waiting: does not concern it, waiting requests take no time
- block: cancels the overlapping bookings of all rooms in the way, except those that have started (added with the clock)
- unblock: opens the time for all rooms in the way (other blocks and bookings still count)
- blocks: lists only the blocks of exactly that room
- swap: both new places are judged with all rooms in their way, also against each other
- find: considers joined rooms, and judges every room with all rooms in its way
- now: cancels unconfirmed bookings of all rooms alike; the freed time is free in all rooms in the way
- confirm: does not concern it, it names a booking
- set_confirm: does not concern it, the setting is for all rooms
- usage: counts a joined room's bookings also for its parts, but not the other way round (see usage)
- rename_person: does not concern it, persons are not of rooms
- plan: lists each booking once, with exactly the room it was made for or moved to

## Messages

### messages
`{"do": "messages", "person": "ann"}` answers `messages`, all messages sent to that person (also under names since renamed to theirs, see rename person; added with renaming), oldest first, each as `{"kind": "booked", "booking": 1, "room": "blue", "start": 540, "end": 600}`. Persons are compared exactly. A person nobody heard of, or who got none, has an empty list. Reading does not remove messages.

### a message for every change (standing)
Whenever a command creates, moves or ends a booking, the booking's person gets one message for that booking (except when a booking that started before the present time is removed, see started bookings are fixed; added with the clock): kind `booked` (created), `moved` or `cancelled` (ended), with the booking's number, and the room, `start` and `end` it has after the command (for `cancelled`: had last). Every accepted move counts, also one to the same room and time. A message never changes afterwards. When one command affects several bookings, its messages are sent in the order of the booking numbers, lowest first.
- add_room: does not concern it, it changes no booking
- join: does not concern it, it changes no booking
- remove_room: sends `cancelled` for each booking it cancels, with the removed room's name; none for bookings that started before the present time (added with the clock), nor for waiting requests or blocks
- book: sends `booked`
- cancel: sends `cancelled`
- bookings: does not concern it, it only reads
- rooms: does not concern it, it only reads
- set_hours: does not concern it, bookings stay unchanged, so no message
- move: sends one `moved`, with the new room and time, also when the room changes
- set_gap: does not concern it, bookings stay unchanged, so no message
- set_quota: does not concern it, bookings stay unchanged, so no message
- free: does not concern it, it only reads
- messages: does not concern it, it only reads
- book_series: sends `booked` for each booking of the series
- cancel_series: sends `cancelled` for each booking it cancels
- waiting: does not concern it, it only reads
- cancel_waiting: does not concern it, it changes no booking (a waiting request is not a booking), so no message
- block: sends `cancelled` for each booking it cancels
- unblock: does not concern it, it changes no booking (cancelled bookings do not come back)
- blocks: does not concern it, it only reads
- swap: sends `moved` for each of the two bookings, with its new room and time, in the order of the booking numbers
- find: does not concern it, it only reads
- now: sends `cancelled` for each unconfirmed booking it cancels; a waiting request it ends gets no message
- confirm: does not concern it, confirming neither creates, moves nor ends a booking, so no message
- set_confirm: does not concern it, it changes no booking, so no message
- usage: does not concern it, it only reads
- rename_person: sends no message, it neither creates, moves nor ends a booking
- plan: does not concern it, it only reads

## Persons

### rename person
`{"do": "rename_person", "person": "ann", "name": "anna"}` gives the person `person` the name `name` and answers `{"ok": true}`. Names are taken exactly as given (blanks are not dropped, case matters). It is never refused: when nothing is kept for `person`, nothing changes, also not for `name`; when `name` is the same as `person`, nothing changes either. It sends no message.

### two persons become one
When something is already kept for `name`, both are one person afterwards, under `name`: its bookings, waiting requests (each with its number) and messages are those of both, the messages listed in the order in which they were sent. The quota of `name` stays; only when it has none (never set, or `null`) does the quota of `person` count. Quotas are not added. Bookings stay, also when the person is then over the quota.

### a person is renamed everywhere (standing)
Whatever is kept under a person's name, also by a later command, goes to the new name with `rename_person`, merged with what the new name has. The old name is then unknown: no bookings, waiting requests, messages or quota (`set_quota` answers `before` `null`). It can be used again, as a new person with nothing of before.
- add_room: keeps nothing for a person
- join: keeps nothing for a person
- remove_room: keeps nothing for a person
- book: the person of its booking or waiting request is renamed
- cancel: keeps nothing for a person
- bookings: shows the present names
- rooms: keeps nothing for a person
- set_hours: keeps nothing for a person
- move: a moved booking keeps its person, under the present name
- set_gap: keeps nothing for a person
- free: keeps nothing for a person
- messages: lists by the present names; sent messages are renamed
- book_series: the persons of its bookings are renamed, which stay in the series
- cancel_series: keeps nothing for a person
- set_quota: the quota goes to the new name (see rename person)
- waiting: shows the present names
- cancel_waiting: keeps nothing for a person
- block: keeps nothing for a person
- unblock: keeps nothing for a person
- blocks: keeps nothing for a person
- swap: swapped bookings keep their persons, under the present names
- find: keeps nothing for a person
- now: keeps nothing for a person
- confirm: keeps nothing for a person
- set_confirm: keeps nothing for a person
- usage: keeps nothing for a person
- rename_person: renames all that is kept
- plan: shows the present names

## Confirming

### confirm
`{"do": "confirm", "booking": 1}` confirms the booking and answers `{"ok": true}`, also when it is confirmed already and also while no confirmation is needed. A `booking` that names no booking (as for cancel) is `unknown_booking`; one that started before the present time is `past`. It sends no message.

### set confirm
`{"do": "set_confirm", "minutes": 120}` asks people to confirm in time. `minutes` is a whole number of at least 1, or `null` for no confirmation needed (as at the start), otherwise `bad_value`. There is one setting for all rooms and persons. It answers `before` (see set answers before). The command itself cancels nothing; only `now` does.

### cancelled when not confirmed
While `set_confirm` holds a number, each accepted `now` (also one with the same time as before) cancels every booking that is not confirmed and has new time <= `start` < new time + `minutes`. Bookings that started before the new time stay. Each counts as cancelled in every way (message, `unknown_booking`, minutes, quota). A booking made or moved into that span by another command, or booked from a waiting request after the `now`, stays until the next `now`.

### confirm again after a new place or time (standing)
A booking is confirmed or not, for its present room, `start` and `end`. A new booking is not confirmed, also one made from a waiting request. Whenever a command gives a booking another room, `start` or `end`, it is no longer confirmed. A command that leaves all three as they were (a move to the same room and time) gives it no new place or time, so it stays confirmed. A refused command keeps the confirmation. This holds also while no confirmation is needed, so it counts when `set_confirm` is used later.
- add_room: does not concern it, it changes no booking
- join: does not concern it, it changes no booking
- remove_room: does not concern it, it only ends bookings
- book: the new booking is not confirmed
- cancel: does not concern it, it only ends a booking
- bookings: does not concern it, it only reads; it does not show confirmation (`plan` does)
- rooms: does not concern it, it only reads
- set_hours: does not concern it, it moves no booking
- move: the booking is no longer confirmed when its room, `start` or `end` changes
- set_gap: does not concern it, it moves no booking
- free: does not concern it, it only reads
- messages: does not concern it, it only reads
- book_series: the new bookings are not confirmed
- cancel_series: does not concern it, it only ends bookings
- set_quota: does not concern it, it moves no booking
- waiting: does not concern it, it only reads
- cancel_waiting: does not concern it, it changes no booking
- block: does not concern it, it only ends bookings
- unblock: does not concern it, it changes no booking
- blocks: does not concern it, it only reads
- swap: neither booking is confirmed afterwards, as both change place
- find: does not concern it, it only reads
- now: does not concern it, it moves no booking
- confirm: confirms the booking
- set_confirm: does not concern it, confirmations stay, also through `null` and back
- usage: does not concern it, it only reads; unconfirmed bookings count like confirmed ones
- rename_person: gives no new place or time, so confirmed bookings stay confirmed
- plan: does not concern it, it only reads; its `confirmed` shows whether a booking is confirmed

## Waiting

### wait for a taken time
`book` can carry `"wait": true`. When such a booking would be refused with `taken` (overlap or gap), it is instead accepted as a waiting request for that room, `start`, `end`, person and `people`, and the answer is `{"ok": true, "waiting": 1}` with the request's number. Every other error refuses it as without `wait`; as `taken` is last in the error order, only a booking that breaks no other rule can wait. A booking that can be made is made as usual, also with `wait`. Only JSON `true` asks to wait; without the field or with another value nothing waits. Only `book` can wait; other commands ignore `wait`.

### waiting numbers
Waiting requests are numbered 1, 2, 3, ... in the order made, one count for all rooms, separate from booking and series numbers. A number is never used again.

### waiting requests are not bookings
A waiting request is not in `bookings`, blocks no time, does not count for quotas or `minutes`, and gets no message while it waits.

### waiting requests are tried (standing)
After every accepted command all waiting requests are tried once, one after the other in the order of their numbers. Each that can then be booked under all rules for a new booking, also those added later, given the bookings that exist and those just made from earlier requests, becomes a normal booking (of no series) with the next booking number, ends as a waiting request and sends `booked` to its person. The others keep waiting, whatever rule stands against them. The command's answer is that of the state before this and does not mention it. The command's messages and these are sent together in the order of booking numbers. After a refused command nothing is tried.
- add_room: tried after it
- join: tried after it
- remove_room: tried after it; the removed room's requests have ended and are not tried, those of other rooms can be booked (a quota has room again)
- book: tried after it, also after it made a waiting request
- cancel: tried after it; the freed time can be taken
- bookings: tried after it; its list does not show what is booked then
- rooms: tried after it
- set_hours: tried after it, under the new hours
- move: tried after it; the old time can be taken
- set_gap: tried after it, with the new gap
- set_quota: tried after it, with the new quota
- free: tried after it; its answer does not show what is booked then
- messages: tried after it; its list does not show messages sent then
- book_series: tried after it; the series comes first
- cancel_series: tried after it
- waiting: tried after it; its list does not show what is booked then
- cancel_waiting: tried after it; the ended request is no longer tried
- block: tried after it; time of cancelled bookings outside the block and its gap can be taken
- unblock: tried after it; the opened time can be taken
- blocks: tried after it; its list does not show what is booked then
- swap: tried after it; the same times stay taken, but a person's quota can have room again
- find: tried after it (not after `nothing_free`, a refusal); its answer is of the state before
- now: tried after it; the requests whose start is then past have ended before and are not tried; the time of the bookings it cancels can be taken
- confirm: tried after it
- set_confirm: tried after it
- usage: tried after it; its minutes do not count what is booked then
- rename_person: tried after it, under the new names and the quota that counts then
- plan: tried after it; its list does not show what is booked then

### waiting list
`{"do": "waiting", "room": "blue"}` answers `waiting`, the waiting requests of that room that have not ended, each as `{"waiting": 1, "start": 540, "end": 600, "person": "ann", "people": 1}`, the highest number first (see numbered lists).

### cancel waiting
`{"do": "cancel_waiting", "waiting": 1}` ends that waiting request. A number no request has, one that has ended (cancelled, booked, since rooms can be removed, gone with its room, or, since there is a clock, passed by the present time), or a value that is no number at all is `unknown_waiting`.

## Usage

### usage
`{"do": "usage", "week": 0}` answers `rooms`, a list with `{"room": "blue", "minutes": 120}` for every room, joined rooms included, in the rooms order: how many minutes of that week it is booked. A room without bookings that week has `minutes` 0; with no room the list is empty. `week` is as in day and week fields; which week a booking is in, see week. The minutes of a room are the lengths (`end` - `start`) of all bookings that exist, of that room itself and of every joined room it is a part of. A booking of a part does not count for the joined room, and a booking of a joined room does not count for another joined room that only shares a part with it. `people` does not multiply the minutes; gaps, blocks and waiting requests do not count.

## Design

### one place for changing bookings
A command creates or moves a booking only with `System.put_booking` and ends one only with `System.end_booking`. These note what happened, and `carry_out`, after `System.try_waiting` (added with waiting), then calls `System.send_messages`, which sends the messages in the order of the booking numbers. `end_booking` notes no message for a booking that has started (added with the clock). `put_booking` also takes the confirmation from a booking that gets another room or time; `System.confirm_booking` only marks `Booking.confirmed` and notes nothing (added with confirming). So a command function sends nothing itself. Apart from that mark and the person, which `System.rename_person` changes without a message (added with renaming), the one other change of bookings is taking back: a command that makes several bookings does so inside `System.all_or_nothing`, which restores bookings, unsent messages and the booking count when one is refused. `swap` (added with swapping) also uses it: it puts both bookings first and then checks them.

### modules
`main.py` does input and output only. `system.py` holds the state, one function per command and the table of commands. `values.py` holds the refusal, the order of the errors of a booking's place (`PLACE_ERRORS`, added with swapping) and the checks of values.

### state of a room
What is kept for one room is in its `Room`, or in a numbered dict whose entries have a `room`. `remove_room` drops the `Room` (and those of the joined rooms it is part of, each through `drop_with_all_kept`), ends the room's bookings with `System.end_booking` and drops its entries in the other such dicts; a new dict of this kind must be added there.

### rooms in the way in one place
A joined room is a `Room` with `parts`. `System.rooms_in_way` alone says which rooms are in each other's way (they share a single room, see `System.parts_of`). `System.taken_times`, `System.block_times` (both widen each time by the gap in `System.with_gap`; added with gaps to blocks) and `block` go through it; a new rule on what one room's use means for another must use it too.

### day and week read in one place
A command reads its `day` with `asked_day` and its `week` with `asked_week`, which both use `asked_number` (added with usage).

### command table
Each command is one entry in `COMMANDS` in `system.py`. An entry that only reads and answers a list names that list's field, and `first` is then checked and applied for it in one place.

### rooms order in one place
Every command that lists rooms orders their names with `System.by_size`.

### order of checks
A command function checks in the error order: values, then room, then booking, then series, then waiting request (added with waiting), then block (added with blocking), then `exists`, then `past` (added with the clock), then `too_small`, then `outside_hours`, then `blocked`, then `over_quota`, then `taken`. It raises `Refused` before it changes anything; only `book_series` (added with series) and `swap` (added with swapping) can be refused after changing bookings, which `System.all_or_nothing` then takes back.

### one place for booking rules
Every command that gives a booking a place and time checks it with `System.check_place` (`past`, `too_small`, `outside_hours`, `blocked`, `over_quota`, `taken`), after values and room, and answers `System.minutes_booked` of the placed bookings. `swap` checks its two bookings with `System.check_placed`, which runs `check_place` on each after both are put and picks the error by `values.PLACE_ERRORS`; a new error of a booking's place must be added there (added with swapping). New bookings are all made by `add_booking`, so `book`, `book_series` and `System.try_waiting` share it (`try_waiting` was added with waiting).

### rules on times in two views
`System.check_place` judges one wanted time, `System.free_times` lists all acceptable ones; `find` (added with finding a time) takes its time from `free_times` through `System.earliest_start`, and judges seats by `Room.seats_enough`, as `check_place` does. Both take the hours from `Hours`, the present time from `System.now` (`free_times` closes all before it), the blocks from `System.block_times` and the time taken by bookings from `System.taken_times` (renamed from `blocked_times` with blocking, as a block is something else). A new rule on when a booking is possible must go into both, best through one shared method. Quotas are a rule about persons, so only `check_place` has them, in `System.check_quota`.

### the clock in one place
`System.before_now` alone says whether something has started, and `System.check_not_past` refuses with `past`, both for a wanted time and for a booking to be changed. The time moves only in `System.advance_to`, which ends the passed waiting requests and, through `System.end_unconfirmed`, the bookings due and not confirmed (added with confirming). A command that changes one named booking gets it with `System.find_unstarted_booking`.

### what is kept for a person
Persons have no record of their own: their name is in `Booking.person` (bookings and waiting requests), in `System.quotas` and beside each sent message. `System.rename_person` changes all of these; a new place that keeps a name must be added there. `System.messages` is one list of all messages in the order sent (one list per person until renaming, which needs the order between persons).
