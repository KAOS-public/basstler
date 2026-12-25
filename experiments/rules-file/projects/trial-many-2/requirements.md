## 1. Rooms of the guest house

The program keeps the bookings of a small guest house in memory. `python3 main.py` reads one JSON object per line from standard input and, before reading the next, writes the answer as one JSON object on one line of standard output. Nothing else is written. Lines that are not a JSON object do not occur. The order of keys never matters.

`action` says what to do. A request that is carried out is answered with `"ok": true` and the fields named for the action, if any; a refused one with exactly `{"ok": false, "error": "<text>"}`. Without a known `action` the error is `unknown action`.

- `add_room` with `room` (always 1 to 20 characters from `a`-`z` and `0`-`9`), `beds` (whole number, 1 to 10) and `price` (cents per night, whole number, 0 to 1000000). A missing or unfit field gives `bad room`, `bad beds` or `bad price`, the first that applies; after that, `room exists`.
- `list_rooms` answers `rooms`, a list of `{"room": "r1", "beds": 2, "price": 5000}`, sorted by `room`, comparing character codes.

## 2. Which error is reported

These rules hold for every action.

- An action's fields are checked first, in the order in which they are listed for it, before anything stored is looked at. The first field that is required but missing, or whose value does not fit, gives `bad <field>`, for example `bad beds`.
- Only then come the action's other errors, in the order in which they are listed. Only the first that applies is reported.
- Fields and errors that an action gains later are checked after those it already has, unless another place is given.
- A field with the value `null` counts as left out. Fields that the action does not know are ignored.
- A whole number is a JSON number written without fraction or exponent: `2.0`, `"2"` and `true` do not fit. `-0` is 0.

## 3. Guest register and names

`set_guest` with `guest` and optional `phone` (text of 1 to 30 characters, kept as written) registers a guest. If the guest is registered already, the phone is replaced, or removed if `phone` is left out. `list_guests` answers `guests`, a list of `{"guest": "Ann Lee", "phone": "555"}` sorted by `guest`; `phone` is `null` if there is none.

Lengths of texts count Unicode code points.

The following holds for the fields `guest` and `name` of every action:

- The value is a text. Spaces (only U+0020, no other white space) at both ends are dropped, and several spaces in a row become one. After that 1 to 40 characters must be left, otherwise the value does not fit.
- Names that differ only in `A`-`Z` against `a`-`z` are the same name. Answers show the spelling with which the name was first stored.
- Sorting by a name treats `A`-`Z` as `a`-`z` and otherwise compares character codes.

## 4. Booking a room

`book` with `room`, `guest`, `from` (arrival) and `to` (departure) books every night from `from` up to, but not including, `to`. It answers `booking`, the booking's number: 1, 2, 3 and so on. A guest who is not registered gets registered, without phone. Errors:

1. `unknown room`
2. `no nights`: `to` is not later than `from`
3. `room taken`: the room is already booked for one of the nights
4. `guest busy`: the guest already has a booking, in any room, for one of the nights

One guest may therefore leave on the day the next arrives.

`show_booking` with `booking` (always a whole number, 1 or more) answers `booking`, `room`, `guest`, `from` and `to`, or the error `unknown booking`.

Every date in every action is a text `YYYY-MM-DD` that names a real day from `2000-01-01` to `2099-12-31`; anything else does not fit.

## 5. Cancelling and listing bookings

`cancel` with `booking` deletes the booking. Its nights are free again, and its number is unknown from then on and never given to another booking. Error: `unknown booking`.

`list_bookings` answers `bookings`, a list whose entries have the same fields as the answer of `show_booking`, except `ok`. It has the optional fields `room` and `guest`: only bookings that match every given field are listed. A room or guest that does not exist is no error; the list is then empty.

Every list of bookings, in the answer of any action, is sorted by arrival day, and bookings with the same arrival day by booking number.

## 6. Changing a booking

`change_booking` with `booking` and the optional fields `room`, `from` and `to` changes what is given and keeps the rest, the number included. It answers the same fields as `show_booking`. If no optional field is given, nothing changes and the request still succeeds.

