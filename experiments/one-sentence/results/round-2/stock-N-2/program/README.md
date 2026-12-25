# Shop stock

Keeps the stock of a small shop with several storage places. Run with
`python3 main.py`; run the tests with `python3 -m pytest`.

- `main.py`: reads requests and writes answers
- `commands.py`: one function per command
- `fields.py`: reading the fields of a request, and the rules for lists
- `names.py`: the rule for names
- `counts.py`: the rule for amounts, and joining the amounts of one item
- `commands.py` also holds `COMMANDS`, which lists, for each command, its fields
  with a name, an amount or a list and the rule for each; a list field has the
  rule `list_of(...)` with the fields of its entries; a command whose entries can
  be refused carries them out with `for_each_entry`
- `shop.py`: everything the program keeps, which each command gets
- `stock.py`: the stock itself; a command puts pieces into a place only with
  `receive`, `move` or `move_all` of the stock, which keep to the limit of the
  place
- `limits.py`: how many pieces fit into each place
- `orders.py`: the orders, with the prices and discounts they were made at and
  what was returned from them
- `prices.py`: the price of each item
- `discounts.py`: the quantity discount of each item
- `kits.py`: the recipe of each kit
- `minimums.py`: the minimum of each item, which items are low and how many
  pieces are missing for open orders and minimums. `answer` in
  `commands.py` adds the warning `low` to every `ok` answer, so a new command
  needs nothing for it
- `history.py`: the journal of changes for `undo` and `redo`. A command that changes
  anything is marked `CHANGE` in `COMMANDS`, and every value it keeps is held in
  a dict and written with the `write` of the shop's one history. A refused call is
  rolled back from the same journal.

## Requirements in force

Update this section with every new requirement.

### 1. Receiving goods and asking for the stock

The program reads one JSON object per line from standard input and writes one
JSON object per line as the answer, before it reads the next. Everything is kept
in memory; at the start there is no stock.

The field `do` holds the command. A successful answer has the key `ok`, a refused
one the key `error`. Fields not described are ignored; the order of keys has no
meaning.

`receive` has the fields `item`, `place`, `count`. It adds pieces and answers how
many of the item are now at that place:

`{"do":"receive","item":"tea","place":"shelf","count":5}` → `{"ok":{"count":5}}`

`stock` has the field `item`:

`{"do":"stock","item":"tea"}` → `{"ok":{"total":5,"places":[{"place":"shelf","count":5}]}}`

Only places holding pieces of the item are listed, sorted by the character codes
of their names. For an item without pieces, `total` is 0 and `places` is `[]`.

Any other or missing `do` gives `{"error":"unknown-command"}`.

### 2. Taking and moving

`take` has the fields `item`, `place`, `count`. It removes pieces from the place
and answers how many of the item are left there:

`{"do":"take","item":"tea","place":"shelf","count":2}` → `{"ok":{"count":3}}`

`move` has the fields `item`, `from`, `to`, `count`. It brings pieces from the
place `from` to the place `to` and answers how many of the item each of the two
then holds:

`{"do":"move","item":"tea","from":"shelf","to":"cellar","count":1}` → `{"ok":{"from":2,"to":1}}`

If the place the pieces come from holds fewer of the item than wanted, the answer
is `{"error":"not-enough","have":2}`, where `have` is what that place holds,
possibly 0.

If `from` and `to` are the same place, the answer is `{"error":"same-place"}`,
also when there would not be enough pieces.

### 3. Names

People type `Tea`, ` tea` and `TEA` and mean the same thing. This holds for every
name in every call, of items, places and whatever else gets a name, also names
added by later requirements. The command in `do` is not such a name.

First, spaces at both ends (only the space character, not tabs or line breaks)
are removed and the letters `A` to `Z` become small. The result must have 1 to 20
characters, only `a` to `z`, `0` to `9` and `-`, and must begin with a letter.
This result is the name: it is what is stored, compared and shown in all answers.

If a name breaks this, is missing or is not a string, the answer is
`{"error":"bad-name","field":"item"}`, where `field` is the key under which the
name stands or should stand.

If several names are wrong, the first is reported, in the order in which the
fields of the command are listed in its description. For `move` that is `item`,
`from`, `to`.

### 4. Amounts

