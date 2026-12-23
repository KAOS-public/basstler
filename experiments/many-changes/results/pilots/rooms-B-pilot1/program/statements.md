# Statements

The commands of the program: `add_room`, `rooms`, `book`, `move`, `cancel`, `bookings`, `set_hours`, `set_gap`, `free`, `messages`, `book_series`,
`cancel_series`, `set_quota`, `waiting`, `cancel_waiting`, `block`, `unblock`,
`remove_room`, `swap`, `find`.

## Standing (hold for every command)

### line-protocol (standing)
The program is started with `python3 main.py`. It reads one JSON object per line
from standard input and writes exactly one JSON object per line to standard
output, the answer to that command, before it reads the next line. The field
`do` names the command. Blank lines are skipped without an answer.
- `add_room`, `rooms`, `book`, `move`, `cancel`, `bookings`, `set_hours`,
  `set_gap`, `free`, `messages`, `book_series`, `cancel_series`, `set_quota`,
  `waiting`, `cancel_waiting`, `block`, `unblock`, `remove_room`, `swap`, `find`:
  one answer line each.

### answer-shape (standing)
An accepted command answers `{"ok": true}` plus exactly the fields its own
statement names. A refused command answers `{"ok": false, "error": "<code>"}`.
- `add_room`: no further fields.
- `rooms`: `rooms`.
- `book`: `booking`, or instead `waiting`, a number, when it is accepted as a
  waiting request (see waiting-request).
- `move`: no further fields.
- `cancel`: no further fields.
- `bookings`: `bookings`.
- `set_hours`: no further fields.
- `set_gap`: no further fields.
- `free`: `free`.
- `messages`: `messages`.
- `book_series`: `series` and `bookings`.
- `cancel_series`: `cancelled`.
- `set_quota`: no further fields.
- `waiting`: `waiting`, a list.
- `cancel_waiting`: no further fields.
- `block`: `block`.
- `unblock`: no further fields.
- `remove_room`: no further fields.
- `swap`: no further fields.
- `find`: `room` and `start`.

### error-order (standing)
When several errors apply, the answer is the first of: `unknown_command`,
`bad_value`, `unknown_room`, `unknown_booking`, `unknown_series`,
`unknown_waiting`, `unknown_block`, `exists`,
`too_small`, `outside_hours`, `blocked`, `over_quota`, `taken`, `nothing_free`.
(`over_quota` was added with quotas. `too_small` was added with seats, `outside_hours` with opening hours,
`nothing_free` with finding a time,
`unknown_series` with series, `unknown_waiting` with waiting, `unknown_block` and
`blocked` with blocking.)
`unknown_command` is decided before any field is looked at.
- `add_room`: `bad_value`, then `exists`.
- `rooms`: is never refused.
- `book`: `bad_value`, then `unknown_room`, then `too_small`, then
  `outside_hours`, then `blocked`, then `over_quota`, then `taken`. With `"wait": true` it is
  not refused with `taken`.
- `move`: `bad_value`, then `unknown_room`, then `unknown_booking`, then
  `too_small`, then `outside_hours`, then `blocked`, then `over_quota`, then
  `taken`.
- `cancel`: only `unknown_booking`.
- `bookings`: only `unknown_room`.
- `set_hours`: only `bad_value`.
- `set_gap`: `bad_value`, then `unknown_room`.
- `free`: `bad_value`, then `unknown_room`.
- `messages`: is never refused.
- `book_series`: `bad_value`, then `unknown_room`, then the error of the first
  of its bookings that is refused (see book-series).
- `cancel_series`: only `unknown_series`.
- `set_quota`: only `bad_value`.
- `waiting`: only `unknown_room`.
- `cancel_waiting`: only `unknown_waiting`.
- `block`: `bad_value`, then `unknown_room`.
- `unblock`: only `unknown_block`.
- `remove_room`: only `unknown_room`.
- `swap`: `bad_value`, then `unknown_booking` (of either), then `too_small`,
  `outside_hours`, `blocked`, `over_quota`, `taken`. The order counts across both
  new places: if one is refused with `taken` and the other with `too_small`, the
  answer is `too_small`, whichever is `first`.
- `find`: `bad_value`, then `nothing_free`.

### refusal-changes-nothing (standing)
A refused command changes nothing; in particular it uses up no booking number, no
series number, no waiting number and no block number, and no waiting request is tried after it
(see waiting-retried).
- `add_room`: a refused one leaves the existing room, its seats and its
  bookings.
