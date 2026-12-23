# Statements

Commands so far: `add_room`, `join`, `remove_room`, `book`, `cancel`, `bookings`, `rooms`, `set_hours`, `move`, `swap`, `set_gap`, `free`, `messages`, `book_series`, `cancel_series`, `set_quota`, `waiting`, `cancel_waiting`, `block`, `unblock`, `blocks`, `find`, `now`, `confirm`, `set_confirm`, `usage`, `rename_person`, `plan`.

## The program

### protocol (standing)
Started with `python3 main.py`; reads one JSON object per line from standard input and writes one JSON object per line to standard output, the answer, before it reads the next line. Everything is kept in memory. Only the Python standard library.
- add_room, book, cancel, bookings, rooms, set_hours, move, set_gap: answered this way
- free: answered this way
- messages: answered this way
- book_series, cancel_series: answered this way
- set_quota: answered this way
- waiting, cancel_waiting: answered this way
- block, unblock, blocks: answered this way
- remove_room: answered this way
- swap: answered this way
- find: answered this way
- join: answered this way
- now: answered this way
- confirm, set_confirm: answered this way
- usage: answered this way
- rename_person: answered this way
- plan: answered this way

### answers (standing)
An accepted command answers `{"ok": true}` plus exactly the fields its statement names. A refused command answers `{"ok": false, "error": "<code>"}` and changes nothing at all (no booking number is used up, no booking, room or setting is altered, also not partly).
- add_room: no further field
- book: `booking`, `minutes` (`minutes` came with the requirement on moving, see `booked-minutes`)
- cancel: no further field
- bookings: `bookings`
- rooms: `rooms`
- set_hours: `before`
- move: `minutes`
- set_gap: `before`
- free: `free`
- messages: `messages`
- book_series: `series`, `bookings`, `minutes` (`minutes` because of `booked-minutes`)
- cancel_series: `cancelled`
- set_quota: `before`
- book with `wait` that has to wait: only `waiting` (requirement on waiting), see `waiting-requests`
- waiting: `waiting`
- cancel_waiting: no further field
- block: `block`
- unblock: no further field
- blocks: `blocks`
- remove_room: no further field
- swap: `minutes` (`minutes` because of `booked-minutes`)
- find: `room`, `start`
- join: no further field
- now: no further field
- confirm: no further field
- set_confirm: `before`
- usage: `rooms`
- rename_person: no further field
- plan: `bookings`

### assumed-input
It may be assumed that every command has the fields it needs, that names are text, those of persons (also the `name` of `rename_person`) not empty, `parts` is a list of names, and that JSON `true` is never given for a number. Fields a command does not use are ignored.

### error-order (standing)
When several errors apply, the answer is the first in this order: `unknown_command`, `bad_value`, `unknown_room`, `unknown_booking`, `unknown_series`, `unknown_waiting`, `unknown_block`, `exists`, `past`, `too_small`, `outside_hours`, `blocked`, `over_quota`, `taken`, `nothing_free`. Later requirements say where a new error stands in it. (`too_small` was added directly after `exists` with the requirement on seats, `outside_hours` directly after `too_small` with the requirement on opening hours, `unknown_series` directly after `unknown_booking` with the requirement on series, `over_quota` directly before `taken` with the requirement on quotas, `unknown_waiting` directly after `unknown_series` with the requirement on waiting, `unknown_block` directly after `unknown_waiting` and `blocked` directly after `outside_hours` with the requirement on blocking, `nothing_free` as the very last with the requirement on finding a time, `past` directly before `too_small` with the requirement on the clock.)
- add_room: `bad_value` (name, `seats`) before `exists`
- book: `bad_value` (times, `people`), then `unknown_room`, then `past`, then `too_small`, then `outside_hours`, then `blocked`, then `over_quota`, then `taken`
- cancel: `unknown_booking`, then `past`
- bookings: `bad_value` (`first`) before `unknown_room`
- rooms: only `bad_value` (`first`)
- set_hours: only `bad_value` (`open`, `close`)
- move: `bad_value` (times), then `unknown_room`, then `unknown_booking`, then `past` (the old or the new time), then `too_small`, then `outside_hours`, then `blocked`, then `over_quota`, then `taken`
- set_gap: `bad_value` (`minutes`), then `unknown_room`
- free: `bad_value` (`first`, `day`) before `unknown_room`
- messages: only `bad_value` (`first`)
- book_series: `bad_value` (times, `people`, `every`, `times`), then `unknown_room`, then the error of the first booking that is refused (`too_small`, `outside_hours`, `blocked`, `over_quota`, `taken`), see `book-series` (`past` comes before all of these: the first booking is the earliest)
- cancel_series: only `unknown_series`
- set_quota: only `bad_value` (`minutes`)
- book with `wait`: the same order; only `taken` turns into a waiting request
- waiting: `bad_value` (`first`) before `unknown_room`
- cancel_waiting: only `unknown_waiting`
- block: `bad_value` (times), then `unknown_room`, then `past`
- unblock: only `unknown_block`
- blocks: `bad_value` (`first`) before `unknown_room`
- remove_room: only `unknown_room`
- swap: `bad_value` (the same booking twice), then `unknown_booking` (either one), then `past` (either one), then `too_small`, `outside_hours`, `blocked`, `over_quota`, `taken`; an error earlier in this order wins, whichever of the two bookings it concerns, see `swap`
- find: `bad_value` (`people`, `minutes`, `day`), then `nothing_free`; it names no room, so never `unknown_room`
- join: `bad_value` (name, fewer than two different parts, a part that is joined), then `unknown_room` (a part), then `exists`, see `join`
- now: only `bad_value` (`time`)
- confirm: `unknown_booking`, then `past`
- set_confirm: only `bad_value` (`minutes`)
- usage: only `bad_value` (`week`, `first`)
- rename_person: never refused, it has no error of its own
- plan: only `bad_value` (`day`, `first`)

### unknown-command
A `do` that names no command is refused with `unknown_command`.

### whole-numbers (standing)
A whole number is a JSON number without fractional part; `600.0` counts and is kept and answered as `600`. Text, `null`, fractions, infinity are not.
- add_room: `seats`
- book: `start`, `end`, `people`
- cancel: `booking`; any value that is not the number of a booking is `unknown_booking`, never `bad_value`
- bookings: `first`
- rooms: `first`
- set_hours: `open`, `close`
- move: `booking` (as in cancel), `start`, `end`
- set_gap: `minutes`
- free: `day`, `first`
- messages: `first`; the numbers it answers are those of the bookings
- book_series: `start`, `end`, `people`, `every`, `times`
- cancel_series: `series`; any value that is not the number of a series with a booking left that has not started is `unknown_series`, never `bad_value`
- set_quota: `minutes`; here `null` is also accepted and means no limit, see `weekly-quota`
- waiting: `first`
- cancel_waiting: `waiting`; any value that is not the number of a waiting request that has not ended is `unknown_waiting`, never `bad_value`
- block: `start`, `end`
- unblock: `block`; any value that is not the number of a block that has not ended is `unknown_block`, never `bad_value`
- blocks: `first`
- remove_room: does not concern it, takes no number
- swap: `first`, `second` (booking numbers, as in cancel); only the same number twice is `bad_value`, see `swap`
- find: `people`, `minutes`, `day`
- join: does not concern it, takes no number
- now: `time`; also one smaller than the present time is `bad_value`, see `present-time`
- confirm: `booking` (as in cancel)
- set_confirm: `minutes`; `null` is also accepted and means no confirmation is needed, see `set-confirm`
- usage: `week`, `first`
- rename_person: does not concern it, takes no number
- plan: `day`, `first`

### times (standing)
Times are whole minutes counted from the beginning of day 0; a day has 1440 minutes. `start` is at least 0 and `end` greater than `start`, otherwise `bad_value`. Day D covers the minutes `D*1440` up to `(D+1)*1440`; the number of days has no upper limit. A booking must lie within one day, see `within-hours`. (Until the requirement on opening hours a span could cross days.)
- add_room: does not concern it, takes no time
- book: checks `start`, `end`
- cancel: does not concern it, takes no time
- bookings: does not concern it, takes no time; answers the stored times
- rooms: does not concern it, takes no time
- set_hours: does not concern it; `open` and `close` are minutes of a day, not times, see `opening-hours`
- move: checks `start`, `end`
- set_gap: does not concern it; `minutes` is a length, not a time
- free: takes a day, not a time; the `start` and `end` it answers are such times (minutes from the beginning of day 0, not of the asked day)
- messages: takes no time; answers the times as they were when the message was sent
- book_series: checks `start`, `end` of the first booking; the later ones are these plus whole days
- cancel_series: does not concern it, takes no time
- set_quota: does not concern it; `minutes` is a length, not a time
- waiting: takes no time; answers the requested times
- cancel_waiting: does not concern it, takes no time
- block: checks `start`, `end`; a block may span several days
- unblock: does not concern it, takes no time
- blocks: takes no time; answers the stored times
- remove_room: does not concern it, takes no time; it removes bookings and ends waiting requests and blocks whatever their times, also past ones and those outside the opening hours (started bookings without a message, changed with the requirement on the clock, see `past`)
- swap: takes no time; the times it gives the bookings are those of the other one
- find: takes a day and a length (`minutes`), not a time; the `start` it answers is such a time (minutes from the beginning of day 0)
- join: does not concern it, takes no time
- now: takes `time`, a moment in these minutes, at least the present time (so never negative)
- confirm: does not concern it, takes no time
- set_confirm: does not concern it; `minutes` is a length, not a time
- usage: takes a week, not a time; answers lengths in minutes
- rename_person: does not concern it, takes no time
- plan: takes a day, not a time; answers the stored times

