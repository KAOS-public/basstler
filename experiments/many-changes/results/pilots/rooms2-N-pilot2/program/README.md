# Room booking

Run with `python3 main.py`, test with `python3 -m pytest`.
What the program must do is in `REQUIREMENTS.md`; read it before changing anything.

- `main.py`: reads commands, writes answers
- `commands.py`: one function per command, and the table of commands
- `state.py`: rooms, bookings, blocks, quotas, confirmations and the present time
- `values.py`: checks that answer `bad_value`
- `errors.py`: refusals and their order

## Rules that new commands must obey
- A command that makes a room takes its name through `values.new_room_name`.
- Whatever is kept for a person is renamed by `State.rename_person`. Renaming
  changes bookings directly, also started ones: it gives no new place or time,
  so there is no message, no `past` and no new confirmation.
- Whatever is kept for a room lives in its `Room` or is removed by
  `State.remove_room`, so a new room of the same name starts with nothing.
- A command that only reads and answers with a list sets `list_field`, which
  gives it `first`.
- A list of things that have a number begins with the highest number, unless its
  requirement names another order (`bookings` is sorted by `start`).
- An answer that lists rooms builds the list with `commands.room_list`, which
  sorts it by seats, the most first, then by name. Whatever else goes by the
  order of rooms takes it from `commands.in_list_order`.
- A command whose name begins with `set_` answers with `before`, the value that
  was valid until then.
- A command takes its `day` or `week` through `values.day_of` or
  `values.week_of`, which check it and fill in the present one (from
  `State.now`) if left out.
- Nothing is put to a time that starts before now, and a booking that started
  before now is not changed (`past`). `State.require_bookable` checks the new
  time; a command that changes an existing booking, or puts anything else to a
  time, calls `State._require_not_past` itself (as `cancel` and `block` do).
  A command that works on many bookings leaves the started ones out (as
  `block` and `cancel_series` do). `free` begins no earlier than now.
- A command that puts a booking to a time or room checks it with
  `State.require_bookable`, so no booking lands outside the opening hours, in
  a block,
  or too close to another booking or a block (the gap), and no person exceeds
  their weekly quota.
- A command that gives bookings a place and time answers, besides its other
  fields, with `minutes`, built by `commands.booked_minutes` from all of these
  bookings.
- A rule about when a booking is possible (not one about people) also shapes
  the answer of `free`: put it into `Hours.span_on`, `State._taken_spans` or
  `State._blocked_spans`, which `State.require_bookable` and `State.free_times`
  share, or extend both.
- A refused command changes nothing at all: make every check before the first
  change, also when one command places several bookings.
- Bookings that one command places are obstacles to each other: hand those
  already checked to `State.require_bookable` as `planned`.
- A booking is confirmed only for its room and time: `State._put_booking` drops
  the confirmation when either changes. `State.confirm` alone sets it, and tells
  nobody.
- A command creates, moves and ends bookings only through `State._put_booking`
  and `State._end_booking` (from a method of `State`), which write the message
  to the person. `run_command` sends the messages after the command, sorted by
  booking number.
- `run_command` tries the waiting requests after every accepted command, also
  one that only reads; a command does nothing for this itself. They are booked
  through `State.book`, so every rule in `State.require_bookable` holds for them.
- What occupies a room also occupies every room in its way (`Room.in_the_way_of`,
  for joined rooms): look it up through `State._rooms_in_the_way_of`. Only the
  lists of one room and its removal go by the exact room.
- Check in the error order given in `errors.py`.