- `rooms`: never changes anything.
- `book`: a refused one stores nothing, no waiting request either, and the next
  numbers stay.
- `move`: a refused one leaves the booking in its old room at its old time.
- `cancel`: a refused one removes nothing.
- `bookings`: never changes anything, accepted or refused.
- `set_hours`: a refused one leaves both hours as they were.
- `set_gap`: a refused one leaves every room's gap as it was.
- `free`: never changes anything, accepted or refused.
- `messages`: never changes anything.
- `book_series`: a refused one stores none of its bookings, also not those
  before the refused one, sends no message and uses up no number.
- `cancel_series`: a refused one removes nothing.
- `set_quota`: a refused one leaves the person's quota as it was.
- `waiting`: never changes anything itself, accepted or refused.
- `cancel_waiting`: a refused one ends no request.
- `block`: a refused one closes nothing, cancels nothing and uses up no number.
- `unblock`: a refused one ends no block.
- `remove_room`: a refused one removes no room, cancels nothing and ends no
  waiting request and no block.
- `swap`: a refused one leaves both bookings in their old rooms at their old
  times, also when only one new place is refused.
- `find`: never changes anything itself, accepted or refused.

### room-list-order (standing)
Every list of rooms in any answer is sorted by seats, the smallest first, and
rooms with equally many seats by name (plain text comparison, by code point).
- `add_room`: answers with no list of rooms.
- `rooms`: its `rooms` is sorted this way.
- `book`: answers with no list of rooms.
- `move`: answers with no list of rooms.
- `cancel`: answers with no list of rooms.
- `bookings`: lists bookings of one room, not rooms; see bookings-list.
- `set_hours`: answers with no list of rooms.
- `set_gap`: answers with no list of rooms.
- `free`: lists stretches of time, not rooms; see free-times.
- `messages`: lists messages, not rooms; see messages-list.
- `book_series`: lists booking numbers, not rooms; see book-series.
- `cancel_series`: answers with no list of rooms.
- `set_quota`: answers with no list of rooms.
- `waiting`: lists requests of one room, not rooms; see waiting-list.
- `cancel_waiting`: answers with no list of rooms.
- `block`: answers with no list of rooms.
- `unblock`: answers with no list of rooms.
- `remove_room`: answers with no list of rooms; a removed room is in no list.
- `swap`: answers with no list of rooms.
- `find`: answers with no list of rooms; among the rooms possible at the
  earliest time it names the first in this order (see find-time).

### booked-within-hours (standing)
No command puts a booking to a time that does not lie within one day and within
the opening hours then in force (see within-hours). Bookings made before the
hours changed stay as they are.
- `add_room`: puts no booking to a time.
- `rooms`: puts no booking to a time.
- `book`: refused with `outside_hours`, also with `wait`.
- `move`: refused with `outside_hours`, also when the booking already lay
  outside the hours and keeps its time.
- `cancel`: puts no booking to a time; it also cancels a booking that is now
  outside the hours.
- `bookings`: puts no booking to a time; it also lists bookings that are now
  outside the hours.
- `set_hours`: moves and removes no booking.
- `set_gap`: puts no booking to a time.
- `free`: puts no booking to a time; it names only times within the hours.
- `messages`: puts no booking to a time; old messages may name times that are
  now outside the hours.
- `book_series`: refused with `outside_hours`, for all its bookings.
- `cancel_series`: puts no booking to a time; it also cancels bookings that are
  now outside the hours.
- `set_quota`: puts no booking to a time.
- `waiting`: puts no booking to a time.
- `cancel_waiting`: puts no booking to a time.
- `block`: puts no booking to a time; it also cancels overlapped bookings that
  are now outside the hours.
- `unblock`: puts no booking to a time.
- `remove_room`: puts no booking to a time; it also cancels bookings that are
  now outside the hours.
- `swap`: refused with `outside_hours` if either new time does not lie within the
  hours, also when the booking that had that time lay there already.
- `find`: puts no booking to a time; the time it names lies within the hours.

A waiting request is booked only within the hours in force then (see
waiting-retried).