Every number in a call that says how many or how much, whatever its field is
called and also in commands added by later requirements, must be a whole number
from 1 to 1000000, unless the description of the command gives other bounds.
Text, `true`, `null`, a missing field and numbers written with a decimal point or
exponent, such as `5.0`, are wrong too. Numbers that say which one, not how many,
are not meant.

The answer is then `{"error":"bad-count","field":"count"}`, where `field` is the
key under which the number stands or should stand.

Wrong names and wrong amounts are looked for together, field by field in the
order in which the description of the command lists its fields; the first wrong
field is reported. For `move` with a wrong `to` and a wrong `count`, that is
`to`. All these checks come before every other check of a command, so
`not-enough` or `same-place` is only reported when all fields are right.

### 5. What is where

`place` has the field `place` and lists what is stored there:

`{"do":"place","place":"shelf"}` → `{"ok":[{"item":"coffee","count":4},{"item":"tea","count":2}]}`

`items` has no fields and lists all items with their pieces in all places together:

`{"do":"items"}` → `{"ok":[{"item":"coffee","total":4},{"item":"tea","total":3}]}`

Both lists are sorted by the character codes of the item names. They contain only
items of which there is at least one piece, at that place or anywhere. If there
is none, also for a place never used, the answer is `{"ok":[]}`.

### 6. Undo

`undo` has no fields. It takes back the last change and names the command that
made it:

`{"do":"undo"}` → `{"ok":{"undone":"receive"}}`

Afterwards everything is exactly as it was before that change. Another `undo`
takes back the change before that one, and so on back to the start, without
limit. If there is nothing left to take back, the answer is
`{"error":"nothing-to-undo"}`.

This holds for every command that changes anything the program keeps, also
commands added by later requirements. Each such call answered with `ok` is one
change, however much it did, and also when it happened to set something to the
value it already had. Calls that only ask for something and calls answered with
an error are not changes; `undo` passes over them. `undo` itself is not a change
that can be taken back by `undo`.

### 7. Deliveries, and lists in calls

`delivery` has the fields `place`, `lines`. It receives several items at one place
and answers the sum of all pieces delivered:

`{"do":"delivery","place":"shelf","lines":[{"item":"tea","count":5},{"item":"jam","count":2}]}` → `{"ok":{"pieces":7}}`

Each entry has the fields `item`, `count`. An item may occur several times.

For every list in a call, also in commands added by later requirements:

- If it is missing, not a list or empty, the answer is
  `{"error":"bad-list","field":"lines"}` with the key of the list. This and the
  fields of its entries, entry by entry, are checked when the list's turn comes
  among the fields. An entry that is not an object counts as one without fields.
- Then the entries are carried out in order, each finding what the earlier ones
  did.
- An error caused by one entry also gets `line`, its position counted from 1:
  `{"error":"bad-count","field":"count","line":2}`.

A call answered with an error, whichever command it is, changes nothing at all,
even if earlier entries were fine.

### 8. Orders

`order` has the fields `customer`, `lines`. The customer is a name; each entry of
`lines` has the fields `item`, `count`. The answer is the number of the new order:

`{"do":"order","customer":"ann","lines":[{"item":"tea","count":2}]}` → `{"ok":{"order":1}}`

The first order is 1, each further one is one higher than the highest existing
number. An order does not change the stock, and more may be ordered than there is.

`show-order` has the field `order`:

`{"do":"show-order","order":1}` → `{"ok":{"order":1,"customer":"ann","state":"open","lines":[{"item":"tea","count":2,"price":250,"amount":500}],"amount":500}}`

(`price` and `amount` are described in 11.)

Every new order is `open`. The lines are shown in the order given; several entries
for one item are joined into one line, at the position of the first, with the sum
of their counts.

If `order` is missing or is anything but the whole number of an existing order
(`"1"`, `1.0` and `true` are not), the answer is `{"error":"unknown-order"}`.

### 9. Shipping and cancelling orders

`ship` has the field `order`. It takes all pieces of the order from the stock.
Line by line, as `show-order` shows them, it goes through the places holding the
item and takes what it still needs, emptying one place before it uses the next.
It begins with the place that holds the fewest pieces of the item, then the one
with the next fewest, and so on (see 14); places holding equally many come sorted
by the character codes of their names. The answer lists what was taken, in the
order of taking:

`{"do":"ship","order":1}` → `{"ok":{"taken":[{"item":"tea","place":"cellar","count":1},{"item":"tea","place":"shelf","count":1}]}}`