### new-room-names (standing)
Whenever a command makes a room, blanks (all whitespace) around its name are dropped; a name then empty or longer than 12 characters is `bad_value`. Commands that only refer to a room take the name exactly as given, so `" blue "` there is `unknown_room`.
- add_room: makes a room, applies the rule
- book, bookings: do not make a room, name taken as given
- cancel: does not concern it, takes no room
- rooms: does not concern it, makes no room; answers the stored names
- set_hours: does not concern it, takes no room
- move: does not make a room, name taken as given
- set_gap: does not make a room, name taken as given
- free: does not make a room, name taken as given
- messages: does not concern it, takes no room; answers the stored names
- book_series: does not make a room, name taken as given
- cancel_series: does not concern it, takes no room
- set_quota: does not concern it, takes no room
- waiting: does not make a room, name taken as given
- cancel_waiting: does not concern it, takes no room
- block, blocks: do not make a room, name taken as given
- unblock: does not concern it, takes no room
- remove_room: does not make a room, name taken as given
- swap: does not concern it, takes no room
- find: does not concern it, takes no room; answers the stored name
- join: makes a room, applies the rule to `room`; the names in `parts` are taken as given
- now: does not concern it, takes no room
- confirm, set_confirm: do not concern them, they take no room
- usage: does not concern it, makes no room; answers the stored names
- rename_person: does not concern it, takes no room; `name` is a person's, taken as given
- plan: does not concern it, makes no room; answers the stored names

### known-rooms (standing)
A command that refers to a room that does not exist is refused with `unknown_room`.
- add_room: does not concern it, it makes the room
- book, bookings: refused so
- cancel: does not concern it, takes no room
- rooms: does not concern it, takes no room
- set_hours: does not concern it, takes no room
- move: refused so, for the new room
- set_gap: refused so
- free: refused so
- messages: does not concern it, takes no room
- book_series: refused so
- cancel_series: does not concern it, takes no room
- set_quota: does not concern it, takes no room
- waiting: refused so
- cancel_waiting: does not concern it, takes no room
- block, blocks: refused so
- unblock: does not concern it, takes no room
- remove_room: refused so; afterwards the removed room does not exist for any command until `add_room` or `join` makes one of that name
- swap: does not concern it, takes no room
- find: does not concern it, takes no room; without any room it is `nothing_free`
- join: refused so for a part
- now: does not concern it, takes no room
- confirm, set_confirm: do not concern them, they take no room
- usage: does not concern it, takes no room; lists only rooms that exist
- rename_person: does not concern it, takes no room
- plan: does not concern it, takes no room; lists only bookings of rooms that exist

### known-bookings (standing)
A command that refers to a booking that does not exist or was cancelled is refused with `unknown_booking`.
- cancel: refused so
- add_room, book, bookings, rooms: do not concern them, they take no booking number
- set_hours: does not concern it, takes no booking number
- move: refused so
- set_gap: does not concern it, takes no booking number
- free: does not concern it, takes no booking number
- messages: does not concern it, takes no booking number (it answers those of cancelled bookings too)
- book_series: does not concern it, takes no booking number
- cancel_series: does not concern it, takes a series number, not a booking number; bookings of the series that were cancelled before are passed over
- set_quota: does not concern it, takes no booking number
- waiting, cancel_waiting: do not concern them, they take no booking number (a waiting number is not a booking number)
- block, unblock, blocks: do not concern them, they take no booking number (a block number is not a booking number)
- remove_room: does not concern it, takes no booking number; the bookings it removes are `unknown_booking` afterwards
- swap: refused so, for `first` and for `second`
- find: does not concern it, takes no booking number
- join: does not concern it, takes no booking number
- now: does not concern it, takes no booking number
- confirm: refused so
- set_confirm: does not concern it, takes no booking number
- usage: does not concern it, takes no booking number; cancelled bookings do not count
- rename_person: does not concern it, takes no booking number
- plan: does not concern it, takes no booking number; cancelled bookings are not listed

### no-overlap (standing)
A booking covers `start` up to, not including, `end`. Two bookings in one room, or in two rooms that are in each other's way (see `in-the-way`; added with the requirement on joined rooms), may not overlap, otherwise `taken`; they may touch only if the gap to keep between them is 0, see `gap-between-bookings` (changed with the requirement on gaps: cleaning needs time between bookings). Cancelled bookings block nothing. A booking that is being given a new place and time is no obstacle to itself (requirement on moving).
- book: refused with `taken` on overlap
- cancel: frees the time (never that of a started booking, see `past`)
- add_room, bookings, rooms: do not concern them, they place no booking
- set_hours: does not concern it, it places no booking
- move: refused with `taken` on overlap with another booking; overlap with its own old time is allowed; frees the old time
- set_gap: does not concern it, it places no booking
- free: the time of bookings is not free; it places no booking
- messages: does not concern it, it places no booking
- book_series: each booking is refused with `taken` on overlap, also with an earlier one of the series
- cancel_series: frees the time of all bookings it cancels
- set_quota: does not concern it, it places no booking
- waiting, cancel_waiting: do not concern them, they place no booking; waiting requests block nothing
- block: cancels the overlapping bookings that have not started, which then block nothing (started ones stay and still block their time)
- unblock, blocks: do not concern them, they place no booking
- remove_room: places no booking; the bookings it cancels block nothing
- swap: each new place is refused with `taken` on overlap with a third booking or with the other new place; the old places of the two are no obstacle
- find: it places no booking; the time of bookings is not found
- join: places no booking; the new room is in the way of its parts, so their bookings are obstacles for it
- now: places no booking; the bookings it cancels for lack of confirmation block nothing
- confirm, set_confirm: do not concern them, they place no booking
- usage: places no booking
- rename_person: does not concern it, it places no booking
- plan: does not concern it, it places no booking

### gap-between-bookings (standing)
Every room has a gap, in minutes, for cleaning; a new room, also a joined one, has 0. No command may put a booking to a time (make it, move it, extend it, copy it, or anything else) so that fewer minutes than the gap of that room lie between it and another booking of the room, or of a room in its way (see `in-the-way`), before or after it. Between bookings of one room G is that room's gap; between bookings of two different rooms in each other's way G is the larger of the two rooms' gaps (requirement on joined rooms; the gaps of other rooms, such as a shared part, do not count). With gap G, a new time S to E and another booking from S2 to E2, it must hold that `E + G <= S2` or `E2 + G <= S`, otherwise `taken`. Exactly G minutes are enough. The rule counts in the times from day 0 on, so it also holds between bookings of different days. It also holds between bookings placed by one command. The same G must lie between a booking and a block of its room or of a room in its way (G from the booking's room and the block's room in the same way), otherwise `blocked`, not `taken`, see `blocked-time` (added with the requirement on blocks and big rooms). Cancelled bookings and a booking being moved (to itself) need no gap.
- book: refused with `taken`
- move: refused with `taken`, by the gap of the new room; the booking's own old time needs no gap
- set_gap: sets the gap, towards bookings and blocks; places no booking, see `gap-keeps-bookings`
- cancel: does not concern it, it only removes a booking
- add_room: makes the room with gap 0
- bookings: does not concern it, it places no booking; answers the stored times without gaps
- rooms: does not concern it, it places no booking; does not show the gap
- set_hours: does not concern it, it places no booking; the gap does not have to lie within the opening hours
- free: the gap to keep before and after every booking and block of the room and of the rooms in its way is not free, also where the booking lies on the day before or after
- messages: does not concern it, it places no booking; answers times without gaps
- book_series: each booking is refused with `taken`, also because of an earlier one of the same series
- cancel_series: does not concern it, it only removes bookings
- set_quota: does not concern it, it places no booking
- waiting, cancel_waiting: do not concern them, they place no booking; waiting requests need no gap
- block: places no booking; later bookings keep the gap to it; it cancels only overlapping bookings, not those merely closer than the gap
- unblock: ends the block and with it the gap to keep to it
- blocks: does not concern it, it places no booking; answers stored times without gaps
- remove_room: places no booking; the room's gap ends with the room, a new room of the name has 0
- swap: refused with `taken`, by the gap of each new room, towards third bookings and between the two new places (so two bookings closer than a gap, see `gap-keeps-bookings`, can be refused); the old places need no gap
- find: it places no booking; a found time keeps the gap to every booking and block, as in `free`
- join: places no booking; makes the room with gap 0
- now: does not concern it, it places no booking
- confirm, set_confirm: do not concern them, they place no booking
- usage: places no booking; gaps are not counted as booked minutes
- rename_person: does not concern it, it places no booking
- plan: does not concern it, it places no booking; answers times without gaps

