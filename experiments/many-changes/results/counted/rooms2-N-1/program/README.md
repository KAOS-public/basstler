# Room booking

Run with `python3 main.py`; test with `python3 -m pytest`.
What the program must do is in `REQUIREMENTS.md`.

- `main.py`: reads command lines, writes answer lines.
- `commands.py`: one function per command, and the tables that list them.
- `store.py`: rooms and bookings in memory.
- `register.py`: numbered things that can be ended: waiting requests, blocks.
- `claim.py`: the fields that blocks, waiting requests and bookings share.
- `values.py`: checks of the values a command carries.
- `mailbox.py`: the messages to persons about their bookings.
- `spans.py`: overlap of and room between stretches of time.
- `errors.py`: the refusal of a command.

## Adding a command

- A command that changes something goes into `CHANGES` in `commands.py`.
- A command named `set_...` goes into `SETTINGS` instead. Its function returns
  the value valid until then, which is answered as `before`.
- Messages (REQUIREMENTS.md, 7) need nothing from a command as long as it
  creates and moves bookings through `Store._put` and ends them through
  `Store._end`. (Only `remove_room` drops started bookings through
  `Store._forget`, without a message.) `answer` sends them after the command, in the order of the
  booking numbers, one per booking: the last one noted.
- Waiting requests (REQUIREMENTS.md, 10) need nothing from a command: `answer`
  tries them after every accepted one, through `Store.book`, so a new rule in
  `Store.require_bookable` holds for them too.
- `Store._all_or_nothing` does not undo changes to the waiting requests.
- `Store._put` withdraws the confirmation of a booking whose room or time
  changes (REQUIREMENTS.md, 17), so a command that moves bookings need not.
- A command that puts a booking to a time must refuse what `book` refuses:
  see `Store.require_bookable`. It takes all bookings that the command places
  at once, so that none of their old places counts and the error order holds.
  A new rule there takes a booking and all bookings as they would be.
- The present time is `Store.now`. Nothing is put to a time that has started:
  `require_bookable` sees to that for bookings, `block` calls
  `Store.require_not_past` itself. A command that ends or changes existing
  bookings must treat started ones as REQUIREMENTS.md, 16 says.
- A command that makes several changes, any of which may be refused, makes them
  within `Store._all_or_nothing`, which undoes bookings, booking numbers and
  messages.
- A command that gives bookings a place and time answers with `minutes`: add
  `minutes_of_persons` to its fields, with all those bookings, after the change.
- A `day` is read with `values.day_of`, a `week` with `values.week_of`; both
  also give the default.
- `free` must agree with `book` (REQUIREMENTS.md, 6). A new rule about when a
  booking is possible goes into both `Store.require_bookable` and
  `Store.free_spans`. The times that bookings and blocks deny, gaps
  included, come from `Store.denied_spans` (for blocks through
  `Store.block_spans`), which serves both. Rules about people stay out of `free`; the quota is one of them.
- A command that only reads and answers with other than a list goes into
  `LOOKUPS`.
- `find` takes its times from `Store.free_spans`. A new rule about which rooms
  suit a number of people goes into `Store.earliest_free` too.
- A command that only reads and answers with a list goes into `LISTINGS`, which
  gives it `first`. Its function returns the whole list in its final order:
  highest number first, unless its requirement names another order.
- A list of rooms is sorted by seats, most first, then name: take the rooms from
  `Store.rooms()`, which has that order.
- Whatever is kept for a room, apart from its `Room`, must go with it in
  `Store._remove_with_contents`.
- Rooms can be in each other's way (REQUIREMENTS.md, 15): a room's time is
  also used by bookings and blocks of other rooms. Ask
  `Store._names_in_the_way` which rooms count, not whether the name is equal.
- A command that makes a room takes the name through `values.new_room_name`.
- Whatever is kept for a person must follow a new name in
  `Store.rename_person` (REQUIREMENTS.md, 20).
- The error order holds through the order of checks: each function checks
  values first, then looks up the room, then the booking, then conflicts.