The state of the order becomes `shipped`.

If all places together hold too few of an item, the answer is
`{"error":"not-enough","item":"tea","have":1}` for the first such line; `have` is
the total in all places.

`cancel` has the field `order`, sets the state to `cancelled` and answers
`{"ok":{"order":1}}`. The order still exists.

For both, an unknown number gives `unknown-order`; next, an order that is not
open gives `{"error":"not-open","state":"shipped"}` with its state.

### 10. Warning of low stock

`minimum` has the fields `item`, `count` and sets how many pieces of the item
should always be there. Here `count` may be 0 to 1000000; 0 removes the minimum.

With 7 `tea` on the shelf:

`{"do":"minimum","item":"tea","count":5}` → `{"ok":{"item":"tea","minimum":5}}`

An item is low when its total in all places, minus the pieces of it in open
orders (see 17), is smaller than its minimum. An item without a minimum is never
low.

Whenever a call is answered with `ok`, whatever command it is, also commands
added by later requirements, and after it an item is low that was not low before
it, the answer gets the additional key `low` beside `ok`. It holds the names of
these items, sorted by character codes:

`{"do":"take","item":"tea","place":"shelf","count":3}` → `{"ok":{"count":4},"low":["tea"]}`

This includes `minimum` itself and `undo`. Items that were already low before the
call are not named. If there is no item to name, the key `low` is absent.

### 11. Prices

`price` has the fields `item`, `price`: how much one piece costs, in cents. A new
price replaces the old one.

`{"do":"price","item":"tea","price":250}` → `{"ok":{"item":"tea","price":250}}`

An order keeps the prices that hold when it is made; later price changes do not
affect it. An item without a price at that time costs 0.

`show-order` shows in each line also `price`, for one piece, and `amount`, for
the whole line (less a discount, see 19), and for the order as a whole the sum of
its lines as `amount`:

`{"ok":{"order":1,"customer":"ann","state":"open","lines":[{"item":"tea","count":2,"price":250,"amount":500}],"amount":500}}`

### 12. Full places

`limit` has the fields `place`, `count` and sets how many pieces, all items
together, fit into a place. A new limit replaces the old one. Places without a
limit hold any number.

`{"do":"limit","place":"shelf","count":10}` → `{"ok":{"place":"shelf","limit":10}}`

The limit may be smaller than what is there already; nothing is moved then.

Every command that puts pieces into a place, also commands added by later
requirements, is refused if the place would then hold more than its limit:

`{"error":"place-full","room":3}`

`room` is how many more pieces would have fitted at the moment these pieces were
to be put in; it is 0 if the place is already full or over its limit. If
something else is wrong with the call too, the other error is reported.

`undo` is the exception: it is never refused because of a limit.

### 13. Returned goods

`return` has the fields `order`, `item`, `count`, `place`. It puts pieces from a
shipped order into the given place, which need not be where they came from. The
answer says how many pieces of this item from this order could still be returned:

`{"do":"return","order":1,"item":"tea","count":1,"place":"shelf"}` → `{"ok":{"left":1}}`

Once the names and `count` are right, the checks are, in this order:

- an unknown number gives `{"error":"unknown-order"}`;
- an order that is not shipped gives `{"error":"not-shipped","state":"open"}`
  with its state;
- if `count` is more than what was ordered of the item minus what was already
  returned, the answer is `{"error":"too-many","left":1}`, where `left` is that
  difference. For an item that is not in the order it is 0.

The order stays `shipped`, and `show-order` shows it as before.

### 14. Shipping empties small remainders first

`ship` (see 9) chooses the places by how many pieces of the item they hold, fewest
first, so that few places are left with a few pieces each.

With 5 `tea` in `cellar` and 2 in `shelf`, shipping an order of 3 `tea` answers:

`{"ok":{"taken":[{"item":"tea","place":"shelf","count":2},{"item":"tea","place":"cellar","count":1}]}}`

### 15. Redo

`redo` has no fields. It makes the change that was last taken back by `undo` once
more and names its command:

`{"do":"redo"}` → `{"ok":{"redone":"receive"}}`

Afterwards everything is exactly as it was before that `undo`. After several
`undo`, several `redo` bring the changes back one by one, the one taken back last
first. A change brought back can be taken back again by `undo`, which then names
the original command, not `redo`.

