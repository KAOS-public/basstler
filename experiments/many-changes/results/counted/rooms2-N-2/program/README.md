# Room booking

Run with `python3 main.py`, test with `python3 -m pytest`.

Read `REQUIREMENTS.md` before changing anything: some of its rules also bind
commands that do not exist yet.

| File | Holds |
| --- | --- |
| `main.py` | the input and output loop |
| `commands.py` | one function per command, and `first` |
| `values.py` | `bad_value` checks, including names of new rooms |
| `store.py` | rooms (also joined ones) with their gaps, quotas, bookings, blocks, waiting requests, opening hours and messages in memory |
| `errors.py` | error codes, in order of precedence |

Rules to apply by hand when adding a command:

- Make room names with `values.new_room_name`.
- A list of rooms is sorted by seats, the most first, then by name. Take
  the rooms from `Store.rooms()`, which has this order.
- A reading command with a list passes `list_field` to `@command`.
- A list of numbered things begins with the highest number unless its
  requirement names another order. (`bookings` and `plan` are sorted by `start`,
  `plan` then in the order of rooms; `waiting` uses the default.)
- A command whose name begins with `set_` answers with `before`, the value that
  was valid until then.
- A `day` or `week` field is a whole number of at least 0 (`bad_value`) and can
  be left out: then it is that of the present time, `Store.now`.
  Read them with `values.requested_day` and `values.requested_week`.
- Nothing is put to a time that starts before now (`past`):
  `_check_placement` sees to it for bookings, `Store.add_block` for blocks.
  A booking that started before now stays as it is: a command that changes or
  ends bookings by number refuses it with `past` (`Store._check_not_past`),
  one that ends several at once passes over it (`Store._starts_in_past`).
  Only `remove_room` removes it, without a message.
- A command that puts a booking to a time (new, moved, copied, ...) must pass
  `Store._check_placement`, which refuses what `book` refuses. Give it the
  booking as it would be afterwards: without a number if it is new (also a
  copy), with its number if it is moved, which leaves out its old time.
  Bookings that one command puts to their places together (`swap`) go into one
  call, so that all their old times are left out and the error that comes
  first in the order wins. A new rule is one more entry in its `rules`.
  Bookings that exist stay when the hours change.
- A joined room uses its parts. Whether two rooms are in each other's way is
  `Room.is_in_the_way_of`; whatever asks what stands against a booking takes
  bookings and blocks from `Store._in_the_way_of`, never only those of its own
  room. Between two rooms the larger gap counts (`Store._gap_between`). Lists
  such as `bookings` show only what belongs to exactly that room.
- A room's gap counts as `taken` too (`Timed.is_in_the_way`). It also holds
  between bookings that one command places. Bookings that exist stay when the
  gap changes.
- `free` (`Store.free_times`) tells when a booking would be accepted. A new or
  changed rule about when a booking is possible goes into both
  `_check_placement` and `free_times`. Rules about people (seats, persons) do
  not count for `free`.
- `find` (`Store.earliest_free`) takes its times from `free_times` and adds
  only the seats. It ignores persons and quotas.
- A person's quota limits their minutes per week (`Store._is_over_quota`, part
  of `_check_placement`). A command that gives a booking another person or a
  longer time has to pass it too. Bookings that exist stay when a quota
  changes. It is a rule about a person, so `free` ignores it.
- Such a command also answers with `minutes`: add `commands._minutes(store,
  placed)` to its fields, with all the bookings it placed, after placing them.
- Every booking that a command creates, moves or ends gives its person one
  message, except a past one that `remove_room` removes. `Store.book`,
  `book_series`, `move`, `swap`, `cancel`, `cancel_series`, `add_block` and
  `remove_room` see to that, so change bookings through them; a new way of changing them in `Store` has to call `_note`.
  `answer` then sends the command's messages by booking number.
- A refused command changes nothing. A command that places several bookings
  has to check them all, also against each other, before it changes anything:
  `Store._plan` does so for new bookings of one room, `Store.swap` for two
  bookings that are moved.
- Persons exist only as names on bookings, waiting requests, messages and
  quotas. Whatever else comes to be kept for a person has to be handled in
  `Store.rename_person` too.
- Waiting requests are tried after every accepted command by `commands.answer`
  (`Store.book_waiting`), so a new command needs nothing for that. They have
  to pass `_check_placement`, like any new booking. They are not bookings:
  they block no time, count for no quota or `minutes` and send no messages.
- `usage` (`Store.usage`) counts a booking's minutes for the rooms in
  `Room.counts_for`: its own room and, if that is joined, its parts. Unlike
  being in the way, this does not go from a part to the joined room.
- A booking of a series keeps its `series` when it is moved.
- A booking that gets a new place or time must be confirmed again.
  `Store._put_moved` sees to it, so change the room or time of an existing
  booking only through it.
- A room's name can be used again after `remove_room`, so whatever is kept
  for a room has to end in `Store.remove_room`. Messages, quotas and numbers
  are not the room's and stay.
- A block (`Store.add_block`) closes a room: `_check_placement` refuses with
  `blocked`, and `free_times` leaves it out. A booking must keep the gap from
  it as from a booking (`Store._keeps_too_close`), but `add_block` cancels only
  the bookings that overlap the block.