Errors: `unknown booking`, `unknown room`, `no nights`, `room taken`, `guest busy`. They are judged on the booking as it would be after the change; its own old nights never stand in its way.

For every action: a refused request leaves everything as it was before. Nothing is stored or altered, no guest is registered and no number is used up. If `book` is refused and the next `book` succeeds, there is no gap in the numbers.

## 7. The bill

`bill` with `booking` answers `booking`, `guest`, `lines` and `total`. Error: `unknown booking`.

`lines` is a list of `{"text": ..., "amount": ...}`, amounts in cents. The first line has the text `nights` and the amount number of nights times the price of the room. A stay of exactly one night has a second line, `short stay`, with the amount 1000. `total` is the sum of all lines.

As long as a booking can still be changed, its bill is worked out anew from what is stored each time it is asked for.

Example: one night in a room for 5000 gives

`{"ok": true, "booking": 1, "guest": "Ann", "lines": [{"text": "nights", "amount": 5000}, {"text": "short stay", "amount": 1000}], "total": 6000}`

## 8. Number of persons and free rooms

`book` and `change_booking` get the optional field `persons`, a whole number from 1 to 20. If it is left out, `book` takes 1 and `change_booking` keeps the number. Both get the error `too many persons`: the booking, as it would be stored, has more persons than its room has beds. This can also happen when only the room is changed.

Wherever a booking is shown (`show_booking`, `list_bookings`, `change_booking`), it now has the field `persons` too.

`free_rooms` with `from`, `to` and optional `persons` (1 to 20, otherwise 1) answers `rooms`: entries and sorting as in `list_rooms`, but only rooms that have at least that many beds and are not booked for any night from `from` up to, but not including, `to`. Error: `no nights`, if `to` is not later than `from`.

## 9. Seasons

`set_season` with `name`, `from`, `to` and `percent` (whole number, -90 to 300) stores a season that includes both days. If the name exists, its days and percentage are replaced. The answer is only `"ok": true`. Errors: `no days`, if `to` is earlier than `from`; `season overlap`, if another season shares a day with it.

`list_seasons` answers `seasons`, a list of `{"name", "from", "to", "percent"}` sorted by `from`.

If the arrival day of a booking lies in a season, each of its nights costs the price of the room raised by that percentage (lowered, if negative). The changed price of one night is worked out and rounded first, then multiplied by the number of nights. At 5000 and 20 percent, three nights cost 18000; at 4995 and -50 percent, 7494 (3 times 2498).

Every amount that is worked out with a percentage, here and anywhere else, is rounded to the nearest whole cent, an exact half away from zero.

## 10. Cancelled bookings stay visible

Until now a cancelled booking was deleted and its number was unknown afterwards. From now on it is kept. Wherever a booking is shown, it has the field `status`, which is `booked` or `cancelled`.

- `cancel` sets the status to `cancelled`. As before, the nights are free again; a cancelled booking blocks no room and makes no guest busy.
- `show_booking` and `bill` accept a cancelled booking. The lines for the stay and for anything else booked with it are gone from its bill; without lines the total is 0.
- `cancel` and `change_booking` refuse a cancelled booking with `booking cancelled`, checked directly after `unknown booking`.
- `list_bookings` lists cancelled bookings as well. Its new optional field `status`, one of the two words, lists only bookings with that status; any other value does not fit.

## 11. Payments

`pay` with `booking` and `amount` (cents, whole number, 1 to 100000000) records a payment and answers `due`, what is still to be paid after it. Errors: `unknown booking`; `too much`, if `amount` is greater than what is due.

The answer of `bill` gets two more fields: `paid`, the money received for the booking, and `due`, which is `total` minus `paid`.

`due` is negative if a booking became cheaper or was cancelled after a payment. `refund` with `booking` then gives back exactly the surplus: `paid` drops to `total`, and the answer has `refunded`, the amount given back as a positive number. Errors: `unknown booking`; `nothing to refund`, if `due` is 0 or more.