### gap-keeps-bookings
Bookings that already exist stay unchanged when a gap changes, also if they are then closer than it to each other or to a block; so do bookings closer than the gap to a block made later (requirement on blocks and big rooms). They are still listed, can be cancelled, and can be moved (to a time that keeps the gap), the last two only if they have not started (requirement on the clock, see `past`).

### seats (standing)
Every room has a number of seats, a whole number of at least 1, otherwise `bad_value`.
- add_room: takes and keeps `seats`
- rooms: answers them
- book: compares `people` with them
- cancel, bookings: do not concern them, they neither make a room nor show seats
- set_hours: does not concern it, it neither makes a room nor shows seats
- move: compares the booking's `people` with the seats of the new room
- set_gap: does not concern it, it neither makes a room nor shows seats
- free: does not concern it, seats do not matter for it
- messages: does not concern it, it neither makes a room nor shows seats
- book_series: compares `people` with them
- cancel_series: does not concern it, it neither makes a room nor shows seats
- set_quota: does not concern it, it neither makes a room nor shows seats
- waiting, cancel_waiting: do not concern them, they neither make a room nor show seats
- block, unblock, blocks: do not concern them, they neither make a room nor show seats
- remove_room: ends the room's seats with it; a new room of the name has those given by `add_room` or `join`
- swap: compares each booking's `people` with the seats of its new room
- find: considers only rooms with at least `people` seats; does not answer them
- join: the joined room's seats are the sum of those of its parts
- now: does not concern it, it neither makes a room nor shows seats
- confirm, set_confirm: do not concern them, they neither make a room nor show seats
- usage: does not concern it, it does not show seats (they only order its list)
- rename_person: does not concern it, it neither makes a room nor shows seats
- plan: does not concern it, it does not show seats (they only order equal starts)

### people (standing)
A booking is for a number of people, a whole number of at least 1, otherwise `bad_value`; a command that books without the field `people` means 1 (`null` is not a missing field, it is `bad_value`).
- book: takes and keeps `people`
- bookings: answers `people`, also 1 when the field was left out
- add_room, cancel, rooms: do not concern them, they place and show no booking
- set_hours: does not concern it, it places and shows no booking
- move: keeps the booking's `people`; a `people` field is ignored
- set_gap: does not concern it, it places and shows no booking
- free: does not concern it, persons do not matter for it; a `people` field is ignored
- messages: does not concern it, it places no booking; messages do not show `people`
- book_series: takes `people` so and keeps it for every booking of the series
- cancel_series: does not concern it, it places and shows no booking
- set_quota: does not concern it, it places and shows no booking
- waiting: answers `people` of each request, also 1 when the field was left out in `book`
- cancel_waiting: does not concern it, it places and shows no booking
- block, unblock, blocks: do not concern them, they place and show no booking (a block cancels bookings whatever their `people`)
- remove_room: does not concern it, it places and shows no booking (it cancels bookings whatever their `people`)
- swap: each booking keeps its `people`; a `people` field is ignored
- find: takes `people`, a whole number of at least 1, to choose rooms; it books nothing, so the field is needed (no default of 1)
- join: does not concern it, it places and shows no booking
- now: does not concern it, it places and shows no booking
- confirm, set_confirm: do not concern them, they place and show no booking (a `now` cancels unconfirmed bookings whatever their `people`)
- usage: does not concern it; a booking counts its length once, whatever its `people`
- rename_person: does not concern it, bookings and waiting requests keep their `people`
- plan: answers `people`, also 1 when the field was left out

### fits (standing)
A room holds a booking only if `people` is at most its seats; more is refused with `too_small`. As many people as seats fit.
- book: refused so
- cancel: does not concern it, it only removes a booking
- add_room, bookings, rooms: do not concern them, they place no booking
- set_hours: does not concern it, it places no booking
- move: refused so if the booking's `people` exceed the seats of the new room
- set_gap: does not concern it, it places no booking
- free: does not concern it, a rule about people
- messages: does not concern it, it places no booking
- book_series: refused so
- cancel_series: does not concern it, it only removes bookings
- set_quota: does not concern it, it places no booking
- waiting, cancel_waiting: do not concern them, they place no booking; a `book` with `wait` for too many people is refused, it does not wait
- block, unblock, blocks: do not concern them, they place no booking
- remove_room: does not concern it, it only removes bookings
- swap: refused so if either booking's `people` exceed the seats of its new room
- find: passes over rooms with fewer seats than `people`, never `too_small` (no room large enough is `nothing_free`)
- join: does not concern it, it places no booking
- now: does not concern it, it places no booking
- confirm, set_confirm: do not concern them, they place no booking
- usage: does not concern it, it places no booking
- rename_person: does not concern it, it places no booking
- plan: does not concern it, it places no booking

### room-list-order (standing)
Every list of rooms in any answer is sorted by seats, the most first, and rooms with equally many seats by name (plain text comparison, so upper case before lower case). (The requirement on blocks and big rooms turned the order of seats round; until then the smallest came first.)
- rooms: `rooms` is sorted so
- add_room, book, cancel: do not concern them, they answer no list
- bookings: does not concern it, its list is of bookings
- set_hours: does not concern it, it answers no list
- move: does not concern it, it answers no list
- set_gap: does not concern it, it answers no list
- free: does not concern it, its list is of times
- messages: does not concern it, its list is of messages
- book_series: does not concern it, its list is of booking numbers
- cancel_series: does not concern it, it answers no list
- set_quota: does not concern it, it answers no list
- waiting, cancel_waiting: do not concern them, they answer no list of rooms
- block, unblock, blocks: do not concern them, they answer no list of rooms
- remove_room: does not concern it, it answers no list; the removed room is not in `rooms`
- swap: does not concern it, it answers no list
- find: it answers no list, but of several possible rooms it answers the first in this order
- join: does not concern it, it answers no list
- now: does not concern it, it answers no list
- confirm, set_confirm: do not concern them, they answer no list
- usage: `rooms` is sorted so (by seats, though it does not show them)
- rename_person: does not concern it, it answers no list
- plan: its list is of bookings; those with the same start are in this order of their rooms

### first (standing)
Every command that only reads and whose answer has a list can carry `first`, a whole number of at least 1, otherwise `bad_value`; the list then holds only its first so many entries (all of them if there are fewer), and all else stays the same.
- bookings: cuts `bookings` after sorting
- rooms: cuts `rooms` after sorting
- add_room, book, cancel: do not concern them, they change something; a `first` there is ignored
- set_hours: does not concern it, it changes something; a `first` there is ignored
- move: does not concern it, it changes something; a `first` there is ignored
- set_gap: does not concern it, it changes something; a `first` there is ignored
- free: cuts `free` after sorting
- messages: cuts `messages`, so it holds the oldest ones
- book_series: does not concern it, it changes something; a `first` there is ignored
- cancel_series: does not concern it, it changes something; a `first` there is ignored
- set_quota: does not concern it, it changes something; a `first` there is ignored
- waiting: cuts `waiting` after sorting
- cancel_waiting: does not concern it, it changes something; a `first` there is ignored
- block, unblock: do not concern them, they change something; a `first` there is ignored
- blocks: cuts `blocks` after sorting
- remove_room: does not concern it, it changes something; a `first` there is ignored
- swap: does not concern it, it changes something and answers no list; its field `first` is a booking number, not a list length
- find: does not concern it, its answer has no list; a `first` there is ignored
- join: does not concern it, it changes something; a `first` there is ignored
- now: does not concern it, it changes something; a `first` there is ignored
- confirm, set_confirm: do not concern them, they change something; a `first` there is ignored
- usage: cuts `rooms` after sorting
- rename_person: does not concern it, it changes something; a `first` there is ignored
- plan: cuts `bookings` after sorting