### gap-kept (standing)
No command puts a booking to a time that leaves less than the room's gap then in
force between it and another booking of that room, before or after it (see
gap-between). Bookings that are closer than a gap set later stay as they are.
- `add_room`: puts no booking to a time; the new room's gap is 0.
- `rooms`: puts no booking to a time.
- `book`: refused with `taken`; with `wait` it becomes a waiting request.
- `move`: refused with `taken`, also when the booking already was too close to
  another and keeps its time.
- `cancel`: puts no booking to a time; a cancelled booking needs no gap.
- `bookings`: puts no booking to a time; it also lists bookings that are closer
  than the gap.
- `set_hours`: puts no booking to a time.
- `set_gap`: moves and removes no booking.
- `free`: puts no booking to a time; its stretches keep the gap.
- `messages`: puts no booking to a time.
- `book_series`: refused with `taken`, also when two bookings of the series
  itself would be closer than the gap.
- `cancel_series`: puts no booking to a time.
- `set_quota`: puts no booking to a time.
- `waiting`: puts no booking to a time.
- `cancel_waiting`: puts no booking to a time.
- `block`: puts no booking to a time; gaps do not matter towards a block, so a
  booking that only touches it, or is nearer to it than the gap, stays.
- `unblock`: puts no booking to a time.
- `remove_room`: puts no booking to a time.
- `swap`: refused with `taken` if either new place is too close to a third
  booking, or the two new places are too close to each other (two bookings of one
  room that already were closer than the gap cannot be swapped).
- `find`: puts no booking to a time; the time it names keeps the gap.

A waiting request is booked only if it keeps the gap (see waiting-retried).

### quota-kept (standing)
No command creates or moves a booking so that afterwards its person has more
minutes booked in the week of that booking than the person's quota then in force
(see week-minutes); such a command is refused with `over_quota`. As many minutes
as the quota is accepted. Bookings that exceed a quota set later stay.
- `add_room`: creates and moves no booking.
- `rooms`: creates and moves no booking.
- `book`: refused with `over_quota`.
- `move`: refused with `over_quota`, judged by the week of the new time and the
  booking's person, its old time not counted. Also refused when the person is
  already over the quota in that week and the move would not add minutes (same
  time, or shorter but still too much).
- `cancel`: creates and moves no booking; it is accepted also when the person
  stays over the quota.
- `bookings`: creates and moves no booking.
- `set_hours`: creates and moves no booking.
- `set_gap`: creates and moves no booking.
- `free`: creates and moves no booking; quotas do not change its answer.
- `messages`: creates and moves no booking.
- `book_series`: refused with `over_quota`; the bookings of the series before
  the one checked count too, each in its own week.
- `cancel_series`: creates and moves no booking.
- `set_quota`: creates, moves and removes no booking.
- `waiting`: creates and moves no booking.
- `cancel_waiting`: creates and moves no booking.
- `block`: creates and moves no booking; the cancelled ones no longer count.
- `unblock`: creates and moves no booking.
- `remove_room`: creates and moves no booking; the cancelled ones no longer
  count.
- `swap`: refused with `over_quota`, judged for each of the two by its person and
  the week of its new time; neither old time counts, both new ones do (both when
  they are of the same person). Also refused when a person is already over the
  quota in that week and the swap would not add minutes.
- `find`: creates and moves no booking; it names no person, and quotas do not
  change its answer.

A waiting request is booked only if it keeps the quota (see waiting-retried).

### free-follows-booking-rules (standing)
Every rule about when a booking is possible, also one added later, counts for
`free`: a time is free exactly if a booking there would be accepted as far as
time is concerned. Rules about people (seats, persons, their quotas) do not
count.
- `add_room`: a new room has no bookings and gap 0, so each of its days is free
  for the whole opening hours.
- `rooms`: has no effect on free times.
- `book`: the new booking and the room's gap around it are no longer free.
  `too_small` is a rule about people and does not count.
- `move`: the old time becomes free and the new one is taken, in the old and the
  new room. `free` does not leave any booking out, although a `move` of that
  booking may use its own old time.
- `cancel`: the cancelled booking's time and gap are free again.
- `bookings`: has no effect on free times.
- `set_hours`: the new hours limit the free times of every day, past and future.
- `set_gap`: the new gap counts at once, also around bookings made before.
- `free`: is what this statement is about.
- `messages`: has no effect on free times.
- `book_series`: each of its bookings takes its time and gap, like one of
  `book`.