Example: total 6000, paid 2000: `pay` with 4001 is `too much`, with 1000 it answers `{"ok": true, "due": 3000}`.

## 12. Long lists in parts

Every action whose name begins with `list_` accepts two more optional fields: `skip` (whole number, 0 or more) and `limit` (whole number, 1 or more). From the complete list, already filtered and sorted, the first `skip` entries are left out, and of the rest at most `limit` are given. Without `skip` nothing is left out; without `limit` all the rest is given. If `skip` reaches beyond the end, the list is empty.

The answer of every such action also has `total`, the number of entries before `skip` and `limit` are applied. It is there even if neither field is given.

`skip` and then `limit` are always checked as the last fields of the action.

Example: with three rooms, `list_rooms` with `"skip": 1, "limit": 1` gives the second room and `"total": 3`.

## 13. Extras

`set_extra` with `name` and `price` (cents, whole number, 0 to 1000000) puts something such as breakfast on the price list, or changes its price if the name is there already. `list_extras` answers `extras`, a list of `{"name", "price"}` sorted by `name`.

`add_extra` with `booking`, `name` and optional `count` (whole number, 1 to 100, otherwise 1) adds an extra to a booking at its price of that moment; a later price change does not touch it. Errors: `unknown booking`, `booking cancelled`, `unknown extra`.

`set_extra` and `add_extra` answer only `"ok": true`.

In the bill, each `add_extra` is a line of its own, even for the same extra. These lines come after all other lines, in the order in which they were added. The text is `<count> x <name>`, the amount is count times price: `{"text": "3 x Breakfast", "amount": 2400}`.

## 14. No more surcharge for one night

Until now a stay of exactly one night cost 1000 cents extra, shown on the bill as the line `short stay`. Guests complained, so this surcharge is withdrawn altogether. From now on no bill has such a line, and a single night costs what the night itself costs, plus extras if there are any.

Example: one night in a room for 5000, without season or extras, gives the single line `nights` with 5000 and the total 5000.

## 15. Checking in and out

`check_in` with `booking` turns the status `booked` into `in`; `check_out` with `booking` turns `in` into `out`. Both answer only `"ok": true`. Errors: `unknown booking`; `wrong status`, if the booking has any other status; for `check_out` then `not settled`, if `due` is not 0.

The status filter of `list_bookings` accepts `in` and `out` too. Bookings with these statuses still occupy all their nights.

Other actions get the error `wrong status`, checked directly after `booking cancelled`:

- `cancel`, for status `in` or `out`
- `add_extra`, for status `out`
- `change_booking`, for status `out`, and for status `in` if `from` is given and differs from the stored arrival day

From check-out on, the bill of a booking never changes again, whatever is done to seasons or prices.

## 16. An extra bed

Until now a booking could never have more persons than its room has beds. There is now one exception: with an extra bed, one person more is allowed. Without an extra bed the limit stays as it is.

`book` and `change_booking` get the optional field `extra_bed`, `true` or `false`. If it is left out, `book` takes `false` and `change_booking` keeps the value. With `true`, `too many persons` is reported only if the persons exceed the beds plus one.

Wherever a booking is shown, it has the field `extra_bed`.

The bill of a booking with an extra bed has the line `extra bed` directly after `nights`: 1500 cents for each night, regardless of seasons, and even if the persons would fit without it.

`free_rooms` goes on counting only the ordinary beds.

## 17. New room prices

`set_price` with `room` and `price` (cents, whole number, 0 to 1000000) changes the price of a room. It answers only `"ok": true`. Error: `unknown room`. `list_rooms` and `free_rooms` show the new price.

Each booking keeps the price per night that its room had when the booking was made; a later `set_price` does not alter it. Only when `change_booking` moves the booking to a different room does it take over the price that the new room has at that moment. Any other change, or giving the room it already has, keeps the price.

Wherever a booking is shown, it has the field `price`: this kept price, before any season. The bill works with it, and seasons are applied to it.

## 18. Each night has its own season