### list-order (standing)
A list of things that have a number begins with the highest number, unless the requirement of that list names another order.
- bookings: its requirement names another order, by `start`
- rooms: does not concern it, rooms have no number; see `room-list-order`
- add_room, book, cancel: do not concern them, they answer no list
- set_hours: does not concern it, it answers no list
- move: does not concern it, it answers no list
- set_gap: does not concern it, it answers no list
- free: does not concern it, stretches of time have no number; its requirement names the order, earliest first
- messages: does not concern it, messages have no number of their own (`booking` is that of the booking); its requirement names the order, oldest first
- book_series: its requirement names another order for `bookings`, the order of time (which here is also lowest number first)
- cancel_series: does not concern it, it answers no list
- set_quota: does not concern it, it answers no list
- waiting: its requirement names no order, so highest number first
- cancel_waiting: does not concern it, it answers no list
- block, unblock: do not concern them, they answer no list
- blocks: its requirement names no order, so highest number first
- remove_room: does not concern it, it answers no list
- swap: does not concern it, it answers no list
- find: does not concern it, it answers no list
- join: does not concern it, it answers no list
- now: does not concern it, it answers no list
- confirm, set_confirm: do not concern them, they answer no list
- usage: does not concern it, rooms have no number; see `room-list-order`
- rename_person: does not concern it, it answers no list
- plan: its requirement names another order, by `start`, then by room

### within-hours (standing)
No command may put a booking to a time (make it, move it, extend it, copy it, or anything else) unless it lies within one day and within the opening hours: with D = `start // 1440`, `start >= D*1440 + open` and `end <= D*1440 + close`. Otherwise it is refused with `outside_hours`. So a booking may start exactly at `open` and end exactly at `close`; one that ends exactly at the end of its day (`(D+1)*1440`) lies within that day.
- book: refused so
- cancel: does not concern it, it only removes a booking
- set_hours: does not concern it, it moves no booking; see `hours-keep-bookings`
- add_room, bookings, rooms: do not concern them, they place no booking
- move: refused so for the new time; the old time does not matter
- set_gap: does not concern it, it places no booking
- free: only time within the opening hours of the asked day is free
- messages: does not concern it, it places no booking
- book_series: each booking is refused so
- cancel_series: does not concern it, it only removes bookings
- set_quota: does not concern it, it places no booking
- waiting, cancel_waiting: do not concern them, they place no booking; a `book` with `wait` outside the hours is refused, it does not wait
- block: does not concern it, a block is not a booking and may lie outside the hours and span days
- unblock, blocks: do not concern them, they place no booking; a `book` with `wait` that is `blocked` is refused, it does not wait
- remove_room: does not concern it, it only removes bookings
- swap: each new place is refused so
- find: only finds times within the opening hours of the asked day
- join: does not concern it, it places no booking
- now: does not concern it, it places no booking; the present time need not lie within the opening hours
- confirm, set_confirm: do not concern them, they place no booking; a booking outside the hours can be confirmed
- usage: places no booking; counts bookings also outside the present opening hours
- rename_person: does not concern it, it places no booking; also bookings outside the hours are renamed
- plan: places no booking; lists bookings also outside the present opening hours

### hours-keep-bookings
Bookings that already exist stay unchanged when the hours change, also if they then lie outside them. They are still listed and still block their time, and can be cancelled or moved (to a time within the hours) if they have not started (requirement on the clock, see `past`).

### set-answers-before (standing)
Every command whose name begins with `set_` answers `before`, the value that was valid until then.
- set_hours: `before` is `{"open": O, "close": C}`
- add_room, book, cancel, bookings, rooms: do not concern them, their names do not begin with `set_`
- move: does not concern it, its name does not begin with `set_`
- set_gap: `before` is the room's gap until then, a plain number (the first time 0)
- free: does not concern it, its name does not begin with `set_`
- messages: does not concern it, its name does not begin with `set_`
- book_series: does not concern it, its name does not begin with `set_`
- cancel_series: does not concern it, its name does not begin with `set_`
- set_quota: `before` is the person's quota until then, a plain number, or `null` if there was no limit
- waiting, cancel_waiting: do not concern them, their names do not begin with `set_`
- block, unblock, blocks: do not concern them, their names do not begin with `set_`
- remove_room: does not concern it, its name does not begin with `set_`
- swap: does not concern it, its name does not begin with `set_`
- find: does not concern it, its name does not begin with `set_`
- join: does not concern it, its name does not begin with `set_`
- now: does not concern it, its name does not begin with `set_`; it answers no `before`
- confirm: does not concern it, its name does not begin with `set_`
- set_confirm: `before` is the number of minutes until then, or `null` if no confirmation was needed
- usage: does not concern it, its name does not begin with `set_`
- rename_person: does not concern it, its name does not begin with `set_`
- plan: does not concern it, its name does not begin with `set_`

### day-and-week (standing)
Wherever a command takes a `day` or a `week`, it is a whole number of at least 0, otherwise `bad_value`, and it can be left out: then it is the day, or week, of the present time. (A field given as `null` is not left out, it is `bad_value`.) Week W is the days `7*W` to `7*W+6`: week 0 is day 0 to 6, week 1 day 7 to 13, and so on.
- add_room, book, cancel, bookings, rooms, set_hours: do not concern them, they take no `day` and no `week`
- move: does not concern it, it takes no `day` and no `week`
- set_gap: does not concern it, it takes no `day` and no `week`
- free: takes `day` so
- messages: does not concern it, it takes no `day` and no `week`
- book_series: does not concern it, it takes no `day` and no `week` (`every` is a number of days, not a day)
- cancel_series: does not concern it, it takes no `day` and no `week`
- set_quota: does not concern it, it takes no `day` and no `week` (the quota holds for every week)
- waiting, cancel_waiting: do not concern them, they take no `day` and no `week`
- block, unblock, blocks: do not concern them, they take no `day` and no `week`
- remove_room: does not concern it, it takes no `day` and no `week`
- swap: does not concern it, it takes no `day` and no `week`
- find: takes `day` so
- join: does not concern it, it takes no `day` and no `week`
- now: does not concern it, it takes no `day` and no `week`; it sets what the present day and week are
- confirm, set_confirm: do not concern them, they take no `day` and no `week`
- usage: takes `week` so
- rename_person: does not concern it, it takes no `day` and no `week`
- plan: takes `day` so

### booked-minutes (standing)
Every command that gives bookings a place and time (books, moves, copies, or anything else) answers, in addition to its other fields, `minutes`: the total length (`end - start`) of all bookings that exist after the command and belong to any person of the bookings the command placed. "After the command" means before the waiting requests are then tried (see `waiting-tried`; clarified with the requirement on waiting), so a waiting request that becomes a booking right after the command is not counted in its answer. It counts all rooms and all times (also bookings outside the present opening hours), not cancelled bookings. It is one number; each person is counted once, also if the command places several bookings of theirs; several persons' minutes are added up. A command that happens to place no booking answers 0. Persons are the same if their names are exactly equal (case and blanks matter).
- book: answers it for the person of the new booking, the new booking included
- move: answers it for the person of the moved booking, which counts with its new length only
- add_room, cancel, bookings, rooms, set_hours: do not concern them, they give no booking a place and time
- set_gap: does not concern it, it gives no booking a place and time
- free: does not concern it, it gives no booking a place and time
- messages: does not concern it, it gives no booking a place and time
- book_series: answers it for the person of the series, all new bookings included, the person counted once
- cancel_series: does not concern it, it gives no booking a place and time
- set_quota: does not concern it, it gives no booking a place and time
- book with `wait` that has to wait: places no booking and answers no `minutes`, not even 0 (requirement on waiting, which gives the whole answer)
- waiting, cancel_waiting: do not concern them, they give no booking a place and time; a waiting request counts no minutes
- block, unblock, blocks: do not concern them, they give no booking a place and time; the minutes of bookings cancelled by a block no longer count
- remove_room: does not concern it, it gives no booking a place and time; the minutes of the cancelled bookings no longer count
- swap: answers it for the persons of both bookings, each person once, with the bookings in their new places
- find: does not concern it, it gives no booking a place and time; its field `minutes` is the wanted length
- join: does not concern it, it gives no booking a place and time
- now: does not concern it, it gives no booking a place and time; the minutes of the bookings it cancels no longer count
- confirm, set_confirm: do not concern them, they give no booking a place and time
- usage: does not concern it, it gives no booking a place and time; its `minutes` are per room and week
- rename_person: does not concern it, it gives no booking a place and time; later answers count the merged person's bookings together
- plan: does not concern it, it gives no booking a place and time