- `cancel_series`: the times and gaps of the cancelled bookings are free again.
- `set_quota`: has no effect on free times: a quota is a rule about a person.
- `waiting`: has no effect on free times.
- `cancel_waiting`: has no effect on free times.
- `block`: its time is not free, without any gap around it; the times and gaps of
  the bookings it cancels are no longer taken by them.
- `unblock`: its time is free again, unless something else takes it.
- `remove_room`: the room is gone, so `free` refuses its name with
  `unknown_room`; a new room of that name is free like any new room.
- `swap`: afterwards the two new places and the gaps around them are taken and
  the old ones are not. `free` does not leave any booking out, although a `swap`
  may use the old places of its two.
- `find`: names only times that are free in this sense (see find-time).

Waiting requests block no time; only the bookings made from them do.

### booking-messages (standing)
Whenever a command creates, moves or ends a booking, the booking's person gets
exactly one message for that booking:
`{"kind": K, "booking": N, "room": R, "start": S, "end": E}`, with K `booked`
(created), `moved` or `cancelled` (ended), N the booking's number, and R, S, E
the room and time the booking has after the command (for `cancelled`: had last).
When one command affects several bookings, their messages are sent in the order
of the booking numbers. A message never changes later, whatever happens to its
booking. A refused command sends none.
- `add_room`: affects no booking; sends none.
- `rooms`: sends none.
- `book`: sends `booked` for the new booking.
- `move`: sends `moved` with the new room and time, also when both stay as they
  were.
- `cancel`: sends `cancelled` with the room and time the booking had.
- `bookings`: sends none.
- `set_hours`: moves and ends no booking, also none now outside the hours; sends
  none.
- `set_gap`: moves and ends no booking, also none now too close; sends none.
- `free`: sends none.
- `messages`: sends none.
- `book_series`: sends `booked` for each new booking, in the order of their
  numbers.
- `cancel_series`: sends `cancelled` for each booking it cancels, in the order
  of the booking numbers, with the room and time that booking had.
- `set_quota`: moves and ends no booking, also none now over the quota; sends
  none.
- `waiting`: sends none.
- `cancel_waiting`: sends none; a waiting request is not a booking.
- `block`: sends `cancelled` for each booking it cancels, in the order of the
  booking numbers, with the room and time that booking had.
- `unblock`: sends none; cancelled bookings do not come back.
- `remove_room`: sends `cancelled` for each booking of the room, in the order of
  the booking numbers, with the room and time that booking had.
- `swap`: sends `moved` for both, each with its new room and time, the lower
  booking number first, whichever is `first`.
- `find`: sends none.

A waiting request gets no message when it is accepted or cancelled. When it is
booked (see waiting-retried), its person gets `booked`, after the messages of
the command that came before.

### waiting-retried (standing)
After every accepted command, whatever it is, all waiting requests that have not
ended are tried once, in the order of their numbers. Each that can then be
booked under all rules of `book` (given the bookings, hours, gaps and quotas
then, including the bookings just made from earlier requests) becomes a normal
booking with the next booking number, belongs to no series, and ends as a
waiting request. The others keep waiting. The command's answer is what it would
be without this: it does not mention it and does not yet show it. A refused
command tries none.
- `add_room`: tried after it.
- `rooms`: tried after it.
- `book`: tried after it, also when it only added a waiting request.
- `move`: tried after it; the old time may now be free.
- `cancel`: tried after it; the cancelled time may now be free.
- `bookings`: tried after it; its list does not show bookings made then.
- `set_hours`: tried after it; new hours may allow a request.
- `set_gap`: tried after it; a smaller gap may allow a request.
- `free`: tried after it.
- `messages`: tried after it; its list does not show messages sent then.
- `book_series`: tried once after the whole series.
- `cancel_series`: tried once after all its bookings are cancelled.
- `set_quota`: tried after it; a higher or no quota may allow a request.
- `waiting`: tried after it; its list is the one before.
- `cancel_waiting`: tried after it; the ended request is not tried.
- `block`: tried after the block is made and its bookings are cancelled, so no
  request is booked into the block.
- `unblock`: tried after it; the block's time may now be free.
- `remove_room`: tried after the room is gone and its requests have ended;
  quota freed by it may allow a request for another room.
- `swap`: tried once, after both have their new places.
- `find`: tried after it; as it changes nothing, no request can be booked then
  that could not before.