Until now the season on the arrival day set the price of all nights of a stay. From now on each night is priced by itself, by the day on which it begins: if that day lies in a season, the percentage of that season applies to this night, otherwise the plain price. Which season the arrival day lies in no longer matters for the other nights.

The price of each night is rounded by itself, then all are added. The bill still shows them as one line `nights`.

Example: price 5000, a season with 20 percent from `2027-07-01` to `2027-07-31`. A stay from `2027-06-29` to `2027-07-03` costs 5000 + 5000 + 6000 + 6000 = 22000.

## 19. Closing a room

`close_room` with `room`, `from` and `to` closes a room, for example for painting, for the nights from `from` up to, but not including, `to`. Errors: `unknown room`; `no nights`, if `to` is not later than `from`; `room taken`, if a booking occupies one of the nights; `room closed`, if one of them is closed already.

`open_room` with `room` and `from` removes the whole closure of that room that begins on exactly that day. Errors: `unknown room`; `not closed`, if there is none. Both actions answer only `"ok": true`.

`list_closures` answers `closures`, a list of `{"room", "from", "to"}` sorted by `room`, then by `from`.

`book` and `change_booking` get the error `room closed`, if one of the nights is closed in the room. `free_rooms` leaves out rooms that are closed for one of the nights.

## 20. Discount for long stays

A stay of 7 to 27 nights gets a discount of 10 percent, a stay of 28 nights or more one of 25 percent. The discount is worked out from the amount of the line `nights` only; an extra bed and extras are not discounted.

The bill shows it as the line `long stay` with a negative amount, after `nights` and, if there is one, `extra bed`, but before the extras. The line is left out for shorter stays; for long ones it is always there, even with the amount 0.

Example: 7 nights at 4995 make 34965. The discount is 3496.5, so the line is `{"text": "long stay", "amount": -3497}` and the total is 31468.

## 21. Several rooms for one guest

Until now a guest could not have two bookings that share a night; such a request was refused with `guest busy`. Families often take two or three rooms under one name, so this rule is withdrawn altogether. From now on `book` and `change_booking` never answer `guest busy`, and one guest may have any number of bookings for the same nights, in different rooms. Each of them is a booking of its own, with its own number, bill and payments.

## 22. Fee for late cancelling

`cancel` gets the optional field `on`, the day on which the guest cancels. If `on` is fewer than 7 days before the arrival day, or is the arrival day or later, a fee is due: 50 percent of the amount that the line `nights` of the bill has just before the cancelling, without any discount. Exactly 7 days before, or earlier, or without `on`, the fee is 0.

`cancel` now also answers `fee`, for example `{"ok": true, "fee": 5000}`.

If the fee is not 0, the bill of the cancelled booking gets the line `cancellation` with the fee as amount. It is the only line, so the fee is the total. The fee never changes afterwards. It can be paid with `pay`; money paid beyond it can be refunded. A fee of 0 gives no line.

## 23. Guests who were turned away

Until now a refused request left no trace at all. There is now one exception, so that the owner sees which demand was lost: each `book` that is refused with `room taken` is noted, repeated ones again each time. It still makes no booking, registers no guest and uses up no number. All other refused requests, also `change_booking` with `room taken`, leave no trace as before.

`list_turned_away` answers `turned_away`, a list of `{"room", "guest", "from", "to", "persons"}` in the order in which the requests came. Its optional field `room` lists only the entries for that room; if the room does not exist, the list is empty.

`guest` is noted in the registered spelling if the guest is registered at that moment, otherwise as written in the request, with spaces tidied. The entry does not change later.

## 24. The sheet for the day

`day_sheet` with `date` gives the staff an overview of one day. It answers:

- `arrivals`: the bookings whose `from` is that day
- `departures`: the bookings whose `to` is that day
- `staying`: the bookings that began before that day and end after it
- `free`: how many rooms are neither occupied by a booking nor closed for the night that begins on that day

The first three are lists of `{"booking", "room", "guest", "persons", "status"}`, empty if there is nothing to list. Cancelled bookings appear nowhere on the sheet; bookings with any other status are included, whether or not the guest has really come or gone.