### free-follows-rules (standing)
All rules about when a booking is possible, also those added later, hold for what `free` calls free, except rules about people (such as seats, `people` or persons): a span lies within a free stretch exactly if a booking of the room with that span would be accepted as far as these rules go. A new rule about time, rooms or bookings therefore has to show in `free`.
- free: this is its answer
- book, move: the same rules decide whether they accept
- set_hours, set_gap: change what is free from then on
- add_room: makes a room that is free during all the opening hours
- cancel: what the booking blocked is free again, unless something else blocks it
- bookings, rooms: do not concern them, they neither decide nor change what is possible
- messages: does not concern it, it neither decides nor changes what is possible
- book_series: the same rules decide for each of its bookings, given the earlier ones
- cancel_series: what the cancelled bookings blocked is free again, unless something else blocks it
- set_quota: does not change what is free, a quota is a rule about persons
- waiting, cancel_waiting: do not concern them; waiting requests block no time, and "accepted" here means accepted as a booking, not as a waiting request
- block: the time of the block is not free from then on
- unblock: the time of the block is free again, unless something else blocks it
- blocks: does not concern it, it only reads
- remove_room: `free` for the removed room is `unknown_room`; a new room of the name from `add_room` is free during all the opening hours (one from `join` as far as the rooms in its way allow)
- swap: the same rules decide for both new places; `free` itself counts the two bookings where they are
- find: finds only times that are free in this sense, see `find`
- join: the new room is free only where nothing of its parts, or of rooms sharing them, stands in the way
- now: the time before the new present time is not free from then on; what the bookings it cancels blocked is free again, unless something else blocks it
- confirm, set_confirm: do not change what is free; needing confirmation refuses no booking, so an unconfirmed booking can be made, also shortly before its start, and lasts until the next `now`
- usage: does not concern it, it neither decides nor changes what is possible
- rename_person: does not concern it, persons do not matter for what is free
- plan: does not concern it, it neither decides nor changes what is possible

### booking-messages (standing)
Whenever a command creates, moves or ends a booking, the person of that booking gets exactly one message for it: `{"kind": K, "booking": N, "room": R, "start": S, "end": E}`. K is `booked` (created), `moved` or `cancelled` (ended, in whatever way; one exception since the requirement on the clock: a booking that started before the present time ends without any message, see `past`); R, S, E are the room and time the booking has after the command, for `cancelled` those it had last. When one command affects several bookings, the messages are sent in the order of the booking numbers (lowest first), whatever their kinds. A refused command sends nothing. A sent message never changes afterwards (a `rename_person` changes only under which name it is listed, see `rename-person`). A move to the room and time the booking already has is a move and sends `moved`.
- add_room: does not concern it, it touches no booking
- book: sends `booked`
- cancel: sends `cancelled`
- bookings, rooms, free, messages: send nothing, they only read
- set_hours, set_gap: send nothing, existing bookings stay unchanged
- move: sends one `moved` (not `cancelled` and `booked`), with the new room and time
- book_series: sends `booked` for every booking it makes
- cancel_series: sends `cancelled` for every booking it cancels, none for those cancelled before or started
- set_quota: sends nothing, existing bookings stay unchanged
- waiting, cancel_waiting: send nothing; a waiting request is not a booking, so making or ending it sends nothing
- a waiting request that becomes a booking: its person gets `booked`, together with the messages of that command
- block: sends `cancelled` for every booking it cancels
- unblock, blocks: send nothing (waiting requests booked afterwards send `booked` as usual)
- remove_room: sends `cancelled` for every booking, not started, of the room and of the joined rooms removed with it, each with its own room's name; earlier messages stay
- swap: sends `moved` for each of the two, with its new room and time, lowest booking number first
- find: sends nothing, it only reads
- join: sends nothing, it touches no booking
- now: sends `cancelled` for every booking it cancels for lack of confirmation (changed with the requirement on confirming), nothing for the waiting requests it ends (ones booked afterwards send `booked` as usual)
- confirm: sends nothing (the requirement on confirming says so)
- set_confirm: sends nothing, it cancels nothing by itself
- usage: sends nothing, it only reads
- rename_person: sends nothing (the requirement on renaming says so), it neither creates, moves nor ends a booking
- plan: sends nothing, it only reads

### weekly-quota (standing)
A person can have a quota: the most minutes they can have booked in one week (week as in `day-and-week`), over all rooms. At the start no person has a limit. No command may create or move a booking (or put it to a time in any other way) so that afterwards its person has more minutes than their quota in the week of that booking, otherwise `over_quota`. Counted are the lengths (`end - start`, without gaps, not multiplied by `people`) of all the person's bookings that exist in that week, the new or moved one included with its new time only; cancelled bookings do not count. Exactly the quota is allowed. Bookings made by one command count for its later ones. Other weeks and persons do not matter. Persons are the same if their names are exactly equal. A quota follows its person when renamed, see `rename-person`.
- add_room, bookings, rooms, free, messages: do not concern them, they create and move no booking (for `free` see `free-follows-rules`)
- book: refused so
- cancel: does not concern it; the cancelled minutes are available again
- set_hours, set_gap: do not concern them, they create and move no booking
- move: refused so, for the person of the booking in the week of the new time; also a move within a week that is over the quota, even a shortening one, if the week would still be over it
- book_series: each booking is refused so, counting the earlier ones of the series
- cancel_series: does not concern it; the cancelled minutes are available again
- set_quota: sets the quota; see `quota-keeps-bookings`
- waiting, cancel_waiting: do not concern them, they create and move no booking; waiting requests do not count towards a quota, and a `book` with `wait` over the quota is refused, it does not wait
- block: creates and moves no booking; the cancelled minutes are available again
- unblock, blocks: do not concern them, they create and move no booking
- remove_room: creates and moves no booking; the cancelled minutes are available again, the person's quota stays
- swap: refused so for either booking, for its person in the week of its new time, counting both bookings with their new places only (also if both are of one person)
- find: does not concern it, persons and quotas do not matter for it
- join: does not concern it, it creates and moves no booking
- now: creates and moves no booking; started and finished bookings keep counting, the minutes of those it cancels are available again
- confirm, set_confirm: do not concern them, they create and move no booking
- usage: does not concern it, it creates and moves no booking and asks for no person
- rename_person: creates and moves no booking, so it is never `over_quota`; see `rename-person` for which quota holds
- plan: does not concern it, it creates and moves no booking

### quota-keeps-bookings
Bookings that already exist stay unchanged when a quota changes (also by a `rename_person`, which can also put more minutes under one name), also if their person then has more than it in a week. They are still listed, and can be cancelled or moved (to a time that meets the quota) if they have not started (requirement on the clock, see `past`).

### present-time
The present time ("now") is a time as in `times`; at the start it is 0. Only `now` changes it, and it never goes back. The present day is `now // 1440`, the present week `present day // 7`. (Until the requirement on the clock it was always 0.)

### now
`{"do": "now", "time": T}` sets the present time to T and answers no further field (it also cancels unconfirmed bookings, see `confirmation-needed`). T is a whole number not smaller than the present time (equal is accepted), otherwise `bad_value`. No upper limit. It ends every waiting request that starts before T, without a message; blocks stay, and so do bookings, except those cancelled for lack of confirmation (changed with the requirement on confirming).