### blocks-kept (standing)
No booking may overlap a block of its room: it may end where the block starts or
start where the block ends, whatever the room's gap. A command that would put one
there is refused with `blocked`. Blocks of other rooms do not matter.
- `add_room`: puts no booking to a time; the new room has no blocks.
- `rooms`: puts no booking to a time; blocked rooms are listed as any other.
- `book`: refused with `blocked`, also with `wait`.
- `move`: refused with `blocked`, judged by the new room and time.
- `cancel`: puts no booking to a time.
- `bookings`: puts no booking to a time; blocks are not listed.
- `set_hours`: puts no booking to a time.
- `set_gap`: puts no booking to a time.
- `free`: puts no booking to a time; its stretches leave out blocks.
- `messages`: puts no booking to a time.
- `book_series`: refused with `blocked`, for all its bookings.
- `cancel_series`: puts no booking to a time.
- `set_quota`: puts no booking to a time.
- `waiting`: puts no booking to a time; blocked requests are still listed.
- `cancel_waiting`: puts no booking to a time.
- `block`: cancels every booking of its room that overlaps it.
- `unblock`: puts no booking to a time; other blocks stay in force.
- `remove_room`: puts no booking to a time; the room's blocks end with it.
- `swap`: refused with `blocked` if either new place overlaps a block of its room.
- `find`: puts no booking to a time; the time it names overlaps no block of
  the room it names.

A waiting request is booked only if it overlaps no block; until then it keeps
waiting.

## Rules

### time
Times are whole minutes counted from the beginning of day 0; a day has 1440
minutes. A time may lie on any day.

### unknown-command
A `do` that is none of the commands (also one that is not text) is refused with
`unknown_command`.

### add-room
`{"do": "add_room", "room": R, "seats": N}` adds room R with N seats. A name in
use is refused with `exists`, also when N differs. The name of a removed room is
not in use (see remove-room). (`seats` was added because
rooms now have seats.)

### valid-seats
N must be a JSON integer (`8.0` and text are not) of at least 1, otherwise
`bad_value`.

### rooms-list
`{"do": "rooms"}` answers with `rooms`, the list of `{"room": R, "seats": N}` of
all rooms (empty if there is none), in the order of room-list-order.

### book
`{"do": "book", "room": R, "start": S, "end": E, "person": P,
"people": K}` books R for P and K people from S up to, not including, E, and
answers with `booking`, its number. The field `people` may be left out; then K
is 1. (`people` was added because rooms now have seats.)

### valid-people
If `people` is given, it must be a JSON integer (`2.0`, text and `null` are not)
of at least 1, otherwise `bad_value`.

### enough-seats
A booking for more people than the room has seats is refused with `too_small`;
as many people as seats is accepted. Bookings at other times do not count
towards the seats.

### booking-numbers
Accepted bookings are numbered 1, 2, 3, ... across all rooms. A number is never
given again, also not after a cancel.

