# Statements

## The program

### protocol
`python3 main.py` reads one JSON object per line from standard input and writes, for each, one JSON object on one line to standard output, flushed before the next line is read. It ends when the input ends. Everything is kept in memory. Only the Python standard library is used.

### answers (standing)
The field `do` names the command. An accepted command answers `{"ok": true}` plus exactly the fields its statement names. A refused command answers `{"ok": false, "error": "<code>"}` and changes nothing.
- add_room: no further fields
- join: no further fields
- remove_room: no further fields
- book: adds `booking` and `minutes`; when it makes a waiting request instead (see `wait`), only `waiting`, its number
- book_series: adds `series`, `bookings` and `minutes`
- move: adds `minutes`
- swap: adds `minutes`
- cancel: no further fields
- cancel_series: adds `cancelled`
- bookings: adds `bookings`
- rooms: adds `rooms`
- set_hours: adds `before`
- set_gap: adds `before`
- set_quota: adds `before`
- free: adds `free`
- messages: adds `messages`
- waiting: adds `waiting`, the list
- cancel_waiting: no further fields
- block: adds `block`, its number
- unblock: no further fields
- blocks: adds `blocks`, the list
- find: adds `room` and `start`
- now: no further fields
- confirm: no further fields
- set_confirm: adds `before`
- usage: adds `rooms`
- plan: adds `bookings`
- rename_person: no further fields

### input-assumptions
It may be assumed that every command has the fields it needs, that names are text (also the `name` of `rename_person`), that `parts` is a list of names, that names of persons (new ones too) are not empty, and that JSON `true` is never given for a number.

### whole-numbers (standing)
Where a whole number is asked for, a JSON number without a fractional part counts (`540` and `540.0`); it is answered as an integer. Text, `null`, fractions and infinities are not whole numbers.
- add_room: `seats`
- join: takes no number (`parts` are names)
- remove_room: takes no number
- book: `start`, `end`, `people`
- book_series: `start`, `end`, `people`, `every`, `times`
- move: `start`, `end`; `booking` as in cancel (`unknown_booking`)
- swap: `first` and `second`, booking numbers as in cancel (`unknown_booking`); here `first` is not the list limit of `first`
- cancel: `booking`; anything that is not a whole number is no booking (`unknown_booking`)
- cancel_series: `series`; anything that is not a whole number is no series (`unknown_series`); the `series`, `bookings` and `cancelled` of the series answers are integers
- bookings: `first`
- rooms: `first`
- set_hours: `open`, `close`
- set_gap: `minutes`
- set_quota: `minutes`, which may also be `null` (no limit)
- free: `day`
- messages: `first`; the `booking`, `start` and `end` of its messages are integers
- waiting: `first`
- cancel_waiting: `waiting`; anything that is not a whole number is no waiting request (`unknown_waiting`); the `waiting`, `start`, `end` and `people` of the answers about waiting are integers
- block: `start`, `end`; the `block` it answers is an integer
- unblock: `block`; anything that is not a whole number is no block (`unknown_block`)
- blocks: `first`; the `block`, `start` and `end` of its entries are integers
- find: `people`, `minutes`, `day`; the `start` it answers is an integer
- now: `time`
- confirm: `booking` as in cancel (`unknown_booking`)
- set_confirm: `minutes`, which may also be `null` (no confirmation needed)
- usage: `week`, `first`; the `minutes` of its entries are integers
- rename_person: takes no number (`person` and `name` are names)
- plan: `day`, `first`; the `booking`, `start`, `end` and `people` of its entries are integers

### now
`{"do": "now", "time": t}` tells the program the present time, in minutes from day 0. `t` is a whole number not smaller than the present time until then (the same is allowed), otherwise `bad_value`. At the start the present time is 0. Nothing else moves it. While confirmation is needed, `now` also cancels bookings, see `unconfirmed-cancelled`. (Changed: confirming added the cancelling.)

### times
Times are whole minutes counted from the beginning of day 0; a day has 1440 minutes. `start` must be at least 0 and `end` greater than `start`, otherwise `bad_value`. Day `d` runs from minute `d * 1440` to `(d + 1) * 1440`. A booking must lie within one day and the opening hours, see `within-hours`. (Changed: a booking could go past the end of a day; opening hours ended that.)

## Commands

### unknown-command
A `do` that is none of the commands (also one that is missing or not text) is refused with `unknown_command`.

### add-room
`{"do": "add_room", "room": name, "seats": n}` adds a room with `n` seats, a whole number of at least 1, otherwise `bad_value`. A name in use is refused with `exists`. (Changed: rooms now have seats.)

### join
`{"do": "join", "room": name, "parts": [name, ...]}` adds a joined room: it consists of the named rooms, its parts, with the wall between them opened. Its seats are the sum of the seats of its parts, its gap is 0. The same name several times in `parts` counts once (also for the seats). There must be at least two different parts, and none may itself be a joined room, otherwise `bad_value`. A part that does not exist is `unknown_room`. The new name follows `new-room-name`; a name in use is `exists`. The parts go on existing as rooms. A room can be part of several joined rooms. Parts may already have bookings and blocks, also at the same times. In everything else a joined room is a room like the others (listed by `rooms`, found by `find`, can have its own gap, be removed, and so on).

### remove-room
`{"do": "remove_room", "room": name}` removes that room, taking the name exactly as given. A room that does not exist is `unknown_room`. All its bookings that have not started (see `started-stays`) are cancelled, also those outside the opening hours and those of series: each is gone like one ended by `cancel` and its person gets `cancelled` (see `notify`). Those that have started are removed too, without a message. Its waiting requests and its blocks end. When the room is a part of joined rooms, every one of them is removed in the same way, in the same command; removing a joined room leaves its parts. Bookings in all other rooms stay, also those moved away from a removed room before. (Changed: joined rooms are removed with their parts. Changed: the present time made started bookings go without a message.) The name can then be used again for a new room (see `nothing-left-of-a-room`).

### book
`{"do": "book", "room", "start", "end", "person", "people"}` books the room from `start` up to, not including, `end` for `people` persons and answers `booking`, its number, and `minutes` (see `minutes`). `people` may be left out and is then 1; if given (also as `null`) it must be a whole number of at least 1, otherwise `bad_value`. A room that does not exist is `unknown_room`. A `start` before the present time is `past` (see `not-into-the-past`), a time not allowed by `within-hours` is `outside_hours`, one that overlaps a block or is closer to it than the gap (see `blocks-close`) is `blocked`, too many minutes for the person (see `quota`) is `over_quota`, a time not allowed by `no-overlap` or `gap` is `taken` (unless the request waits, see `wait`). (Changed: rooms now have seats, so a booking says how many come. Changed: opening hours added `outside_hours`. Changed: moving added `minutes`. Changed: quotas added `over_quota`. Changed: waiting added `wait`. Changed: blocking added `blocked`. Changed: the present time added `past`. Changed: the gap now counts towards blocks too.)

### too-small
A booking with more `people` than the room has seats is refused with `too_small`; as many as the seats is allowed.

### booking-numbers
Bookings are numbered 1, 2, 3, ... across all rooms, those of a series like all others. A refused command uses up no number; the number of a cancelled booking is not used again.

### no-overlap
Two bookings in one room, or in two rooms that are in each other's way (see `in-the-way`), may not overlap, otherwise `taken`. They may touch only while the gap that counts between them is 0, see `gap`. Cancelled bookings block nothing. (Changed: bookings could always touch; gaps ended that. Changed: joined rooms added the rooms in the way.)

### book-series
`{"do": "book_series", "room", "start", "end", "person", "people", "every", "times"}` books the same room, time, person and `people` `times` times, `every` days apart: booking `i` (from 0) runs from `start + i * every * 1440` to `end + i * every * 1440`. `every` and `times` are whole numbers of at least 1, otherwise `bad_value`; `start`, `end` and `people` are as in `book` (`people` may be left out and is then 1). A room that does not exist is `unknown_room`. The bookings are made in the order of time, and each must meet all rules of `book`, given the ones before. When one is refused, the whole command is refused with the error of the first one that is refused; nothing is booked, no booking or series number is used up and no message is sent. It answers `series`, the number of the series, `bookings`, the list of the booking numbers in the order of time, and `minutes` (see `minutes`). Each is an ordinary booking: it can be listed, moved and cancelled on its own.

### series-numbers
Series are numbered 1, 2, 3, ..., apart from the booking numbers. A refused command uses up no series number, and the number of a series is not used again.

### cancel-series
`{"do": "cancel_series", "series": number}` cancels all bookings of the series that still exist and have not started (see `started-stays`) and answers `cancelled`, how many it cancelled. A booking moved or swapped to another room or time still belongs to its series. A series that does not exist, or has no such booking left (all cancelled, one by one, together, by a `block`, by `remove_room` or by `now`, or started), is refused with `unknown_series`. (Changed: removing rooms cancels bookings too. Changed: the present time keeps started bookings. Changed: confirming lets `now` cancel bookings.)