### past (standing)
"Started" means `start` smaller than the present time; what starts exactly now has not started. No command may book, move or block to a time that starts before now, otherwise `past`. A started booking can no longer be cancelled, moved, swapped or confirmed (requirement on confirming), also `past`; also no `now` cancels it for lack of confirmation; no command changes it, except that `remove_room` removes it, without a message, and that `rename_person` gives it its person's new name (added with the requirement on renaming persons, which renames everywhere). It stays listed, keeps blocking its time and counts for quotas and `minutes`. A waiting request whose start is before now ends without a message.
- add_room, join: do not concern them, they place and end nothing
- book: refused with `past`, also with `wait` (it does not wait)
- book_series: refused with `past` if the first booking starts before now; then nothing is booked
- cancel: refused with `past` for a started booking
- move: refused with `past` for a started booking, and for a new time before now
- swap: refused with `past` if either booking has started (each would get the other's time)
- cancel_series: leaves started bookings, does not count them; with only such left it is `unknown_series`
- block: refused with `past` if its `start` is before now; leaves started bookings it overlaps (also still running ones), without a message
- unblock: does not concern it, it may end any block, also one that started
- remove_room: removes started bookings too, without a message
- now: ends the waiting requests that start before the new time; cancels no booking that started before it
- free: no time before now is free
- find: finds no time before now
- bookings, rooms, waiting, blocks, messages: do not concern them, they only read (`bookings` and `blocks` show past ones too)
- set_hours, set_gap, set_quota: do not concern them, they place and end no booking
- cancel_waiting: does not concern it, a request that has not ended has not started
- confirm: refused with `past` for a started booking
- set_confirm: does not concern it, it places and ends no booking
- usage: does not concern it, it only reads; started and past bookings count
- rename_person: renames also started bookings; waiting requests keep their start
- plan: does not concern it, it only reads; started and past bookings are listed

### known-waiting (standing)
A command that refers to a waiting request that does not exist or has ended (cancelled, become a booking, its room removed, or its start passed; the last two with the requirements on removing rooms and on the clock) is refused with `unknown_waiting`.
- cancel_waiting: refused so
- add_room, book, cancel, bookings, rooms, set_hours, move, set_gap, free, messages, book_series, cancel_series, set_quota: do not concern them, they take no waiting number
- waiting: does not concern it, it takes no waiting number; it lists only requests that have not ended
- block, unblock, blocks: do not concern them, they take no waiting number
- remove_room: does not concern it, takes no waiting number; the requests it ends are `unknown_waiting` afterwards
- swap: does not concern it, it takes no waiting number
- find: does not concern it, takes no waiting number
- join: does not concern it, takes no waiting number
- now: takes no waiting number; the requests it ends are `unknown_waiting` afterwards
- confirm, set_confirm: do not concern them, they take no waiting number
- usage: does not concern it, takes no waiting number; waiting requests do not count
- rename_person: does not concern it, takes no waiting number; renamed requests keep theirs
- plan: does not concern it, takes no waiting number; waiting requests are not listed

### waiting-tried (standing)
After every accepted command, whatever it was, all waiting requests are tried once, in the order of their numbers (lowest first). A request that can now be booked under all rules of a new booking (given the bookings made just before in the same round) becomes a normal booking of no series, with its room, time, person and people and the next booking number, and ends as a waiting request; its person gets `booked`. The others keep waiting. The command's answer is that of the state before this round and does not mention it. A refused command is followed by no round.
- add_room, book, cancel, bookings, rooms, set_hours, move, set_gap, free, messages, book_series, cancel_series, set_quota, waiting, cancel_waiting, block, unblock, blocks, remove_room: followed by a round when accepted (after `remove_room` only requests of other rooms are left, which may now meet a quota); for those that only read, the answer shows the state before it
- swap: followed by a round when accepted
- find: followed by a round when accepted (not when `nothing_free`); the answer shows the state before it
- join: followed by a round when accepted
- now: followed by a round when accepted, after it has ended the requests that start before the new time
- confirm, set_confirm: followed by a round when accepted
- usage: followed by a round when accepted; the answer shows the state before it
- rename_person: followed by a round when accepted, under the new name and its quota
- plan: followed by a round when accepted; the answer shows the state before it

### blocked-time (standing)
A block closes its room from its `start` up to, not including, its `end`, until it is ended with `unblock` or its room is removed (requirement on removing rooms). No command may put a booking to a time (make it, move it, extend it, copy it, or anything else) that overlaps a block of its room or of a room in its way (see `in-the-way`; added with the requirement on joined rooms), otherwise `blocked`. Also, the gap that a booking must keep from other bookings (see `gap-between-bookings`) it must keep from these blocks, before and after them, otherwise `blocked`: with gap G, a time S to E and a block from S2 to E2, it must hold that `E + G <= S2` or `E2 + G <= S`. G is the larger of the gaps of the booking's room and of the block's room, as they are when the booking is put to the time. Only with G = 0 may a booking touch a block. (Changed with the requirement on blocks and big rooms; until then gaps did not matter towards blocks.) Blocks need no gap among each other. Blocks of rooms not in its way do not matter.
- add_room: does not concern it, a new room has no block
- book: refused with `blocked`, also with `wait`
- cancel, cancel_series: do not concern them, they only remove bookings
- bookings, rooms, messages, waiting, blocks: do not concern them, they place no booking
- set_hours, set_quota: do not concern them, they place no booking
- set_gap: places no booking; changes the gap to keep to blocks, existing bookings stay
- move: refused with `blocked` for the new room and time; the old time does not matter
- free: blocked time and the gap around it are not free
- book_series: each booking is refused with `blocked`
- cancel_waiting: does not concern it; a waiting request that overlaps a block or is closer to it than the gap keeps waiting
- block: cancels the bookings that overlap and have not started, not those only closer than the gap, see `block`
- unblock: the time can be booked again, also by waiting requests
- remove_room: ends the room's blocks; a new room of the name has none
- swap: each new place is refused with `blocked`
- find: blocked time and the gap around it are not found
- join: places no booking; blocks of its parts close the new room too
- now: does not concern it, it places no booking; blocks stay, also past ones
- confirm, set_confirm: do not concern them, they place no booking
- usage: places no booking; blocked time does not count as booked
- rename_person: does not concern it, it places no booking
- plan: does not concern it, it places no booking; blocks are not listed

### known-blocks (standing)
A command that refers to a block that does not exist or has ended is refused with `unknown_block`.
- unblock: refused so
- add_room, book, cancel, bookings, rooms, set_hours, move, set_gap, free, messages, book_series, cancel_series, set_quota, waiting, cancel_waiting, block: do not concern them, they take no block number
- blocks: takes no block number; lists only blocks that have not ended
- remove_room: does not concern it, takes no block number; the blocks it ends are `unknown_block` afterwards
- swap: does not concern it, it takes no block number
- find: does not concern it, takes no block number
- join: does not concern it, takes no block number
- now: does not concern it, takes no block number
- confirm, set_confirm: do not concern them, they take no block number
- usage: does not concern it, takes no block number
- rename_person: does not concern it, takes no block number
- plan: does not concern it, takes no block number

### nothing-outlives-a-room (standing)
Whatever belongs to a room (bookings, gap, seats, blocks, waiting requests, and anything added later) ends when the room is removed; a new room of the same name has nothing of the old one. What does not belong to a room stays: persons' quotas, sent messages, opening hours, the series of a cancelled booking as far as it has bookings in other rooms (`cancel_series` cancels and counts only those; with none left that has not started it is `unknown_series`), the present time, and all numbering (booking, series, waiting and block numbers are never used again).
- remove_room: ends all that belongs to the room
- add_room: makes a room with nothing but its name and seats and gap 0
- book, book_series, move, set_gap, block: give a room things that end with it
- cancel, cancel_series, cancel_waiting, unblock: do not concern it, they only end things
- bookings, rooms, free, waiting, blocks: show nothing of a removed room
- messages: does not concern it, sent messages belong to persons and stay
- set_hours, set_quota: do not concern it, hours and quotas belong to no room
- swap: gives rooms bookings, which end with them
- find: never answers a removed room and sees nothing of what belonged to it
- join: makes a room with its name, seats, parts and gap 0; a joined room ends with any of its parts
- now: does not concern it, the present time belongs to no room
- confirm: does not concern it; a confirmation belongs to its booking and ends with it
- set_confirm: does not concern it, the setting belongs to no room
- usage: never lists a removed room; its removed bookings count nowhere, also not for the parts of a removed joined room
- rename_person: does not concern it, persons belong to no room
- plan: shows nothing of a removed room

### joined-rooms
A joined room is a room made by `join` of other rooms, its parts, with the wall between them opened. It is a room like any other for every command (it is listed by `rooms`, can be booked, found, blocked, given a gap, removed, waited for), and is in the way of other rooms, see `in-the-way`. A room that is not joined has no parts. A part can belong to several joined rooms; a joined room is never a part.

### in-the-way (standing)
Two rooms are in each other's way when they are the same, when one is a part of the other, or when they have a part in common (requirement on joined rooms: whoever uses the joined room uses its parts, and the other way round). It does not carry further: two parts of one joined room are not in each other's way, nor are two rooms that are only both in the way of a third. A booking or block of one room counts for all rooms in its way: in deciding what can be booked, and in what a new block cancels. Also bookings and blocks made before the joined room existed count. Lists of what belongs to a room (`bookings`, `waiting`, `blocks`, and any later one) show only what was made for exactly that room.
- add_room: does not concern it, a new single room is in the way of no other
- join: makes a room that is in the way of its parts and of every joined room sharing a part
- remove_room: removes the room and the joined rooms it is a part of, not other rooms in its way
- book, book_series, move: refused with `taken` or `blocked` because of rooms in the way
- swap: both new places are checked so, also against each other
- cancel, cancel_series: end the booking, which then is in nobody's way
- cancel_waiting: does not concern it, waiting requests are in nobody's way
- unblock: ends the block for all rooms it counted for
- block: cancels the overlapping bookings, not started, of all rooms in the way
- bookings, waiting, blocks: list only what was made for exactly that room
- rooms: does not concern it, it only lists rooms
- free: bookings and blocks of rooms in the way are not free
- find: the same, for every room
- messages: does not concern it, a message names the booking's own room
- set_hours, set_quota: do not concern them, hours and quotas belong to no room
- set_gap: sets only that room's gap, which also counts towards rooms in the way
- now: does not concern it, the present time is the same for all rooms
- confirm, set_confirm: do not concern them, they place no booking
- usage: does not follow this rule: a booking counts for its own room and that room's parts only, see `usage`
- rename_person: does not concern it, it places no booking
- plan: does not concern it, it lists every booking once, under its own room, not under rooms in the way

### person-everywhere (standing)
Whatever is kept under a person's name (bookings, waiting requests, messages, quota, and anything added later) goes to the new name when the person is renamed; nothing stays under the old one. See `rename-person` for two persons becoming one.
- add_room, join: do not concern them, rooms belong to no person
- book, book_series: give a person bookings (or waiting requests, or messages) that follow a rename
- cancel, cancel_series, cancel_waiting, block, remove_room, now: end things of persons; the messages they sent follow a rename
- move, swap: keep each booking's person, so the present name
- bookings, waiting: show the present name
- messages: lists what was sent to the person under any earlier name too; nothing for a name renamed away
- set_quota: the quota follows a rename
- rooms, blocks, unblock, free, find, usage: do not concern them, they keep and show nothing of persons
- set_hours, set_gap, set_confirm: do not concern them, their settings belong to no person
- confirm: does not concern it; a confirmation belongs to its booking and stays through a rename
- rename_person: does the renaming
- plan: shows the present name

## The commands

### add-room
`{"do": "add_room", "room": R, "seats": N}` adds the room with N seats. (`seats` came with the requirement on seats.) A name already in use (after dropping blanks, case matters) is refused with `exists`.

### join
`{"do": "join", "room": R, "parts": [P, ...]}` adds the joined room R with the rooms P as its parts, see `joined-rooms`. Its seats are the sum of the seats of its parts, its gap is 0. A name given several times in `parts` counts once. It is `bad_value` if fewer than two different names are given, or if one of them is a joined room; then `unknown_room` if one is not a room; then `exists` if the name R (after dropping blanks) is in use.

### remove-room
`{"do": "remove_room", "room": R}` removes room R and, if R is a part of joined rooms, every one of those too, in the same way (requirement on joined rooms); removing a joined room leaves its parts. All bookings of a removed room are cancelled (of a series or not, also those outside the opening hours; started ones are removed without a message), all its waiting requests and blocks end. The names of the removed rooms can then be used again by `add_room` or `join`.

### book
`{"do": "book", "room": R, "start": S, "end": E, "person": P, "people": N}` (`people` optional) books the room and answers `booking`, its number, and `minutes` (or, with `wait`, may wait instead, see `waiting-requests`). Numbers are 1, 2, 3, ... over all rooms and are never used again, also after a cancel. `person` is kept as given.

### waiting-requests
`book` with `"wait": true` (JSON `true`; any other value of `wait`, or none, means no waiting, and is no error) that would be refused with `taken` is instead accepted as a waiting request and answers only `waiting`, its number. Every other error refuses it as without `wait`; if it can be booked it is booked as usual. Waiting numbers are 1, 2, 3, ... over all rooms, counted apart from booking and series numbers, and are never used again; a waiting request uses up no booking number. A waiting request is not a booking: it blocks nothing, is not in `bookings` and counts towards nothing. It ends when cancelled, when it becomes a booking (see `waiting-tried`), when its room is removed (requirement on removing rooms) or when its start is before now (requirement on the clock, without a message). Only `book` takes `wait`; elsewhere it is ignored.

### waiting
`{"do": "waiting", "room": R}` answers `waiting`, the list of `{"waiting": W, "start": S, "end": E, "person": P, "people": N}` of the waiting requests for room R that have not ended, highest number first (see `list-order`).

### cancel-waiting
`{"do": "cancel_waiting", "waiting": W}` ends waiting request W.

### cancel
`{"do": "cancel", "booking": N}` cancels the booking, unless it has started (`past`).

### bookings
`{"do": "bookings", "room": R}` answers `bookings`, the list of `{"booking": N, "start": S, "end": E, "person": P, "people": N}` of the bookings in that room, sorted by `start`. (`people` came with the requirement on seats.)

### rooms
`{"do": "rooms"}` answers `rooms`, the list of `{"room": R, "seats": N}` of all rooms (empty if there are none), in the order of `room-list-order`.

### move
`{"do": "move", "booking": N, "room": R, "start": S, "end": E}` gives booking N the room R (which may be its present one) and the time S to E. It keeps its number, person and people (such fields in the command are ignored). All rules for a new booking hold for the new place and time, except that the booking itself is no obstacle. A started booking cannot be moved (`past`). No new booking number is used up. Answers `minutes`. For its confirmation see `confirm-again`.

### swap
`{"do": "swap", "first": A, "second": B}` lets bookings A and B exchange their rooms and times: A gets the room and time B had, and B those A had. Each keeps its number, person, people and series, and must be confirmed again (see `confirm-again`). All rules for a new booking hold for both new places, given the other booking already in its new place; the old places of the two are no obstacle. If either has started it is `past`. No new booking number is used up. Answers `minutes`. The same number twice is `bad_value`, also if no booking has it; values that are not numbers are `unknown_booking`, also if both are equal. Two bookings in one room, or of one person, can be swapped like any others.

### set-gap
`{"do": "set_gap", "room": R, "minutes": M}` sets the gap of room R (also of a joined room) and answers `before`, its gap until then. M is a whole number of at least 0 (no upper limit), otherwise `bad_value`. Other rooms keep their gaps.

### free
`{"do": "free", "room": R, "day": D}` (`day` optional, see `day-and-week`) answers `free`, the list of `{"start": S, "end": E}`: the longest possible stretches of time on day D in which any booking of room R would be accepted, earliest first. They lie within day D, do not overlap or touch each other and are at least 1 minute long; the list is empty if nothing is free. It changes nothing.

### find
`{"do": "find", "people": N, "minutes": M, "day": D}` (`day` optional, see `day-and-week`) looks for the earliest time on day D at which some room with at least N seats can be booked for M minutes, and answers `room` and `start` (the booking would be from `start` to `start + M`, all within day D). N and M are whole numbers of at least 1 (no upper limit), otherwise `bad_value`. "Can be booked" means under all rules that are not about persons, as in `free-follows-rules` (also rules added later); persons and their quotas do not matter. When several rooms are possible at the earliest time, it is the first of them in `room-list-order`, so the one with the most seats (changed with `room-list-order` by the requirement on blocks and big rooms). When there is no such time (also without any room, or none large enough) it is refused with `nothing_free`. It books and changes nothing itself.

### confirm
`{"do": "confirm", "booking": N}` confirms booking N, also one that is confirmed already, and whether or not confirmation is needed at the time; it answers no further field and sends no message. A started booking is refused with `past`. Every booking is unconfirmed when made (also one made from a waiting request, and each of a series, which are confirmed one by one).

### confirm-again
A booking that gets a new room, start or end by any command (`move`, `swap`, or one added later) is unconfirmed afterwards and must be confirmed again. A command that leaves all three as they were (a `move` to where it already is) keeps the confirmation, as does a refused command.

### set-confirm
`{"do": "set_confirm", "minutes": M}` sets how long before their start bookings must be confirmed and answers `before`, the value until then. M is a whole number of at least 1 (no upper limit), or `null` for no confirmation needed, as at the start; anything else is `bad_value`. It cancels nothing by itself and keeps all confirmations.

### confirmation-needed
While M of `set-confirm` is not `null`, each accepted `now` to time T (also to the present time) cancels every unconfirmed booking with start S where `T <= S < T + M`: of any room, series or not. Bookings that start exactly M minutes after T or later stay, as do those started before T. Each cancelled one sends `cancelled`. This happens before the waiting requests are tried, so they can take the freed time; a booking made so, or by any command after the `now`, stays until the next `now`. No other command cancels for lack of confirmation.

### set-quota
`{"do": "set_quota", "person": P, "minutes": M}` sets the quota of person P (see `weekly-quota`) and answers `before`, their quota until then. M is a whole number of at least 0 (no upper limit), or `null` for no limit; anything else is `bad_value`. P need not have any booking. Other persons keep their quotas.

### opening-hours
The opening hours are the same for every day: `open` and `close`, in minutes from the beginning of the day. At the start they are 0 and 1440.

### set-hours
`{"do": "set_hours", "open": O, "close": C}` sets the opening hours for every day and answers `before`, the hours until then, as `{"open": O, "close": C}` (the first time `{"open": 0, "close": 1440}`). O and C are whole numbers with O at least 0, C greater than O and at most 1440, otherwise `bad_value`.

### messages
`{"do": "messages", "person": P}` answers `messages`, the list of the messages sent to person P (see `booking-messages`), oldest first. A person nobody heard of has an empty list. Persons are the same if their names are exactly equal (case and blanks matter). After a `rename_person` they are listed under the new name, see `rename-person`. Reading changes nothing: the messages stay.

### book-series
`{"do": "book_series", "room": R, "start": S, "end": E, "person": P, "people": N, "every": D, "times": T}` (`people` optional) books room R T times: the k-th booking (k = 0 to T-1) is from `S + k*D*1440` to `E + k*D*1440`. D and T are whole numbers of at least 1 (no upper limit), otherwise `bad_value`. The bookings are made in the order of time, and each must meet all rules that a single booking must meet, given the ones before. When one is refused, the whole command is refused with the error of the first one (in time) that is refused, and nothing is booked: no booking number and no series number is used up, no message sent. Answers `series`, the number of the new series, `bookings`, the list of the new booking numbers in the order of time, and `minutes`. Series numbers are 1, 2, 3, ... over all rooms, counted apart from booking numbers, and are never used again.

### series-bookings
A booking of a series is a booking like any other: it takes the next booking number, is listed by `bookings` with the same fields (without its series), and can be cancelled or moved by itself (while it has not started). It stays part of its series when it is moved, also to another room. A booking made by `book` belongs to no series.

### cancel-series
`{"do": "cancel_series", "series": N}` cancels all bookings of series N that still exist and have not started, wherever they were moved, and answers `cancelled`, how many there were; started ones stay as they are. A series that does not exist, or has no such booking left (also because each was cancelled singly or has started), is refused with `unknown_series`.

### block
`{"do": "block", "room": R, "start": S, "end": E}` blocks room R (and with it the rooms in its way) from S to E (times as in `times`, may span several days) and answers `block`, the number of the new block. Every booking of R, and of every room in its way (see `in-the-way`), that overlaps this time (not one that only touches it, whatever the gap) is cancelled, of a series or not, also one outside the opening hours; but a started booking stays. A `start` before now is `past`. Block numbers are 1, 2, 3, ... over all rooms, counted apart from other numbers, and are never used again. Blocks may overlap each other; the opening hours, quotas and other blocks do not restrict making one.

### unblock
`{"do": "unblock", "block": B}` ends block B. Cancelled bookings do not come back. Other blocks stay, also where they overlap it.

### blocks
`{"do": "blocks", "room": R}` answers `blocks`, the list of `{"block": B, "start": S, "end": E}` of the blocks of room R that have not ended, highest number first (see `list-order`).

### usage
`{"do": "usage", "week": W}` (`week` optional, see `day-and-week`) answers `rooms`, a list of `{"room": R, "minutes": M}` with every room (also joined rooms and rooms with M = 0; empty if there are no rooms), in the order of `room-list-order`. M is the total length (`end - start`) of the existing bookings in week W that count for R: those of R itself and those of every joined room R is a part of. So a booking of a joined room counts for that room and for each of its parts, but not for other joined rooms sharing a part; a booking of a part does not count for the joined room. It changes nothing itself.

### plan
`{"do": "plan", "day": D}` (`day` optional, see `day-and-week`) answers `bookings`, the list of `{"booking": N, "room": R, "start": S, "end": E, "person": P, "people": N, "confirmed": C}` of all existing bookings of day D (those with `start // 1440 = D`) in all rooms, joined rooms too; each once, with its own room. It is sorted by `start`, and bookings with the same start by their rooms in the order of `room-list-order`. C is `true` if the booking is confirmed (see `confirm`, `confirm-again`), else `false`, also while no confirmation is needed. It changes nothing itself.

### rename-person
`{"do": "rename_person", "person": P, "name": Q}` renames person P to Q, see `person-everywhere`, and answers no further field. It is never refused: P need not be known (then nothing of Q changes), and with Q equal to P nothing changes. Q is kept as given (case and blanks matter). If Q already has anything (bookings, waiting requests, messages, quota), the two become one person: the messages of both are listed in the order in which they were sent (those of one command keep their order by booking number), and Q's quota stays; only when Q has none (never set, or set to `null`) does P's quota become Q's. Afterwards P is unknown: no bookings, waiting requests, messages or quota; the name can be used again and then is a new person. It sends no message. Bookings and waiting requests keep everything else (number, room, time, `people`, series, confirmation), also started bookings. Quota does not refuse the merge, see `quota-keeps-bookings`. The waiting requests are then tried as after every command.

## Design decisions

### modules
`main.py` does input and output only; `booking_system.py` holds the state and one method per command; `values.py` holds `Refused` and the checks of values; `messages.py` holds `Messages`, which keeps the messages of all persons; `numbered.py` holds `NumberedList`, which keeps waiting requests or blocks and their numbers; `waiting.py` holds `WaitingRequest`; `blocks.py` holds `Block`; `entry.py` holds `Slot` (number, room, time and overlap, shared by bookings, waiting requests and blocks) and `Entry` (a `Slot` of a person, shared by bookings and waiting requests).

### refusals
A refusal is raised as `Refused(code)` and turned into the answer in one place, `BookingSystem.answer`.

### room-lists
Every list of rooms in an answer is built by `room_listings` in `booking_system.py`, which takes how to show each room (`Room.listing` unless told otherwise). The order of rooms is stated once, in `in_list_order`, used by `room_listings`, by `find` and by `plan` (for bookings with the same start).

### check-order
Each command method checks in the order of `error-order` and changes state only after all checks.

### placing-bookings
Every command that puts a booking to a time checks it with `BookingSystem.require_bookable` (past, seats, hours, blocks, quota, overlap and gap, in the order of `error-order`), giving it the booking as it would be; a moved booking keeps its number, by which its new place replaces its old one in what is checked, so it neither blocks itself nor counts twice. Bookings placed at once (`swap`) are given together: each rule is checked for all of them before the next, so the error follows `error-order`. Its answer takes `minutes` from `BookingSystem.booked_minutes`, given the bookings it placed. Commands that make new bookings do so through `BookingSystem.book_all`, which checks all of them (each against the earlier ones, passed as `planned`) before it makes the first, so a refusal leaves nothing behind. Waiting requests are booked through it too (`BookingSystem.try_waiting`, called only by `BookingSystem.answer`, so no command tries them itself).

### changing-bookings
Commands change `BookingSystem.bookings` only through `put_booking` (make or move) and `drop_booking` (end) (only the person of a booking is changed directly, by `rename_person`, see `renaming-a-person`); these note the message (`drop_booking` none for a started booking). `BookingSystem.answer` sends the noted messages after an accepted command, sorted by booking number, so no command sends or sorts itself. A change that neither moves nor ends a booking (like `confirm`, which sets `Booking.confirmed`) must not use `put_booking`, which would send `moved`. `put_booking` takes the confirmation away when `Booking.place` changes, so no command does that itself.

### time-rules
What the rules allow in time is stated once and used both to check a booking and to find free time: `Hours.window` is the open span of a day, `Slot.blocked_span` the span a booking or a block, with a gap around it, keeps others out of (`BookingSystem.too_close` applies it to both; `block` cancels by overlap alone, without a gap). Which rooms affect each other is stated once, in `Room.in_way_of` (their `footprint`s meet) and used through `BookingSystem.names_in_way`; the gap between two such rooms is `BookingSystem.gap_between`. `BookingSystem.free_spans` takes the window and removes all blocked spans. `find` searches the `free_spans` of the rooms with enough seats (`Room.holds`, also used by `require_bookable`). That nothing starts before now is stated in `BookingSystem.has_started`; `require_unstarted` refuses with it (in `require_bookable` for new places, in `cancel`, `move`, `block` and `confirm` directly), `free_spans` blocks the time before now, and `cancel_series`, `block`, `drop_booking`, `set_present` and `cancel_unconfirmed` use it to pass over, silence or end what has started (or, in the last, to leave it alone). A new command that changes or ends an existing booking must check it (`rename_person` is the exception, see `past`). A new rule about time goes into both `require_bookable` and `free_spans`; a rule about people or persons, like the quota, only into `require_bookable`.

### listing-commands
A command that only reads and answers a list is entered in `commands` and, with the name of its list field, in `list_fields`; that gives it `first` without further code. It returns the whole list, already in order.

### renaming-a-person
`BookingSystem.rename_person` renames everything kept under a person's name: bookings and waiting requests (`rename_entries`, which does not use `put_booking`, so no message is sent and confirmations stay), the quota (`rename_quota`) and messages (`Messages.rename`; `Messages.sent` is one list of all persons in the order of sending, so merging needs no sorting). Anything new that is kept by person must be renamed there.

### ending-with-a-room
`BookingSystem.remove_room` ends everything that belongs to a room: bookings through `drop_booking` (so they are messaged, unless started), waiting requests and blocks through `NumberedList.remove_room`, the rest (seats, gap, parts) with the `Room` itself, all of it in `end_room`, which `remove_room` calls for the room and for every joined room it is a part of. Anything new that is kept for a room must either sit in `Room` or be ended there.