### move
`{"do": "move", "booking": N, "room": R, "start": S, "end": E}` gives booking N
the room R (its own or another) and the time S to E. It keeps its number,
person and people; its old room and time are free afterwards. All rules for a
new booking hold for the new place and time (valid-times, known-room,
enough-seats with the booking's people, within-hours, no-overlap), except that
the booking's own old time is no obstacle. So it may be moved to a time that
overlaps its old one, or to exactly where it is. A move uses up no booking
number.

### swap
`{"do": "swap", "first": N, "second": M}` lets bookings N and M exchange their
rooms and times: N gets the room, start and end M had, and M those N had. Each
keeps its number, person, people and series. All rules for a new booking hold for
both new places (within-hours, blocks-kept, no-overlap, gap-between, quota-kept,
and enough-seats with the people of the booking that comes there), given all
other bookings and the other of the two at its new place; the old places of the
two are no obstacle. Both change or neither does. A swap uses up no number.

### valid-swap
`first` and `second` naming the same booking is refused with `bad_value`. This is
so for any two equal values, also when there is no such booking. Different values
of which one is not the number of an existing booking are refused with
`unknown_booking` (see known-booking).

### valid-times
S and E must be JSON integers (`540.0`, `1.5` and text are not) with S at least
0 and E greater than S, otherwise `bad_value`.

### known-room
`book`, `book_series`, `move`, `bookings`, `set_gap`, `free`, `waiting`, `block` and `remove_room` on a room that does not
exist (never added, or removed and not added again) are refused with
`unknown_room`.

### waiting-request
`book` may carry `wait`. With `"wait": true`, a booking that would be refused
with `taken` (overlap or gap) is instead accepted as a waiting request for the
same room, time, person and people, and answers `{"ok": true, "waiting": W}`
with W its number. Every other error refuses it as without `wait`. A booking
that can be made is made at once and answers with `booking`. Without `wait`, or
with any value other than `true`, nothing waits. A waiting request is not a
booking: it blocks no time, uses no booking number, counts towards no quota and
is not listed by `bookings`.

### waiting-numbers
Waiting requests are numbered 1, 2, 3, ... across all rooms, counted apart from
booking and series numbers. A number is never given again.

### waiting-list
`{"do": "waiting", "room": R}` answers with `waiting`, the list of
`{"waiting": W, "start": S, "end": E, "person": P, "people": K}` of the requests
for R that have not ended, sorted by W.

### cancel-waiting
`{"do": "cancel_waiting", "waiting": W}` ends waiting request W. If there is no
request W, or it has ended (cancelled or booked), it is refused with
`unknown_waiting`, whatever value W is (also `null` or text).

### no-overlap
Two bookings in one room may touch (one ends where the other starts) but not
overlap, otherwise `taken`. Different rooms do not affect each other. In a
`move` the booking being moved does not count (added with moving), in a `swap`
neither of the two at its old place (added with swapping). A room with a
gap also needs that much time between them (added with gaps; see gap-between).

### set-gap
`{"do": "set_gap", "room": R, "minutes": M}` sets the gap between bookings of
room R, for cleaning, to M minutes. Each room has its own gap, at the start 0.
It may be given any number of times; the last accepted one counts. It is
accepted also when existing bookings are closer than M.

### valid-gap
M must be a JSON integer (`15.0` and text are not) of at least 0, otherwise
`bad_value`. There is no upper limit.

### gap-between
A booking from S to E in a room with gap G is refused with `taken` if for any
other booking of that room, from S2 to E2, both S < E2 + G and S2 < E + G. So
exactly G minutes between them is accepted, G - 1 is not. The gap counts across
midnight too. It is needed only between bookings: not towards the opening hours
(a booking may start at `open` or end at `close`), nor towards time 0. In a
`move` the booking's own old time needs no gap, in a `swap` neither old place of
the two (added with swapping).

### within-hours
Day d (0, 1, 2, ...) begins at minute d * 1440. A booking from S to E lies within
one day and within the hours if, for the day d in which S lies,
d * 1440 + open <= S and E <= d * 1440 + close. So it may start exactly at
`open` and end exactly at `close`, and an E at the very end of day d (the minute
(d + 1) * 1440) still belongs to day d.

### set-hours
`{"do": "set_hours", "open": O, "close": C}` sets the opening hours of every day,
past and future, to O and C, in minutes from the beginning of the day. It may be
given any number of times; the last accepted one counts. At the start O is 0 and
C is 1440. It is accepted also when existing bookings lie outside the new hours.

### valid-hours
O and C must be JSON integers (`480.0` and text are not) with O at least 0, C
greater than O and C at most 1440, otherwise `bad_value`.

### cancel
`{"do": "cancel", "booking": N}` cancels booking N, which frees its time. If
there is no booking N, or it was cancelled (also by a block, `cancel_series` or
`remove_room`),
it is refused with `unknown_booking`.

### known-booking
`move`, like `cancel`, is refused with `unknown_booking` when `booking` (for
`swap`: `first` or `second`; added with swapping) is not
the number of a booking that exists and is not cancelled, whatever value it is.

### bookings-list
`{"do": "bookings", "room": R}` answers with `bookings`, the list of
`{"booking": N, "start": S, "end": E, "person": P, "people": K}` of the bookings
in R that are not cancelled, sorted by `start`. (`people` was added because
bookings now carry it.) A booking of a series is listed like any other, without
its series.

### free-times
`{"do": "free", "room": R, "day": D}` answers with `free`, the list of
`{"start": S, "end": E}` of the longest stretches of day D in which any booking
(any S2 to E2 with S <= S2 < E2 <= E) of room R would be accepted, earliest
first. S and E are times as in `time`, counted from the beginning of day 0, not
of day D. The list is empty if nothing is free. Every stretch is at least one
minute long. So the stretches are the opening hours of day D without, for every
booking of R from S2 to E2 (of any day, also outside the hours) and R's gap G,
the time from S2 - G to E2 + G, and without the time of every block of R that has
not ended (without gap; added with blocking).

### find-time
`{"do": "find", "people": K, "minutes": M, "day": D}` answers with `room` (a
room name) and `start`: the earliest time S of day D at which some room with at
least K seats is free from S to S + M, that is, a booking there would be
accepted as far as time is concerned (opening hours, bookings of any day with
the room's gap, blocks; see free-times). S is counted from the beginning of day
0. When several rooms are possible at S, `room` is the first of them in the
order of room-list-order. Persons, quotas and waiting requests do not matter.
It books and reserves nothing. When there is no such time (also when there is no
room, or none has K seats, or M is longer than the opening hours) it is refused
with `nothing_free`.

### valid-find
`people` (K) and `minutes` (M) must be JSON integers (`2.0`, text and `null` are
not) of at least 1, and `day` follows valid-day, otherwise `bad_value`. All
three must be given.

### block
`{"do": "block", "room": R, "start": S, "end": E}` closes room R from S up to,
not including, E, for repairs, and answers with `block`, its number. S and E
follow valid-times; the time may span several days and lie anywhere, in or
outside the opening hours. Blocks may overlap each other. Every booking of R that
overlaps S to E (S2 < E and S < E2), past or future, of a series or not, is
cancelled. What the block forbids afterwards is blocks-kept.

### block-numbers
Accepted blocks are numbered 1, 2, 3, ... across all rooms, counted apart from
all other numbers. A number is never given again.

### unblock
`{"do": "unblock", "block": B}` ends block B. If there is no block B, or it has
ended, it is refused with `unknown_block`, whatever value B is (also `null` or
text). It brings back no cancelled booking.

### remove-room
`{"do": "remove_room", "room": R}` removes room R. Every booking then in R, past
or future, of a series or not, also one moved there, is cancelled; a booking
moved out of R before stays. Every waiting request for R ends (so
`cancel_waiting` on it is refused with `unknown_waiting`) and every block of R
ends (so `unblock` on it is refused with `unknown_block`). Messages sent before
stay and keep the name R.

### name-reused
After `remove_room`, `add_room` with the same name makes a new room with only the
seats given: no bookings, waiting requests or blocks of the old one, and gap 0.
Booking, series, waiting and block numbers go on; none is given again.

### messages-list
`{"do": "messages", "person": P}` answers with `messages`, the list of all
messages ever sent to person P (see booking-messages), oldest first. Persons are
the same if their names are exactly equal. A person nobody heard of has an empty
list. Asking removes nothing: the next `messages` lists them again.

### book-series
`{"do": "book_series", "room": R, "start": S, "end": E, "person": P,
"people": K, "every": D, "times": T}` makes T bookings in R for P and K people:
the i-th (i = 0, 1, ..., T - 1) from S + i * D * 1440 to E + i * D * 1440.
`people` may be left out as in `book`. S, E and K follow valid-times and
valid-people. It answers with `series`, the series number, and `bookings`, the
list of the new booking numbers in the order of time. The bookings are made in
the order of time and each must meet all rules of `book`, given the existing
bookings and the ones of the series before it (so a large gap can make the
series clash with itself). If one is refused, the whole command is refused with
the error of the first one refused, and nothing is booked.

### valid-repetition
`every` (days) and `times` must be JSON integers (`7.0` and text are not) of at
least 1, otherwise `bad_value`. There is no upper limit.

### series-numbers
Accepted series are numbered 1, 2, 3, ... across all rooms, counted apart from
booking numbers. A number is never given again. A series of one booking
(`times` 1) is a series too.

### series-membership
A booking made by `book_series` belongs to that series as long as it exists,
also after a `move` to another time or room. It can be moved and cancelled
alone like any booking. A booking made by `book` belongs to no series.

### cancel-series
`{"do": "cancel_series", "series": N}` cancels all bookings of series N that
still exist, wherever and whenever they are now (past ones too), and answers
with `cancelled`, how many there were. If there is no series N, or none of its
bookings is left, it is refused with `unknown_series`, whatever value N is
(also `null` or text).

### set-quota
`{"do": "set_quota", "person": P, "minutes": M}` limits how many minutes person P
can have booked in one week to M; `null` for M means no limit. At the start no
person has a limit. Each person has their own quota. It may be given any number
of times; the last accepted one counts. It is accepted for any person, also one
without bookings, and also when existing bookings exceed M.

### valid-quota
M must be `null` or a JSON integer (`300.0` and text are not) of at least 0,
otherwise `bad_value`. There is no upper limit.

### week-minutes
Week 0 is day 0 to 6, week 1 is day 7 to 13, and so on; a booking lies in the
week of its day. A person's minutes in a week are the sum of E - S over all
bookings of that person that are not cancelled, in all rooms, that lie in the
week, whether made by `book` or `book_series`. Gaps and `people` do not count.
Persons are the same if their names are exactly equal.

### valid-day
D must be a JSON integer (`0.0` and text are not) of at least 0, otherwise
`bad_value`. There is no upper limit.

## Assumed input
Every command has the fields it needs (`people` of `book` and `book_series` is
the one that may be left out), `wait` may also be left out,
names are non-empty text, and JSON `true`
is never given for a number. Nothing is promised for other broken input.

## Design decisions

### one-room-list
Every list of rooms in an answer is built by `Building._room_list`, the only
place that orders rooms; a later command that lists rooms uses it too.

### memory-and-stdlib
Everything is kept in memory; only the Python standard library is used (pytest
for tests).

### layers
`main.py` does the line input and output; `booking/commands.py` maps a command
object to its answer; `booking/rooms.py` holds the state and the rules;
`booking/messages.py` keeps the messages sent; `booking/quotas.py` keeps the
quotas and checks them; `booking/waiting.py` keeps the waiting requests;
`booking/blocks.py` says what a block is, and each room holds its own blocks.

### refusals-are-exceptions
A rule refuses by raising `Refused(code)`; only `commands.answer` turns it into
an answer.

### one-placement-check
`Building._check_placement` holds the checks for putting a booking to a time
(`too_small`, `outside_hours`, `blocked`, `over_quota`, `taken` for overlap or gap); `book`, `book_series`,
`move` and `swap` use it, and so must any later command that gives a booking a time. `move` and `swap` go through
`Building._relocate`, which names the bookings being
moved, which are then no obstacle and do not count towards the quota.
`book_series` names the bookings planned before, which count towards it.
Booking a waiting request goes through
it too. (changed with moving, quotas, waiting and swapping)

### relocate-all-or-nothing
`Building._check_moves` checks every new place on a copy of its room holding the
other new ones, and changes nothing. It checks all places even after one is
refused and raises the error that takes precedence (`errors.first_of`, which
orders as error-order does; a new placement error must be added to
`PLACEMENT_ERRORS`). (added with swapping)

### free-shares-the-rules
`Building.free` takes the opening hours from `Hours.on`, the time a booking
takes from `Booking.blocked` and the room's blocks from `Room.blocks`, as
`_check_placement` does. A later rule about
time must be added to both `_check_placement` and `free`; a test compares `free`
with what `book` accepts.
`Building.find` looks only at the stretches of `free`, so it follows these rules
without doing anything. (added with finding a time)

### send-where-bookings-change
Every place in `Building` that creates, moves or ends a booking calls
`Messages.send` after the change, with the booking as it is afterwards (or was
last); a later command that does so must call it too. A command that affects
several bookings goes through them sorted by number: the order in which a room
stores its bookings is not that order. `Building._remove_all` does both for
cancelling several. (added with messages; `_remove_all` with removing rooms)

### series-all-or-nothing
`Building._plan` checks the bookings of a series one by one on a copy of the
room, adding each to the copy; numbers are given and messages sent only after
all have passed. So nothing ever has to be undone. (added with series)

### series-on-the-booking
A booking carries its series number (none for `book`), so `move` keeps it and
there is no second list to keep up to date. `Booking.listed` leaves it out of
`bookings`. (added with series)

### admit-in-answer
`commands.answer` calls `Building.admit_waiting` after every handler that was
not refused, so a new command gets this without doing anything. The handler's
fields are made before, so they do not show what it books. (added with waiting)

### room-owns-its-state
What belongs to a room (seats, gap, bookings, blocks) is held in its `Room`, so
removing the room drops it all. Waiting requests are kept apart and name their
room, so `remove_room` ends them itself. Something new kept by room name must be
ended there too. (added with removing rooms)

### check-order-in-methods
Each operation checks in the order of error-order and changes state only after
all its checks have passed.