### move
`{"do": "move", "booking": number, "room": name, "start": s, "end": e}` gives that booking a new room and time; the room may be the one it is in. It keeps its number, person and people, and is then listed only in the new room. It answers `minutes` (see `minutes`). Every rule for a new booking holds for the new place and time: `bad_value` for times (`times`), `unknown_room`, `past` (see `not-into-the-past`; also for a booking that has started, see `started-stays`), `too_small` (the booking's people against the new room's seats), `outside_hours` (also for a booking that already lies outside the hours, even if its time stays), `blocked` (see `blocks-close`), `over_quota` (see `quota`), `taken`. (Changed: quotas added `over_quota`. Changed: blocking added `blocked`. Changed: the present time added `past`.) The booking's own old time is no obstacle, neither for overlap nor for the gap. `taken` also refuses a move of a booking that is already closer to another than the gap, if the new time is too close, even if its room and time stay; `blocked` does the same for one closer to a block than the gap. A number that does not exist or whose booking was cancelled is `unknown_booking`. A move uses up no booking number. A refused move leaves the booking where and when it was.

### swap
`{"do": "swap", "first": a, "second": b}` lets the bookings with the numbers `a` and `b` exchange their rooms and times: each gets the room, `start` and `end` the other had. Each keeps its number, person, `people` and series. It answers `minutes` (see `minutes`). The same booking twice (equal whole numbers, so also `1` and `1.0`) is `bad_value`, also if no booking has that number. A number that does not exist or whose booking was cancelled is `unknown_booking`. A booking that has started is `past` (see `started-stays`). All rules for a new booking hold for both new places, as things stand after the swap: `past`, `too_small` (each booking's `people` against the seats of its new room), `outside_hours` (also if a booking already lay outside the hours), `blocked`, `over_quota`, `taken`. The old places of the two are no obstacle, neither for overlap, gap towards each other's old places nor quota; blocks and their gap count as ever; the two new places are obstacles to each other (two bookings of one room, or of rooms in each other's way, closer than a gap set later cannot be swapped). When the new places break several rules, the error first in `error-order` is answered, whichever of the two breaks it. A refused swap changes nothing. A swap uses up no booking number. `wait` is ignored. (Changed: the present time added `past`.)

### cancel
`{"do": "cancel", "booking": number}` cancels that booking. A number that does not exist or whose booking was cancelled is `unknown_booking`. A booking that has started is `past` (see `started-stays`). (Changed: the present time added `past`.)

### bookings
`{"do": "bookings", "room": name}` answers `bookings`, a list of `{"booking", "start", "end", "person", "people"}` of that room, sorted by `start` ascending. A room that does not exist is `unknown_room`. (Changed: items have `people`, added with seats.)

### rooms
`{"do": "rooms"}` answers `rooms`, a list of `{"room", "seats"}` for all rooms, ordered as `room-lists` says. Without rooms the list is empty.

### usage
`{"do": "usage", "week": w}` answers `rooms`, a list of `{"room", "minutes"}` with an entry for every room, joined rooms too, also those with 0 minutes, ordered as `room-lists` says. For `week` see `day-and-week`. `minutes` is how many minutes of that week the room is booked: the sum of `end - start` of the bookings in that week made for this room and, if it is a part of joined rooms, of the bookings made for those. So a booking of a joined room counts for it and for each of its parts; a booking of a part counts for that part only, not for the joined room or the other parts. (A booking lies within one day, so within one week.) Only bookings as they are now count: not cancelled or removed ones, waiting requests, blocks or gaps; started bookings and those outside the opening hours count. `people` and persons do not matter. Without rooms the list is empty.

### plan
`{"do": "plan", "day": d}` answers `bookings`, all bookings of day `d` in all rooms, each `{"booking", "room", "start", "end", "person", "people", "confirmed"}`. For `day` see `day-and-week`. A booking is of day `d` when `d * 1440 <= start < (d + 1) * 1440` (it lies within that day, see `times`; one ending at `(d + 1) * 1440` belongs to day `d`). `room` is the room the booking is in now; a booking of a joined room is listed once, under the joined room, not also under its parts. `confirmed` is JSON `true` or `false`: whether the booking is confirmed for the room and time it has now (see `confirm`, `confirm-again`), also while no confirmation is needed. Sorted by `start` ascending; those with the same `start` in the order of their rooms in `room-lists` (most seats first, then name; not by booking number). Started bookings and those outside the opening hours are listed; cancelled or removed ones, waiting requests and blocks are not. A day without bookings, also without rooms, answers an empty list.

### set-hours
`{"do": "set_hours", "open": o, "close": c}` sets the opening hours of every day, in minutes from the beginning of the day. Both are whole numbers with `o` at least 0, `c` greater than `o` and at most 1440, otherwise `bad_value`. It answers `before` (see `before`), an object `{"open", "close"}`. At the start the hours are `open` 0 and `close` 1440. Bookings that already exist stay unchanged, also those now outside the hours; they are still listed, can be cancelled (unless started, see `started-stays`) and still block their time (`no-overlap`).

### set-gap
`{"do": "set_gap", "room": name, "minutes": m}` sets the gap of that room, the minutes (for cleaning) that must lie between two of its bookings, and between its bookings and blocks; see `gap`. `m` is a whole number of at least 0, without upper limit, otherwise `bad_value`. A room that does not exist is `unknown_room`. Every room has its own gap, 0 when the room is made. It answers `before` (see `before`). Bookings that already exist stay unchanged, also those closer to each other or to a block than the gap; they are still listed, can be cancelled (unless started, see `started-stays`) and still block their time.

### set-quota
`{"do": "set_quota", "person": name, "minutes": m}` limits how many minutes that person can have booked in one week (see `quota`). `m` is a whole number of at least 0, without upper limit, or `null` for no limit; otherwise `bad_value`. It answers `before` (see `before`). At the start no person has a limit. Every name of a person is accepted, also one nobody has heard of; names are compared exactly as given. Existing bookings stay unchanged when a quota changes, also those that are now too many; they are still listed, can be cancelled (unless started, see `started-stays`) and still block their time.

### rename-person
`{"do": "rename_person", "person": old, "name": new}` gives the person `old` the new name `new` everywhere (see `renamed-everywhere`). Names are compared and stored exactly as given (no trimming, no length limit). It is never refused: there is no error for a name nobody has heard of. Renaming such a name changes nothing, also when `new` belongs to someone (who then keeps everything, the quota too); renaming a name to itself changes nothing. When `new` already belongs to someone, the two become one person: all bookings and waiting requests of both are that person's, the messages of both are listed together in the order in which they were sent (not grouped by former name), and the quota of `new` stays; only when `new` has none (never set, or set to `null`) does the quota of `old` count. Afterwards `old` is unknown: no bookings, no waiting requests, no messages, no quota; used again, it is a new person. It sends no message.

### free
`{"do": "free", "room": name, "day": d}` answers `free`, a list of `{"start", "end"}`: the longest possible stretches of time on day `d` in which any booking of that room would be accepted as a booking, without `wait` (see `free-follows-rules`), earliest first. For `day` see `day-and-week`. `start` and `end` are minutes counted from the beginning of day 0, as in `book` (on day 1 with hours 480 to 540: `{"start": 1920, "end": 1980}`). "Any booking" means every `start` and `end` with `stretch.start <= start < end <= stretch.end`; so a stretch is never empty, and a day with no possible time answers an empty list. A room that does not exist is `unknown_room`. The stretches are the day's opening hours without, for every booking of the room and of every room in its way, the time from its `start - g` to its `end + g`, where `g` is the gap that counts between the two rooms (see `gap`); bookings of other days (through the gap) and outside the hours count too. Also without the time of every block of the room and of every room in its way, from its `start - g` to its `end + g` with the gap that counts (see `blocks-close`). Also without all time before the present time, so a day that is over has no stretch. (Changed: the present time cut off the past. Changed: blocking added the blocks. Changed: joined rooms added the rooms in the way. Changed: blocks are now widened by the gap.)

### messages
`{"do": "messages", "person": name}` answers `messages`, the list of all messages sent to that person (see `notify`; also under former names, see `rename-person`), oldest first, each `{"kind", "booking", "room", "start", "end"}`, for example `{"kind": "booked", "booking": 1, "room": "blue", "start": 540, "end": 600}`. Names of persons are compared exactly as given. A person nobody heard of has an empty list; there is no error for it.

### wait
`book` can carry `"wait": true`. Only JSON `true` counts; any other value is as if `wait` were left out. When such a booking would be refused with `taken` (overlap with a booking, or the gap to one; the gap to a block is `blocked`), it is instead accepted: a waiting request is made with the room, `start`, `end`, person and `people` (1 if left out), and the answer is `{"ok": true, "waiting": number}`. Every other error refuses it as without `wait` (`taken` comes last in `error-order`, so the other rules are all met). When the booking is possible, it is made as without `wait`. A waiting request is no booking: it takes no booking number, sends no message, blocks no time, counts for no quota and no `minutes`, and is not listed by `bookings`. Only `book` takes `wait`; `book_series` ignores it.

### waiting-numbers
Waiting requests are numbered 1, 2, 3, ... across all rooms, apart from booking and series numbers. A refused command uses up none; the number of an ended request is not used again.

### waiting
`{"do": "waiting", "room": name}` answers `waiting`, the list of `{"waiting", "start", "end", "person", "people"}` of the requests still waiting for that room, highest number first (see `numbered-lists`). A room that does not exist is `unknown_room`.

### cancel-waiting
`{"do": "cancel_waiting", "waiting": number}` ends that waiting request. A number that does not exist, or whose request has ended (cancelled, booked, its room removed or its start passed, see `waiting-expires`), is `unknown_waiting`. (Changed: removing rooms ends requests too. Changed: so does the present time.)

### block
`{"do": "block", "room": name, "start": s, "end": e}` closes the room from `s` up to, not including, `e`, for repairs, and answers `block`, the number of the block. `s` and `e` follow `times` (`s` at least 0, `e` greater than `s`, otherwise `bad_value`), but a block may span several days and lie outside the opening hours. A room that does not exist is `unknown_room`. Blocks of one room may overlap each other. A block with `s` before the present time is `past` (see `not-into-the-past`). Every booking that has not started (see `started-stays`), in the room, or in a room in its way (see `in-the-way`), that overlaps the time (`start < e` and `s < end`, whatever the gap) is cancelled: it is gone like one ended by `cancel`, and its person gets `cancelled` (see `notify`). A booking that only touches the block, or is otherwise closer to it than the gap without overlapping, stays, as does one that has started. The block belongs to the named room only (`blocks` of other rooms do not list it). (Changed: joined rooms added the rooms in the way. Changed: the present time added `past` and keeps started bookings.) Waiting requests are not ended by a block; they keep waiting.

### block-numbers
Blocks are numbered 1, 2, 3, ... across all rooms, apart from booking, series and waiting numbers. A refused command uses up none; the number of an ended block is not used again.

### unblock
`{"do": "unblock", "block": number}` ends that block. A number that does not exist, or whose block has ended, is `unknown_block`. Bookings the block cancelled stay cancelled. Other blocks stay.

### blocks
`{"do": "blocks", "room": name}` answers `blocks`, a list of `{"block", "start", "end"}` of the blocks of that room that have not ended, highest number first (see `numbered-lists`). A block ends only by `unblock` or `remove_room`; one does not end by its time passing. A room that does not exist is `unknown_room`. (Changed: removing rooms also ends blocks.)

### find
`{"do": "find", "people": n, "minutes": m, "day": d}` looks for the earliest time on day `d` at which some room with at least `n` seats can be booked for `m` minutes, and answers `room`, its name, and `start`, in minutes counted from the beginning of day 0 (on day 1 with hours from 480 in an empty room: 1920). Joined rooms are rooms here too. `n` and `m` are whole numbers of at least 1, otherwise `bad_value`; for `day` see `day-and-week`. A room can be booked from `start` when `start` to `start + m` lies within one stretch of `free` of that room and day (so opening hours, bookings and blocks with the gap count, waiting requests do not). The earliest `start` wins; when several rooms are possible at that start, it is the first of them in the order of `room-lists` (so no room wins over an earlier start by its seats). (Changed: the order of `room-lists` now begins with the most seats, so of several rooms the largest is taken.). Persons and their quotas do not matter: a `person` is ignored. It books nothing. When there is no such time (also without any room, or none with enough seats), it is refused with `nothing_free`.

### confirm
`{"do": "confirm", "booking": number}` confirms that booking; one that is confirmed already is accepted too and stays confirmed. A number that does not exist or whose booking was cancelled is `unknown_booking`. A booking that started before the present time is `past` (see `started-stays`); one that starts exactly now can be confirmed. It works also while no confirmation is needed, and what is confirmed then stays confirmed. It sends no message. Every booking is unconfirmed when it is made (by `book`, `book_series` or from a waiting request). Only `plan` shows whether a booking is confirmed: `bookings` does not list it. (Changed: the day plan shows it; before, nothing did.)

### set-confirm
`{"do": "set_confirm", "minutes": m}` asks people to confirm in time. `m` is a whole number of at least 1, without upper limit, or `null` when no confirmation is needed, as at the start; otherwise `bad_value`. It answers `before` (see `before`). It cancels nothing itself and changes no booking's confirmation; only a later `now` cancels.

### unconfirmed-cancelled
While `set_confirm` is set to a number `m`, each accepted `now` (also one with the same time as before) cancels every booking that is not confirmed and has `new time <= start < new time + m`. So one starting exactly now is cancelled, one starting exactly `m` minutes later is not, and one that started before the new time is left, confirmed or not. Each is gone like one ended by `cancel`, and its person gets `cancelled` (see `notify`). Only `now` cancels for this: a booking made or moved to a time within the `m` minutes stays until the next `now`. While it is `null`, `now` cancels nothing.

## Rules for all commands

### renamed-everywhere (standing)
Whatever the program keeps under the name of a person, also anything a later requirement keeps so, goes over to the new name on `rename_person` (see `rename-person`); nothing stays under the old one. If both names have such a thing, the two are put together; where only one value can be (like the quota), the new name's stays and the old one's counts only if the new name has none.
- add_room: does not concern it, it keeps nothing under a person
- join: does not concern it, it keeps nothing under a person
- remove_room: does not concern it, what it removes is gone for any name
- book: its booking or waiting request is renamed with the person
- book_series: its bookings are renamed; the series keeps its number and bookings, whoever they belong to
- move: does not concern it, the booking keeps its person
- swap: does not concern it, each booking keeps its person
- cancel: its message is renamed with the person
- cancel_series: its messages are renamed with the person
- bookings: shows the new name
- rooms: does not concern it, it shows no persons
- set_hours: does not concern it, the hours belong to no person
- set_gap: does not concern it, the gap belongs to no person
- set_quota: the quota goes over to the new name, unless that has one
- free: does not concern it, it ignores persons
- messages: asked for the new name, lists the messages of both; for the old name, none
- waiting: shows the new name
- cancel_waiting: does not concern it, a waiting request keeps its number under the new name
- block: its `cancelled` messages are renamed with the person
- unblock: does not concern it, it keeps nothing under a person
- blocks: does not concern it, it shows no persons
- find: does not concern it, it ignores persons
- now: its `cancelled` messages are renamed with the person
- confirm: the confirmation belongs to the booking and stays when that is renamed
- set_confirm: does not concern it, the setting belongs to all persons
- usage: does not concern it, persons do not matter
- rename_person: is the command the rule is about
- plan: shows the new name

### nothing-left-of-a-room (standing)
Whatever belongs to a room (its seats, gap, bookings, waiting requests, blocks, and anything a later requirement gives a room) ends when the room is removed. A new room of the same name has nothing of it. What belongs to a person or to all rooms stays: quotas, messages already sent (they keep the room's name), opening hours. Numbers of bookings, series, waiting requests and blocks go on counting; none is used again.
- add_room: makes a room with its seats, gap 0 and no bookings, waiting requests or blocks, also under a name used before
- join: makes a joined room with the sum of the seats of its parts, gap 0 and no bookings, waiting requests or blocks of its own, also under a name used before; what its parts have counts for it (see `in-the-way`) but stays theirs
- remove_room: ends all that belongs to the room, and to every joined room it is a part of, which is removed too
- book: gives a room a booking or waiting request, which ends with the room
- book_series: gives a room bookings, which end with it; the series itself belongs to no room, and its bookings moved to rooms that are not removed with that one stay
- move: a booking belongs to the room it is in now, so it ends with that one only
- swap: a booking belongs to the room it is in now, so after a swap it ends with its new room only
- cancel: does not concern it, it only ends a booking
- cancel_series: does not concern it, it only ends bookings
- bookings: does not concern it, it only reads; a new room lists none of the old
- rooms: does not concern it, it only reads; a removed room is not listed
- set_hours: does not concern it, the hours belong to no room
- set_gap: sets a gap, which ends with the room
- set_quota: does not concern it, the quota belongs to a person
- free: does not concern it, it only reads; nothing of the old room closes time in a new one
- messages: does not concern it, it only reads; old messages stay
- waiting: does not concern it, it only reads; a new room lists none of the old
- cancel_waiting: does not concern it, it only ends a waiting request
- block: gives a room a block, which ends with the room
- unblock: does not concern it, it only ends a block
- blocks: does not concern it, it only reads; a new room lists none of the old
- find: does not concern it, it only reads; a removed room is never found, and nothing of it closes time in a new one
- now: does not concern it, the present time belongs to no room
- confirm: the confirmation belongs to the booking, which ends with its room
- set_confirm: does not concern it, the setting belongs to all rooms and stays
- usage: does not concern it, it only reads; a removed room is not listed, its bookings count for no room, and a new room starts with none of them
- rename_person: does not concern it, it changes only names of persons; what it renames still belongs to its room
- plan: does not concern it, it only reads; no booking of a removed room is listed

### not-into-the-past (standing)
No command may book, move or block to a time that starts before the present time (`start < now`, see `now`); otherwise the command is refused with `past`. A start equal to the present time is allowed. How long the time lasts does not matter.
- now: does not concern it, it puts nothing to a time
- add_room: does not concern it, it puts nothing to a time
- join: does not concern it, it puts nothing to a time
- remove_room: does not concern it, it only removes
- book: refuses with `past`, also with `wait` (no waiting request is made)
- book_series: refuses the whole series with `past` if its first booking starts before the present time
- move: refuses such a new time with `past`
- swap: both new places are the times of the two bookings, so `past` comes when one of them has started
- cancel: does not concern it, it only removes
- cancel_series: does not concern it, it only removes
- bookings: does not concern it, it only reads
- rooms: does not concern it, it only reads
- set_hours: does not concern it, it puts nothing to a time
- set_gap: does not concern it, it puts nothing to a time
- set_quota: does not concern it, it puts nothing to a time
- free: no stretch starts before the present time
- messages: does not concern it, it only reads
- waiting: does not concern it, it only reads
- cancel_waiting: does not concern it, it only ends a request
- block: refuses a block that starts before the present time with `past`
- unblock: does not concern it, it puts nothing to a time; a block that started earlier can be ended
- blocks: does not concern it, it only reads
- find: finds no time that starts before the present time
- confirm: does not concern it, it puts nothing to a time (its `past` is that of `started-stays`)
- set_confirm: does not concern it, it puts nothing to a time
- usage: does not concern it, it only reads; it can be asked about a past week
- rename_person: does not concern it, it puts nothing to a time
- plan: does not concern it, it only reads; it can be asked about a past day

### started-stays (standing)
A booking that started before the present time (`start < now`) can no longer be cancelled, moved or swapped, by any command: a command that names it is refused with `past` (also `confirm`; changed: confirming added it), a command that ends several bookings leaves it as it is, without counting it and without a message. Only `remove_room` removes it, without a message. In all else it stays a booking: it is listed, blocks its time and gap, and counts for quota and `minutes`.
- now: can make bookings started; what it cancels (see `unconfirmed-cancelled`) has not started
- add_room: does not concern it, it touches no booking
- join: does not concern it, it touches no booking
- remove_room: removes started bookings without a message
- book: does not concern it, it makes only bookings that have not started
- book_series: does not concern it, it makes only bookings that have not started
- move: `past` for a started booking
- swap: `past` if either booking has started
- cancel: `past` for a started booking
- cancel_series: leaves started ones and does not count them; a series with only such bookings left is `unknown_series`
- bookings: does not concern it, it only reads
- rooms: does not concern it, it only reads
- set_hours: does not concern it, it touches no booking
- set_gap: does not concern it, it touches no booking
- set_quota: does not concern it, it touches no booking
- free: started bookings still count
- messages: does not concern it, it only reads
- waiting: does not concern it, it only reads
- cancel_waiting: does not concern it, a waiting request is no booking
- block: leaves started bookings, also those that overlap the block
- unblock: does not concern it, it touches no booking
- blocks: does not concern it, it only reads
- find: started bookings still count
- confirm: `past` for a started booking
- set_confirm: does not concern it, it touches no booking
- usage: started bookings still count
- rename_person: renames the person of started bookings too; that neither cancels, moves nor swaps them
- plan: started bookings are listed

### waiting-expires
A waiting request whose start is before the present time ends, without a message. It happens with the `now` that passes its start, before the waiting requests are tried. One that starts exactly at the present time keeps waiting.

### waiting-tried (standing)
After every accepted command, all waiting requests are tried once, in the order of their numbers, lowest first. Each that can then be booked under all rules of `book`, given the ones booked before it, becomes a normal booking with the next booking number and ends as a waiting request; the others keep waiting. The booking is like any other (it can be listed, moved and cancelled, and belongs to no series) and its person gets `booked` (see `notify`). The answer of the command does not mention this: all its fields show the state before the waiting requests are tried. A refused command tries nothing.
- add_room: tries them
- join: tries them
- remove_room: tries them, after the room is gone with its requests; the removed bookings, started or not, free their persons' minutes
- book: tries them, also when it has just made a waiting request
- book_series: tries them, after the whole series is booked
- move: tries them, the old time may now be free
- swap: tries them, after both bookings have their new places; the old places may now be free
- cancel: tries them, the time and the person's minutes are now free
- cancel_series: tries them, after all its bookings are cancelled
- bookings: tries them after answering
- rooms: tries them after answering
- set_hours: tries them under the new hours
- set_gap: tries them under the new gap
- set_quota: tries them under the new quota
- free: tries them after answering
- messages: tries them after answering
- waiting: tries them after answering
- cancel_waiting: tries them; the cancelled request has ended and is not tried
- block: tries them, after the block is made and its bookings are cancelled
- unblock: tries them, the blocked time may now be free
- blocks: tries them after answering
- find: tries them after answering
- now: tries them under the new present time, after the requests that start before it have ended and the unconfirmed bookings are cancelled; a booking made so is unconfirmed and stays at least until the next `now`
- confirm: tries them
- set_confirm: tries them
- usage: tries them after answering
- rename_person: tries them, under the new name, with the bookings and quota of the merged person
- plan: tries them after answering

### free-follows-rules (standing)
Every rule about when a booking is possible, also one added later, counts for `free`: a time that `book` without `wait` would refuse for such a rule is in no stretch of `free`. Rules about people (persons, seats, the number who come) do not count; `free` takes neither `people` nor `person` and ignores them. A command that adds or changes such a rule must show it in `free`.
- add_room: does not concern it, it sets no rule about times (a new room has gap 0)
- join: sets no rule about times itself; the bookings and blocks of the rooms in the way of the new room close time in its `free` from the start
- remove_room: does not concern it, it sets no rule about times; a removed room is `unknown_room` in `free`
- book: its `past`, `outside_hours`, `blocked` and `taken` count for `free`; `too_small` and `over_quota` are about people and do not
- book_series: its refusals are those of `book` for each of its times; it sets no further rule about times
- move: does not concern it, its own rules are those of `book`; `free` counts every booking, none as being moved
- swap: does not concern it, its rules are those of `book`; `free` counts every booking, none as being swapped
- cancel: what it cancels blocks no time in `free`
- cancel_series: what it cancels blocks no time in `free`
- bookings: does not concern it, it only reads
- rooms: does not concern it, it only reads
- set_hours: the hours in force limit `free`
- set_gap: the gap in force of the room widens what each booking and block closes in its `free`, and, where it is the larger one, in the `free` of the rooms in its way
- set_quota: its quota is a rule about persons and does not count for `free`
- free: is the command the rule is about
- messages: does not concern it, it only reads and sets no rule about times
- waiting: does not concern it, it only reads; waiting requests block no time in `free`
- cancel_waiting: does not concern it, a waiting request blocks no time in `free`
- block: its blocks count for `free`: no stretch reaches into a block or the gap around it
- unblock: what it ends closes no time in `free` any more
- blocks: does not concern it, it only reads
- find: finds only times that lie in a stretch of `free` of the found room, so every rule that counts for `free` counts for it
- now: no stretch of `free` starts before the present time
- confirm: does not concern it, confirmation is no rule about when a booking is possible
- set_confirm: sets no rule about when a booking is possible: also a time that the next `now` would cancel is in `free`
- usage: does not concern it, it only reads and sets no rule about times
- rename_person: does not concern it, it sets no rule about times
- plan: does not concern it, it only reads and sets no rule about times

### minutes (standing)
Every command that gives bookings a place and time answers, besides its other fields, with `minutes`, a whole number (counted before the waiting requests are tried, see `waiting-tried`): take the persons of the bookings it has just placed, each person once (names compared exactly as given), and add up `end - start` of all bookings these persons then have, over all rooms and all times, as things stand after the command. Cancelled bookings do not count; bookings outside the opening hours do. Each booking counts its length once, whatever its `people`, also when bookings of one person run at the same time in different rooms. The answer has one total, not one per person or booking.
- add_room: does not concern it, it places no booking
- join: does not concern it, it places no booking
- remove_room: does not concern it, it places no booking (it only cancels)
- book: answers `minutes` for the person of the new booking; a waiting request places no booking, so then there is no `minutes`
- book_series: answers `minutes` for the person of the series, after all its bookings are made
- move: answers `minutes` for the person of the moved booking
- swap: answers one `minutes` for the persons of both bookings, each person once
- cancel: does not concern it, it places no booking
- cancel_series: does not concern it, it places no booking
- bookings: does not concern it, it only reads
- rooms: does not concern it, it only reads
- set_hours: does not concern it, it places no booking
- set_gap: does not concern it, it places no booking; its request field `minutes` is the gap, and its answer has no `minutes`
- set_quota: does not concern it, it places no booking; its request field `minutes` is the quota, and its answer has no `minutes`
- free: does not concern it, it places no booking
- messages: does not concern it, it places no booking
- waiting: does not concern it, it places no booking
- cancel_waiting: does not concern it, it places no booking
- block: does not concern it, it places no booking (it only cancels)
- unblock: does not concern it, it places no booking
- blocks: does not concern it, it places no booking
- find: does not concern it, it places no booking; its request field `minutes` is the length looked for, and its answer has no `minutes`
- now: does not concern it, it places no booking (it only cancels); bookings that have started still count in `minutes`
- confirm: does not concern it, it places no booking
- set_confirm: does not concern it, it places no booking; its request field `minutes` is the time to confirm in, and its answer has no `minutes`
- usage: does not concern it, it places no booking; the `minutes` in its entries are those a room is booked (see `usage`), not this field
- rename_person: does not concern it, it places no booking; later `minutes` count the bookings of the merged person together
- plan: does not concern it, it places no booking

### new-room-name (standing)
Whenever a command makes a room, blanks (all white space) around its name are dropped; a name then empty or longer than 12 characters is `bad_value`. The trimmed name is the room's name, also for `exists`. Commands that only refer to a room take the name exactly as given.
- add_room: makes a room, the rule applies
- join: makes a room, the rule applies to `room`; the names in `parts` refer to rooms and are taken exactly as given
- remove_room: does not concern it, it makes no room and takes `room` exactly as given
- book: does not concern it, it makes no room
- book_series: does not concern it, it makes no room and takes `room` exactly as given
- move: does not concern it, it makes no room and takes `room` exactly as given
- swap: does not concern it, it makes no room and takes none
- cancel: does not concern it, it makes no room
- cancel_series: does not concern it, it makes no room
- bookings: does not concern it, it makes no room
- rooms: does not concern it, it makes no room
- set_hours: does not concern it, it makes no room
- set_gap: does not concern it, it makes no room and takes `room` exactly as given
- set_quota: does not concern it, it makes no room
- free: does not concern it, it makes no room and takes `room` exactly as given
- messages: does not concern it, it makes no room
- waiting: does not concern it, it makes no room and takes `room` exactly as given
- cancel_waiting: does not concern it, it makes no room
- block: does not concern it, it makes no room and takes `room` exactly as given
- unblock: does not concern it, it makes no room
- blocks: does not concern it, it makes no room and takes `room` exactly as given
- find: does not concern it, it makes no room and takes none
- now: does not concern it, it makes no room
- confirm: does not concern it, it makes no room
- set_confirm: does not concern it, it makes no room
- usage: does not concern it, it makes no room and takes none
- rename_person: does not concern it, it makes no room; `name` is a person's name and is not trimmed
- plan: does not concern it, it makes no room and takes none

### first (standing)
Every command that only reads and whose answer has a list can carry `first`, a whole number of at least 1, otherwise `bad_value`. The list then holds only its first so many entries (all, if there are fewer); all else in the answer stays the same. Other commands ignore `first` as a limit; `swap` uses a field of this name for a booking number. (Changed: swapping added that field.)
- add_room: does not concern it, it writes
- join: does not concern it, it writes
- remove_room: does not concern it, it writes
- book: does not concern it, it writes
- book_series: does not concern it, it writes
- move: does not concern it, it writes
- swap: does not concern it, it writes; its field `first` is a booking number (see `swap`), no list limit
- cancel: does not concern it, it writes
- cancel_series: does not concern it, it writes
- bookings: limits `bookings`, after sorting
- rooms: limits `rooms`, after sorting
- set_hours: does not concern it, it writes
- set_gap: does not concern it, it writes
- set_quota: does not concern it, it writes
- free: limits `free`, after sorting
- messages: limits `messages`, after ordering, so it keeps the oldest
- waiting: limits `waiting`, after ordering, so it keeps the highest numbers
- cancel_waiting: does not concern it, it writes
- block: does not concern it, it writes
- unblock: does not concern it, it writes
- blocks: limits `blocks`, after ordering, so it keeps the highest numbers
- find: does not concern it, it only reads but its answer has no list; `first` is ignored, whatever its value
- now: does not concern it, it writes
- confirm: does not concern it, it writes
- set_confirm: does not concern it, it writes
- usage: limits `rooms`, after ordering
- rename_person: does not concern it, it writes
- plan: limits `bookings`, after sorting

### numbered-lists (standing)
A list of things that have a number begins with the highest number, unless the requirement of that list names another order.
- add_room: does not concern it, no list
- join: does not concern it, no list
- remove_room: does not concern it, no list
- book: does not concern it, no list
- book_series: its requirement names another order for `bookings`, by time, so the lowest number first
- move: does not concern it, no list
- swap: does not concern it, no list
- cancel: does not concern it, no list
- cancel_series: does not concern it, no list
- bookings: its requirement names another order, by `start`
- rooms: does not concern it, rooms have no number; see `room-lists`
- set_hours: does not concern it, no list
- set_gap: does not concern it, no list
- set_quota: does not concern it, no list
- free: does not concern it, free stretches have no number; its requirement orders them by `start`
- messages: its requirement names another order, oldest first; messages have no number of their own
- waiting: `waiting` begins with the highest number, its requirement names no other order
- cancel_waiting: does not concern it, no list
- block: does not concern it, no list
- unblock: does not concern it, no list
- blocks: `blocks` begins with the highest number, its requirement names no other order
- find: does not concern it, no list
- now: does not concern it, no list
- confirm: does not concern it, no list
- set_confirm: does not concern it, no list
- usage: does not concern it, rooms have no number; see `room-lists`
- rename_person: does not concern it, no list
- plan: its requirement names another order, by `start`, then by room

### room-lists (standing)
Every list of rooms in any answer is sorted by seats, the most first, and rooms with equally many seats by name (plain text order by character code, so `Z` comes before `a`). (Changed: blocks and big rooms turned the order by seats around; it was the smallest first.)
- add_room: does not concern it, no list
- join: does not concern it, no list in its answer (the order of `parts` in the request has no effect)
- remove_room: does not concern it, no list
- book: does not concern it, no list
- book_series: does not concern it, its list holds booking numbers
- move: does not concern it, no list
- swap: does not concern it, no list
- cancel: does not concern it, no list
- cancel_series: does not concern it, no list
- bookings: does not concern it, it lists bookings
- rooms: `rooms` is sorted so
- set_hours: does not concern it, no list
- set_gap: does not concern it, no list
- set_quota: does not concern it, no list
- free: does not concern it, it lists times
- messages: does not concern it, it lists messages
- waiting: does not concern it, it lists waiting requests
- cancel_waiting: does not concern it, no list
- block: does not concern it, no list
- unblock: does not concern it, no list
- blocks: does not concern it, it lists blocks
- find: answers no list, but among several possible rooms it takes the first in this order (see `find`)
- now: does not concern it, no list
- confirm: does not concern it, no list
- set_confirm: does not concern it, no list
- usage: `rooms` is sorted so (by seats and name, not by the minutes)
- rename_person: does not concern it, no list
- plan: lists bookings, not rooms; those with the same `start` are in the order of their rooms here

### in-the-way (standing)
Whoever uses a joined room uses its parts, and the other way round. Two rooms are in each other's way when they are the same, when one is a part of the other, or when they have a part in common. (Two parts of one joined room are not in each other's way; neither are joined rooms without a common part.) A booking or a block in one room counts for all rooms that are in its way: nothing overlapping can be booked there (`taken` or `blocked`), a new block also cancels the overlapping bookings of those rooms (not the started ones, see `started-stays`), and between a booking and a booking or block of another room in its way the larger gap of the two is kept (see `gap`). Lists of what was booked for a room (`bookings`, `waiting`, `blocks`) hold only what was booked for exactly that room. What a later requirement makes use a room follows this too. Quotas and `minutes` count each booking once, in the one room it was made for. The exception is `usage`, which counts a booking of a joined room for it and for its parts, but a booking of a part not for the joined room. (Changed: usage added the exception.)
- add_room: does not concern it, a new unjoined room is in the way of no other room
- join: makes rooms be in each other's way; it books and blocks nothing
- remove_room: a removed part takes its joined rooms with it; their bookings and blocks count no longer anywhere
- book: refuses with `blocked` or `taken` also for the rooms in the way; with `wait` a `taken` of another room makes a waiting request too
- book_series: as `book`, for each of its bookings
- move: the rules of `book` for the new room and the rooms in its way; the moved booking's old place is no obstacle
- swap: the rules of `book` for both new places, also towards each other when their rooms are in each other's way
- cancel: the cancelled booking counts no longer for any room
- cancel_series: the cancelled bookings count no longer for any room
- bookings: lists only the bookings of exactly that room
- rooms: does not concern it, it lists all rooms with their seats
- set_hours: does not concern it, the hours hold for all rooms alike
- set_gap: sets the gap of exactly that room, which also counts towards rooms in its way when it is the larger
- set_quota: does not concern it, a quota is about persons
- free: leaves out the bookings and blocks (each with the larger gap) of all rooms in the way
- messages: does not concern it, a message names the room of the booking
- waiting: lists only the requests for exactly that room
- cancel_waiting: does not concern it, a waiting request uses no room
- block: closes all rooms in the way and cancels their overlapping bookings that have not started
- unblock: what it ends closes none of those rooms any more
- blocks: lists only the blocks of exactly that room
- find: finds only times free by these rules
- now: does not concern it, the present time is the same for all rooms; it cancels each unconfirmed booking by that booking's own start
- confirm: does not concern it, it confirms the one booking named
- set_confirm: does not concern it, the setting holds for all rooms alike
- usage: counts a booking of a joined room also for its parts, but not the other way round (see `usage`)
- rename_person: does not concern it, it touches no room
- plan: lists each booking once, under exactly the room it was made for or moved to

### confirm-again (standing)
A booking that gets a new place or time by any command, also one added later, is unconfirmed afterwards and must be confirmed again. A new place or time means another room, `start` or `end` than before; a command that leaves all three as they were keeps the confirmation. A refused command changes no confirmation. It holds also while no confirmation is needed.
- add_room: does not concern it, it touches no booking
- join: does not concern it, it touches no booking
- remove_room: does not concern it, it only removes bookings
- book: makes an unconfirmed booking
- book_series: makes unconfirmed bookings
- move: unconfirms the moved booking, unless room, `start` and `end` stay the same
- swap: unconfirms both bookings, each gets another room or time
- cancel: does not concern it, it only removes
- cancel_series: does not concern it, it only removes
- bookings: does not concern it, it only reads
- rooms: does not concern it, it only reads
- set_hours: does not concern it, bookings stay as they are
- set_gap: does not concern it, bookings stay as they are
- set_quota: does not concern it, bookings stay as they are
- free: does not concern it, it only reads
- messages: does not concern it, it only reads
- waiting: does not concern it, it only reads
- cancel_waiting: does not concern it, a waiting request is no booking
- block: does not concern it, it only cancels; the bookings it leaves keep their place, time and confirmation
- unblock: does not concern it, it touches no booking
- blocks: does not concern it, it only reads
- find: does not concern it, it only reads
- now: does not concern it, it puts no booking to a place or time
- confirm: confirms; changes no place or time
- set_confirm: does not concern it, it touches no booking
- usage: does not concern it, it only reads
- rename_person: does not concern it, no booking gets another room or time, so confirmations stay
- plan: does not concern it, it only reads; it shows `false` after a new place or time

### error-order (standing)
When several errors apply, the answer is the one first in: `unknown_command`, `bad_value`, `unknown_room`, `unknown_booking`, `unknown_series`, `unknown_waiting`, `unknown_block`, `exists`, `past`, `too_small`, `outside_hours`, `blocked`, `over_quota`, `taken`, `nothing_free`. A later requirement that adds an error says where it stands. (Changed: `too_small` came with seats, directly after `exists`. Changed: `outside_hours` came with opening hours, directly after `too_small`. Changed: `unknown_series` came with series, directly after `unknown_booking`. Changed: `over_quota` came with quotas, directly before `taken`. Changed: `unknown_waiting` came with waiting, directly after `unknown_series`. Changed: blocking added `unknown_block`, directly after `unknown_waiting`, and `blocked`, directly after `outside_hours`. Changed: finding added `nothing_free`, the very last. Joining added no error. Changed: the present time added `past`, directly before `too_small`.)
- add_room: `bad_value` (name, seats), then `exists`
- join: `bad_value` (name of the new room; fewer than two different parts; a part that is a joined room), then `unknown_room` (a part), then `exists`
- remove_room: only `unknown_room`
- book: `bad_value` (times, people), then `unknown_room`, then `past`, then `too_small`, then `outside_hours`, then `blocked`, then `over_quota`, then `taken` (with `wait`, `taken` makes a waiting request instead)
- book_series: `bad_value` (times, people, `every`, `times`), then `unknown_room`, then for the first of its bookings that is refused: `past`, `too_small`, `outside_hours`, `blocked`, `over_quota` or `taken`
- move: `bad_value` (times), then `unknown_room`, then `unknown_booking`, then `past` (the booking has started, or the new time has), then `too_small`, then `outside_hours`, then `blocked`, then `over_quota`, then `taken`
- swap: `bad_value` (the same booking twice), then `unknown_booking`, then `past`, `too_small`, `outside_hours`, `blocked`, `over_quota`, `taken`: the first of these that applies to either booking or new place
- cancel: `unknown_booking`, then `past`
- cancel_series: only `unknown_series`
- bookings: `bad_value` (`first`), then `unknown_room`
- rooms: only `bad_value` (`first`)
- set_hours: only `bad_value` (open, close)
- set_gap: `bad_value` (minutes), then `unknown_room`
- set_quota: only `bad_value` (minutes)
- free: `bad_value` (`day`, `first`), then `unknown_room`
- messages: only `bad_value` (`first`)
- waiting: `bad_value` (`first`), then `unknown_room`
- cancel_waiting: only `unknown_waiting`
- block: `bad_value` (times), then `unknown_room`, then `past`
- unblock: only `unknown_block`
- blocks: `bad_value` (`first`), then `unknown_room`
- find: `bad_value` (`day`, `people`, `minutes`), then `nothing_free`
- now: only `bad_value` (`time`)
- confirm: `unknown_booking`, then `past`
- set_confirm: only `bad_value` (`minutes`)
- usage: only `bad_value` (`week`, `first`)
- rename_person: no error of its own, it is never refused
- plan: `bad_value` (`day`, `first`)

### within-hours (standing)
No command may put a booking to a time outside the opening hours then in force. A time from `start` to `end` is allowed only if it lies within one day `d` and within its hours: `d * 1440 + open <= start` and `end <= d * 1440 + close`. So a booking that ends exactly at the end of its day (`end` = `(d + 1) * 1440`) lies within that day. Otherwise the command is refused with `outside_hours`. Bookings that exist when the hours change stay as they are.
- add_room: does not concern it, it puts no booking
- join: does not concern it, it puts no booking
- remove_room: does not concern it, it only removes bookings, also ones outside the hours
- book: refuses such a time with `outside_hours`
- book_series: refuses the whole series with `outside_hours` if this is the error of the first booking refused
- move: refuses such a new time with `outside_hours`
- swap: refuses with `outside_hours` if either new place is not within the hours
- cancel: does not concern it, it only removes a booking, also one outside the hours
- cancel_series: does not concern it, it only removes bookings, also ones outside the hours
- bookings: does not concern it, it only reads, and lists also bookings outside the hours
- rooms: does not concern it, it only reads
- set_hours: does not concern it, it moves no booking; existing ones stay
- set_gap: does not concern it, it puts no booking; the gap is no rule about opening hours
- set_quota: does not concern it, it puts no booking
- free: puts no booking; `free` holds only times within the hours of the asked day
- messages: does not concern it, it only reads; a message may show a time now outside the hours
- waiting: does not concern it, it only reads, and lists also requests outside the hours
- cancel_waiting: does not concern it, it puts no booking
- block: puts no booking; a block is no booking and may lie anywhere in time, also over several days and outside the hours
- unblock: does not concern it, it puts no booking
- blocks: does not concern it, it only reads
- find: puts no booking; the time it finds lies within the hours of the asked day
- now: does not concern it, it puts no booking
- confirm: does not concern it, it puts no booking; also a booking outside the hours can be confirmed
- set_confirm: does not concern it, it puts no booking
- usage: does not concern it, it only reads; bookings outside the hours count
- rename_person: does not concern it, it puts no booking
- plan: does not concern it, it only reads, and lists also bookings outside the hours

### blocks-close (standing)
No command may put a booking to a room and time that overlaps a block of that room or of a room in its way (see `in-the-way`) or comes closer to it than the gap (`start < block.end + g` and `block.start < end + g`, with `g` the gap that counts, see `gap`); otherwise the command is refused with `blocked`. A booking that had started when a block was made stays, though it overlaps it (see `started-stays`). Exactly `g` minutes between them are allowed, so touching a block is allowed only while `g` is 0. A booking that was there when the block was made and only comes closer than the gap stays too. (Changed: joined rooms added the blocks of rooms in the way. Changed: blocks and big rooms added the gap; before, touching was always allowed.)
- add_room: does not concern it, it puts no booking
- join: does not concern it, it puts no booking; blocks of its parts close the new room too
- remove_room: does not concern it, it puts no booking; the room's blocks end
- book: refuses with `blocked`, also with `wait` (no waiting request is made)
- book_series: refuses the whole series with `blocked` if this is the error of the first booking refused
- move: refuses such a new time with `blocked`, by the blocks of the new room and of the rooms in its way
- swap: refuses with `blocked` if either new place overlaps a block or is closer to it than the gap (possible for a booking that a block or a later `set_gap` left closer than the gap)
- cancel: does not concern it, it only removes a booking
- cancel_series: does not concern it, it only removes bookings
- bookings: does not concern it, it only reads
- rooms: does not concern it, it only reads
- set_hours: does not concern it, it puts no booking
- set_gap: puts no booking; the gap it sets widens what blocks close; existing bookings stay
- set_quota: does not concern it, it puts no booking
- free: puts no booking; `free` leaves out the blocks of the room and of the rooms in its way, with the gap around them
- messages: does not concern it, it only reads
- waiting: does not concern it, it only reads
- cancel_waiting: does not concern it, it puts no booking
- block: cancels the bookings, of the room and of the rooms in its way, that would overlap the new block; only one that has started stays in it
- unblock: does not concern it, it puts no booking; the waiting requests tried after it may be booked into the freed time
- blocks: does not concern it, it only reads
- find: puts no booking; the time it finds keeps the gap to every block of the found room and of the rooms in its way
- now: does not concern it, it puts no booking; blocks do not end by their time passing
- confirm: does not concern it, it puts no booking
- set_confirm: does not concern it, it puts no booking
- usage: does not concern it, it only reads; blocked time is not booked time
- rename_person: does not concern it, it puts no booking
- plan: does not concern it, it only reads; blocks are not listed

### gap (standing)
No command may put a booking to a room and time that leaves less than the gap between it and another booking or a block of that room, or of a room in its way (see `in-the-way`), before or after; otherwise the command is refused, with `taken` for a booking and with `blocked` for a block (see `blocks-close`; if both, `blocked` by `error-order`). With gap `g`, a time from `start` to `end` is too close to another booking if `start < other.end + g` and `other.start < end + g`; exactly `g` minutes between them are allowed. The gap counts in minutes from day 0, so also between bookings on two days (one ending at 1440 and one starting at 1440 have 0 minutes between them). It is only towards bookings and blocks: none is needed to the opening or closing time or to the present time. Towards a booking or block of the same room it is that room's gap; towards one of another room in its way it is the larger of the two rooms' gaps (the room the booking is put into and the other one; the gaps of further rooms, like a shared part, do not matter). It is the gap in force then. Bookings that are already closer stay; `block` cancels only bookings that overlap it. (Changed: joined rooms added the other rooms and the larger gap. Changed: blocks and big rooms added the gap towards blocks.)
- add_room: does not concern it, it puts no booking (the new room's gap is 0)
- join: does not concern it, it puts no booking (the new room's gap is 0); existing bookings of its parts stay as they are
- remove_room: does not concern it, it puts no booking; the room's gap ends with it
- book: refuses such a time with `taken` or `blocked`; with `wait`, `taken` makes a waiting request, which is booked only once the gap allows it, `blocked` does not
- book_series: refuses with `blocked` by a block, and with `taken`, also when two bookings of the series itself are too close (possible with a long gap)
- move: refuses such a new time with `taken` or `blocked`, by the gap of the new room or the larger one; the moved booking itself does not count
- swap: refuses with `blocked` if either new place is too close to a block, and with `taken` if it is too close to a booking staying in that room or in a room in its way, or the two new places are too close to each other
- cancel: does not concern it, it only removes a booking
- cancel_series: does not concern it, it only removes bookings
- bookings: does not concern it, it only reads
- rooms: does not concern it, it only reads; it does not show the gap
- set_hours: does not concern it, it puts no booking
- set_gap: does not concern it, it puts no booking; existing ones stay
- set_quota: does not concern it, it puts no booking
- free: puts no booking; `free` leaves the gap before and after every booking and block of the room and of the rooms in its way
- messages: does not concern it, it only reads
- waiting: does not concern it, it only reads
- cancel_waiting: does not concern it, it puts no booking
- block: puts no booking; it cancels only bookings that overlap it and have not started, those closer than the gap stay
- unblock: does not concern it, it puts no booking
- blocks: does not concern it, it only reads
- find: puts no booking; the time it finds keeps the gap to every booking and block of the found room and of the rooms in its way
- now: does not concern it, it puts no booking
- confirm: does not concern it, it puts no booking
- set_confirm: does not concern it, it puts no booking
- usage: does not concern it, it only reads; the gap is not booked time
- rename_person: does not concern it, it puts no booking
- plan: does not concern it, it only reads

### quota (standing)
No command may create or move a booking so that its person then has more minutes than their quota (see `set-quota`) in the week of that booking (see `day-and-week`); otherwise the command is refused with `over_quota`. Exactly the quota is allowed. The minutes are the sum of `end - start` of all bookings of the person in that week, over all rooms, the new or moved one included at its new time (a moved booking does not also count with its old time). Cancelled bookings do not count; bookings outside the opening hours do; `people` does not matter. Only the week the booking is put into is checked, against the quota in force then. A person without a quota has no limit. So a person over a lowered quota can get no new booking in that week, and a move into it (or within it, also to the same or a shorter time) is refused unless the week's total afterwards is within the quota.
- add_room: does not concern it, it places no booking
- join: does not concern it, it places no booking
- remove_room: creates and moves no booking; what it removes, started or not, frees its minutes
- book: refuses with `over_quota`
- book_series: each booking is checked against its own week, counting the earlier ones of the series; refuses the whole series with `over_quota` if this is the error of the first booking refused
- move: refuses with `over_quota`, by the week of the new time and the person of the booking
- swap: refuses with `over_quota`, checking for each of the two its person in the week of its new time, with both bookings at their new times
- cancel: does not concern it, it only removes a booking, which frees its minutes
- cancel_series: does not concern it, it only removes bookings, which frees their minutes
- bookings: does not concern it, it only reads
- rooms: does not concern it, it only reads
- set_hours: does not concern it, it creates and moves no booking
- set_gap: does not concern it, it creates and moves no booking
- set_quota: sets the quota; creates and moves no booking, existing ones stay
- free: creates and moves no booking; `free` ignores quotas (see `free-follows-rules`)
- messages: does not concern it, it only reads
- waiting: does not concern it, it only reads; waiting requests do not count for a quota
- cancel_waiting: does not concern it, it creates and moves no booking
- block: creates and moves no booking; what it cancels frees its minutes
- unblock: does not concern it, it creates and moves no booking
- blocks: does not concern it, it only reads
- find: creates and moves no booking; it ignores quotas
- now: creates and moves no booking; what it cancels frees its minutes; bookings that have started still count
- confirm: does not concern it, it creates and moves no booking
- set_confirm: does not concern it, it creates and moves no booking
- usage: does not concern it, it only reads; it ignores quotas
- rename_person: creates and moves no booking, so it is never `over_quota`; a merged person can be over the quota, the bookings stay
- plan: does not concern it, it only reads

### before (standing)
Every command whose name begins with `set_` answers with `before`, the value that was valid until then (before this command changed it).
- add_room: does not concern it, its name does not begin with `set_`
- join: does not concern it, its name does not begin with `set_`
- remove_room: does not concern it, its name does not begin with `set_`
- book: does not concern it, its name does not begin with `set_`
- book_series: does not concern it, its name does not begin with `set_`
- move: does not concern it, its name does not begin with `set_`
- swap: does not concern it, its name does not begin with `set_`
- cancel: does not concern it, its name does not begin with `set_`
- cancel_series: does not concern it, its name does not begin with `set_`
- bookings: does not concern it, its name does not begin with `set_`
- rooms: does not concern it, its name does not begin with `set_`
- set_hours: `before` is `{"open", "close"}`, at first `{"open": 0, "close": 1440}`
- set_gap: `before` is the gap of that room until then, a whole number, at first 0
- set_quota: `before` is the quota of that person until then, a whole number or `null`, at first `null`
- free: does not concern it, its name does not begin with `set_`
- messages: does not concern it, its name does not begin with `set_`
- waiting: does not concern it, its name does not begin with `set_`
- cancel_waiting: does not concern it, its name does not begin with `set_`
- block: does not concern it, its name does not begin with `set_`
- unblock: does not concern it, its name does not begin with `set_`
- blocks: does not concern it, its name does not begin with `set_`
- find: does not concern it, its name does not begin with `set_`
- now: does not concern it, its name does not begin with `set_`
- confirm: does not concern it, its name does not begin with `set_`
- set_confirm: `before` is the minutes until then, a whole number or `null`, at first `null`
- usage: does not concern it, its name does not begin with `set_`
- rename_person: does not concern it, its name does not begin with `set_`
- plan: does not concern it, its name does not begin with `set_`

### day-and-week (standing)
Wherever a command takes a field `day` or `week`, it is a whole number of at least 0, otherwise `bad_value` (also when given as `null`). It can be left out: then it is the day, or week, of the present time. The present time is told by `now` and is 0 at the start, so the day is then `time // 1440` and the week `time // 10080`. Week `w` is day `7 * w` to `7 * w + 6`: week 0 is day 0 to 6, week 1 day 7 to 13, and so on. Only `free`, `find` and `plan` take `day`, only `usage` takes `week`. (Changed: the day plan takes `day` too. Changed: usage takes `week`. Changed: quotas said which days make a week. Changed: finding takes `day` too. Changed: `now` lets the present time move; it was always 0.)
- add_room: does not concern it, it takes no `day` or `week`
- join: does not concern it, it takes no `day` or `week`
- remove_room: does not concern it, it takes no `day` or `week`
- book: does not concern it, it takes no `day` or `week` (its times are minutes from day 0)
- book_series: does not concern it, it takes no `day` or `week` (`every` is a number of days, not a `day`)
- move: does not concern it, it takes no `day` or `week` (its times are minutes from day 0)
- swap: does not concern it, it takes no `day` or `week`
- cancel: does not concern it, it takes no `day` or `week`
- cancel_series: does not concern it, it takes no `day` or `week`
- bookings: does not concern it, it takes no `day` or `week`
- rooms: does not concern it, it takes no `day` or `week`
- set_hours: does not concern it, the hours hold for every day
- set_gap: does not concern it, it takes no `day` or `week`; the gap holds at all times
- set_quota: does not concern it, it takes no `day` or `week`; the quota holds for every week
- free: takes `day`
- messages: does not concern it, it takes no `day` or `week`
- waiting: does not concern it, it takes no `day` or `week`
- cancel_waiting: does not concern it, it takes no `day` or `week`
- block: does not concern it, it takes no `day` or `week` (its times are minutes from day 0)
- unblock: does not concern it, it takes no `day` or `week`
- blocks: does not concern it, it takes no `day` or `week`
- find: takes `day`
- now: does not concern it, it takes no `day` or `week`; it sets the present time, which gives their defaults
- confirm: does not concern it, it takes no `day` or `week`
- set_confirm: does not concern it, it takes no `day` or `week`
- usage: takes `week`
- rename_person: does not concern it, it takes no `day` or `week`
- plan: takes `day`

### notify (standing)
Whenever a command creates, moves or ends a booking, the booking's person gets one message for that booking: `kind` is `booked` (created), `moved` or `cancelled` (ended), `booking` its number, and `room`, `start`, `end` what the booking has afterwards (for `cancelled`: had last). One command that affects several bookings sends one message for each, in the order of the booking numbers, lowest first, also across persons and kinds. A message never changes later; `rename_person` only changes under which name it is listed. A refused command sends nothing. The one exception: `remove_room` removes started bookings without a message (see `started-stays`). (Changed: the present time added that.) A booking made from a waiting request (see `waiting-tried`) is created by the accepted command after which it is made: its person gets `booked`, after the messages of the command itself. (Changed: waiting added such bookings. Changed: confirming lets `now` cancel bookings. Changed: renaming moves messages to another name.)
- add_room: does not concern it, it changes no booking
- join: does not concern it, it changes no booking
- remove_room: sends `cancelled` for each booking that has not started of the room and of the joined rooms removed with it (all in one order of booking numbers), with the room and time it had; none for started bookings, its waiting requests or blocks
- book: sends `booked` to the person of the new booking
- book_series: sends `booked` for each booking of the series to its person
- move: sends `moved` to the person of the booking, with the new room and time; also if both stay as they were
- swap: sends `moved` for each of the two to its person, with the new room and time, lowest booking number first
- cancel: sends `cancelled` to the person of the booking, with the room and time it had
- cancel_series: sends `cancelled` for each booking it cancels, with the room and time it had; none for those that have started
- bookings: does not concern it, it only reads
- rooms: does not concern it, it only reads
- set_hours: does not concern it, bookings stay as they are
- set_gap: does not concern it, bookings stay as they are
- set_quota: does not concern it, bookings stay as they are
- free: does not concern it, it only reads
- messages: does not concern it, it only reads; reading removes no message
- waiting: does not concern it, it only reads
- cancel_waiting: does not concern it, a waiting request is no booking; no message is sent for it
- block: sends `cancelled` for each booking it cancels, with the room and time it had; none for those that have started
- unblock: does not concern it, it changes no booking (cancelled bookings do not come back)
- blocks: does not concern it, it only reads
- find: does not concern it, it only reads
- now: sends `cancelled` for each booking it cancels (see `unconfirmed-cancelled`), with the room and time it had; no message for the waiting requests it ends
- confirm: sends no message, also for a booking confirmed already
- set_confirm: sends no message, it changes no booking
- usage: does not concern it, it only reads
- rename_person: sends no message, it creates, moves and ends no booking

## Design
- plan: does not concern it, it only reads

### modules
`main.py` does input and output. `messages.py` holds the `Mailbox` with the sent messages. `numbered.py` holds `Numbered`, numbered things of a room that can be ended, one by one or all of a room, and listed; `WaitingList` and `BlockList` are built on it. `blocks.py` holds the `BlockList` with the blocks. `waiting.py` holds the `WaitingList` with the waiting requests. `commands.py` holds the table `COMMANDS` and what is common to all commands (unknown command, `first`, the answer's shape, trying the waiting requests). `hotel.py` holds the state (with `Room`, also the joined ones) and one method per command. `values.py` holds `Refused`, `DAY`, `WEEK` and the shared checks. The present time is `Hotel._now`.

### adding-a-command
A command is a `Hotel` method, taking the request and returning the answer's fields, plus an entry in `COMMANDS`. A reading command with a list names it in `list_field`, which gives it `first`. A list of rooms is built with `hotel.room_list` (each entry the name and one more field), which gives it the order of `room-lists`; `hotel.in_room_order` gives that order wherever rooms are taken in turn. The order itself is told only by `hotel.room_rank`, which also sorts what is listed by room, like the bookings of equal start in `plan`. What a room owns is kept in `Room` or in a list by room name; `Hotel._discard` must end every such list (`end_room`), see `nothing-left-of-a-room`. A command that makes a room takes the name from `values.new_room_name` and adds it with `Hotel._add`; a room is forgotten with `Hotel._discard`. A method raises `Refused` in the order of `error-order`. New bookings are made with `Hotel._book`, which takes all of them at once and books all or none; a booking is ended with `Hotel._end_booking`. A command that puts a booking to a room or time (new or changed) goes through `_book` (new) or `_relocate` (existing bookings, one or several at once, as `move` and `swap`); both call `Hotel._check_placement`; `_relocate` also unconfirms each booking that gets another room or time (`Move.is_change`, see `confirm-again`). `_check_placement` checks `past`, `too_small`, `outside_hours`, `blocked`, `over_quota` and `taken` in that order, given the booking as wanted and `held`, all other bookings with their rooms as they will be (stored ones not being moved, from `_held_bookings`, plus the others the same command wants), which count for the quota and for `taken`. `_relocate` answers the first error in `PLACEMENT_ERRORS` among all new places. Rules about persons, like the quota, are checked there only. When a time in a room is possible is told only by `Hotel._passed` (the past), `Hours.window` (opening times), `Hotel._closed` (blocks with the gap) and `Room.occupied` (bookings with the gap), both widened by `Room.kept_clear`, which `_check_placement` and `Hotel._free_in` (for `free` and `find`) both read; a new rule about times goes there (or, if it fits neither, into both `_check_placement` and `_free_in`), so that `free-follows-rules` holds. Whether two rooms are in each other's way is told only by `Room.in_way_of`. A command takes its `day` from `values.day_asked`, its `week` from `values.week_asked`. Which rooms a booking counts for in `usage` is told only by `Room.counts_for`. Whether something starts in the past is told only by `Hotel._is_past` (`_refuse_past` to refuse it); a command that changes or ends an existing booking refuses or leaves out the started ones with it (see `started-stays`). `commands._carry_out` calls `Hotel.try_waiting` after every accepted command, so a command does nothing for `waiting-tried`; it books through `_book`, so all rules of a new booking hold. A command that creates, moves or ends bookings calls `Mailbox.send` once, after its last refusal, with one `Change` for every such booking (see `notify`); `remove_room` sends none for started bookings, which it does not end singly but drops with their room; the bookings made from waiting requests are sent by `_book`, one request at a time in ascending booking numbers, after the command's own messages. A command that puts a booking to a room or time answers `minutes` from `Hotel._minutes_of`, called with the placed bookings after they are stored. A person is only a name, kept in `Booking.person`, `Request.person`, the `Mailbox` (one list of all messages in the order sent, so that merged names keep that order) and `Hotel._quotas`; `rename_person` goes through all of them, and whatever else comes to be kept by person must be added there (see `renamed-everywhere`).