As soon as a new change is made by any other command than `undo` and `redo`,
nothing can be brought back any more. Questions and calls answered with an error
do not have this effect.

If there is nothing to bring back, the answer is `{"error":"nothing-to-redo"}`.
This is the only error `redo` gives; no limit of a place stops it.

### 16. Kits

The shop packs gift boxes from its own goods. `recipe` has the fields `kit`,
`parts` and says what one kit consists of. The kit is itself an item. Each entry
of `parts` has the fields `item`, `count`; several entries for one item are
joined into one part, at the position of the first. A new recipe replaces the old
one. The answer says how many different items are needed:

`{"do":"recipe","kit":"box","parts":[{"item":"tea","count":2},{"item":"jam","count":1}]}` → `{"ok":{"kit":"box","parts":2}}`

If an entry names the kit itself, the error is `own-part` (with its `line`, see 7).

`build` has the fields `kit`, `place`, `count`. It takes the parts for `count`
kits from that place, then puts the finished kits there, and answers how many of
the kit are now there:

`{"do":"build","kit":"box","place":"shelf","count":3}` → `{"ok":{"count":3}}`

Without a recipe the error is `{"error":"no-recipe"}`. If the place holds too few
of a part, it is `{"error":"not-enough","item":"tea","have":4}` for the first
such part of the recipe; `have` is what the place holds.

As the parts leave the place before the kits are put there, the limit of the
place (see 12) counts them as gone.

### 17. Ordered pieces do not count as stock for the warning

Pieces a customer has ordered are as good as gone. An item is low (see 10) when
its total in all places, minus the pieces of it in all open orders, is smaller
than its minimum. The difference may be negative. Shipped and cancelled orders do
not count.

With 10 `tea` in stock and a minimum of 5:

`{"do":"order","customer":"ann","lines":[{"item":"tea","count":6}]}` → `{"ok":{"order":1},"low":["tea"]}`

Shipping this order then gives no warning, since the item was low already.

### 18. Giving up a place

`close-place` has the fields `place`, `to`. It brings everything stored at `place`
to the place `to`, all at once, and removes the limit of `place`, if it has one.
The answer lists what was moved, sorted by the character codes of the item names:

`{"do":"close-place","place":"cellar","to":"shelf"}` → `{"ok":{"moved":[{"item":"jam","count":2},{"item":"tea","count":5}]}}`

If nothing is stored at `place`, `moved` is `[]` and the call still counts as
successful, even if `to` is over its limit. If both are valid names of the same
place, the answer is `{"error":"same-place"}`, also when nothing is stored there.

The name of the closed place may be used again later, like that of a new place.

The limit of `to` holds (see 12): as everything arrives at once, `room` is what
fitted into `to` before the call, and there is no `line`.

### 19. Quantity discount

`discount` has the fields `item`, `from`, `percent`: whoever orders at least
`from` pieces of the item in one order gets `percent` percent off that line.
`percent` may be 0 to 100; 0 removes the discount. An item has one discount at
most; a new one replaces the old one.

`{"do":"discount","item":"tea","from":10,"percent":15}` → `{"ok":{"item":"tea","from":10,"percent":15}}`

What counts is the line as `show-order` shows it, with joined entries (see 8).
Its `amount` is price times count, less the percentage, rounded to whole cents,
half a cent upwards: 11 pieces at 33 cents are 363 cents, less 15 percent 308.55,
so `amount` is 309. `price` still shows the price of one piece without discount.
The `amount` of the order is the sum of the rounded amounts of its lines.

An order keeps the discounts that hold when it is made.

### 20. Shopping list

`needed` has no fields. It says what the shop must buy so that all open orders
can be shipped and the minimum of every item is still there afterwards:

`{"do":"needed"}` → `{"ok":[{"item":"jam","buy":3,"orders":[]},{"item":"tea","buy":4,"orders":[1,3]}]}`

`buy` is the pieces of the item in all open orders, plus its minimum (0 if it
has none), minus its total in all places. Only items for which this is more than
0 are listed, sorted by the character codes of their names. `orders` holds the
numbers of all open orders that contain the item, ascending; it is `[]` if no
open order contains it.

A kit is treated like any other item here: its parts are not listed because of
it, even if it could be built. If nothing is needed, the answer is `{"ok":[]}`.
