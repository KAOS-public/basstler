# Shop stock

Keeps the stock, the orders, the minimums, the prices, the discounts, the limits
and the recipes of a small shop with several storage places. This file records
everything required so far; keep it up to date with each new requirement.

    python3 main.py          # run
    python3 -m pytest        # test

## Protocol

One JSON object per line on standard input, one JSON object per line as the
answer, written before the next line is read. Everything is kept in memory; at
the start there is no stock and there are no orders, minimums, prices,
discounts, limits or recipes.

The field `do` holds the command. A successful answer has the key `ok`, a
refused one the key `error`. Fields not described are ignored; the order of
keys has no meaning.

### Names

The fields `item`, `place`, `from` and `to` hold names, and so does every field
of any later command that names an item, a place or anything else. The command
in `do` is not a name. Nor is `from` in `discount`, which is an amount.

To get the name, spaces (only the space character, not tabs or line breaks) are
removed from both ends and the letters `A` to `Z` become small. The result must
have 1 to 20 characters, only `a` to `z`, `0` to `9` and `-`, and must begin with
a letter. This result is what is stored, compared and shown in all answers, so
`Tea`, ` tea` and `TEA` are the same item.

If a name breaks this, is missing or is not a string, nothing changes and the
answer is the following, where `field` is the key under which the name stands or
should stand.

    {"error":"bad-name","field":"item"}

### Amounts

Every number in a call that says how many or how much, such as `count`, whatever
its field is called and also in later commands, must be a whole number from 1 to
1000000, unless the description of the command gives other bounds. Text, `true`,
`null`, a missing field and numbers written with a decimal point or exponent,
such as `5.0`, are wrong too. Numbers that say which one, not how many, are not
amounts.

If an amount is wrong, nothing changes and the answer is the following, where
`field` is the key under which the number stands or should stand.

    {"error":"bad-count","field":"count"}

### Lists

Some calls have a field holding a list of entries, such as `lines`. This holds
for every list in a call, also in later commands.

- If it is missing, not a list or empty, the answer is the following, where
  `field` is the key of the list.

      {"error":"bad-list","field":"lines"}

- The list and the fields of its entries, entry by entry, are checked when the
  list's turn comes among the fields of the command. An entry that is not an
  object counts as one without fields.
- Then the entries are carried out in order, each finding what the earlier ones
  did.
- An error caused by one entry also gets `line`, its position counted from 1:

      {"error":"bad-count","field":"count","line":2}

A call answered with an error, whichever command it is, changes nothing at all,
even if earlier entries were fine.

### Order of checks

Wrong names and wrong amounts are looked for together, field by field in the
order in which the fields of the command are listed below, and only the first
wrong field is reported: for `move` with a wrong `to` and a wrong `count`, that
is `to`. These checks come before every other check of a command, so
`not-enough` or `same-place` is only reported when all fields are right.

### `receive` (`item`, `place`, `count`)

Adds pieces and answers how many of the item are now at that place.

    {"do":"receive","item":"tea","place":"shelf","count":5}
    {"ok":{"count":5}}

### `take` (`item`, `place`, `count`)

Removes pieces from the place and answers how many of the item are left there.

    {"do":"take","item":"tea","place":"shelf","count":2}
    {"ok":{"count":3}}

### `move` (`item`, `from`, `to`, `count`)

Brings pieces from the place `from` to the place `to` and answers how many of
the item each of the two then holds.

    {"do":"move","item":"tea","from":"shelf","to":"cellar","count":1}
    {"ok":{"from":2,"to":1}}

If `from` and `to` are the same place, the answer is `{"error":"same-place"}`,
also when there would not be enough pieces.

### `close-place` (`place`, `to`)

Gives up a place: brings everything stored at `place` to the place `to`, all at
once, and removes the limit of `place`, if it has one. The answer lists what was
moved, sorted by the character codes of the item names.

    {"do":"close-place","place":"cellar","to":"shelf"}
    {"ok":{"moved":[{"item":"jam","count":2},{"item":"tea","count":5}]}}

If `place` and `to` are the same place, the answer is `{"error":"same-place"}`,
also when nothing is stored there.

The limit of `to` applies to all pieces together (see "Full places"): if they do
not all fit, nothing is moved and the limit of `place` stays. If nothing is
stored at `place`, `moved` is `[]` and the call still succeeds, even if `to` is
over its limit; it is a change for `undo` like any other.

The name of the closed place may be used again later, like that of a new place.

### Not enough pieces

If the place that `take` or `move` takes pieces from holds fewer of the item than
wanted, nothing changes and the answer is the following, where `have` is what
that place holds, possibly 0.

    {"error":"not-enough","have":2}

### `delivery` (`place`, `lines`)

Receives several items at one place and answers the sum of all pieces delivered.
Each entry of `lines` has the fields `item`, `count`. An item may occur several
times.

    {"do":"delivery","place":"shelf","lines":[{"item":"tea","count":5},{"item":"jam","count":2}]}
    {"ok":{"pieces":7}}

### `stock` (`item`)

    {"do":"stock","item":"tea"}
    {"ok":{"total":5,"places":[{"place":"shelf","count":5}]}}

Only places holding pieces of the item are listed, sorted by the character codes
of their names. For an item without pieces, `total` is 0 and `places` is `[]`.

### `place` (`place`)

Lists what is stored at the place.

    {"do":"place","place":"shelf"}
    {"ok":[{"item":"coffee","count":4},{"item":"tea","count":2}]}

### `items` (no fields)

Lists all items with their pieces in all places together.

    {"do":"items"}
    {"ok":[{"item":"coffee","total":4},{"item":"tea","total":3}]}

Both lists are sorted by the character codes of the item names. They contain only
items of which there is at least one piece, at that place (`place`) or anywhere
(`items`). If there is none, also for a place never used, the answer is
`{"ok":[]}`.

### `needed` (no fields)

The shopping list: what the shop must buy so that all open orders can be shipped
and the minimum of every item is still there afterwards.

    {"do":"needed"}
    {"ok":[{"item":"jam","buy":3,"orders":[]},{"item":"tea","buy":4,"orders":[1,3]}]}

`buy` is the pieces of the item in all open orders, plus its minimum (0 if it
has none), minus its total in all places. Only items for which this is more than
0 are listed, sorted by the character codes of their names. `orders` holds the
numbers of all open orders that contain the item, ascending; it is `[]` if no
open order contains it.

A kit is treated like any other item here: its parts are not listed because of
it, even if it could be built. If nothing is needed, the answer is
`{"ok":[]}`.

### `order` (`customer`, `lines`)

Records what a customer wants and answers the number of the new order. The
customer is a name. Each entry of `lines` has the fields `item`, `count`.

    {"do":"order","customer":"ann","lines":[{"item":"tea","count":2}]}
    {"ok":{"order":1}}

The first order is 1, each further one is one higher than the highest existing
number. An order does not change the stock, and more may be ordered than there
is.

### `show-order` (`order`)

    {"do":"show-order","order":1}
    {"ok":{"order":1,"customer":"ann","state":"open","lines":[{"item":"tea","count":2,"price":250,"amount":500}],"amount":500}}

Every new order is `open`; `ship` makes it `shipped` and `cancel` makes it
`cancelled`. The lines are shown in the order given; several
entries for one item are joined into one line, at the position of the first,
with the sum of their counts.

Each line also has `price`, what one piece costs in cents without discount, and
`amount`, what the whole line costs: `count` times `price`, less the discount of
the line (see `discount`). The `amount` of the order is the sum of the rounded
amounts of its lines. The prices and discounts are those of the time the order
was made (see `price` and `discount`).

`order` says which order, so it is not an amount. If it is missing or is
anything but the whole number of an existing order (`"1"`, `1.0` and `true` are
not), the answer is `{"error":"unknown-order"}`.

### `ship` (`order`)

Takes all pieces of the order from the stock and makes its state `shipped`. Line
by line, as `show-order` shows them, it goes through the places holding the item,
beginning with the one that holds the fewest pieces of that item, then the one
with the next fewest, and so on; places holding equally many come sorted by the
character codes of their names. It takes what it still needs, emptying one place
before it uses the next. The answer lists what was taken, in the order of taking.

    {"do":"ship","order":1}
    {"ok":{"taken":[{"item":"tea","place":"shelf","count":2},{"item":"tea","place":"cellar","count":1}]}}

Here an order of 3 `tea` was shipped with 5 `tea` in `cellar` and 2 in `shelf`.

If all places together hold too few of an item, nothing changes and the answer
is the following for the first such line, where `have` is the total in all
places, possibly 0.

    {"error":"not-enough","item":"tea","have":1}

### `cancel` (`order`)

Makes the state of the order `cancelled`. The order still exists, and the stock
does not change.

    {"do":"cancel","order":1}
    {"ok":{"order":1}}

### Which order `ship` and `cancel` take

An unknown `order` (see `show-order`) gives `unknown-order`. Next, an order that
is not open gives the following, with its state.

    {"error":"not-open","state":"shipped"}

### `return` (`order`, `item`, `count`, `place`)

Puts pieces from a shipped order into the place, which need not be where they
came from. The answer says how many pieces of this item from this order could
still be returned.

    {"do":"return","order":1,"item":"tea","count":1,"place":"shelf"}
    {"ok":{"left":1}}

Once the names and `count` are right, the checks are, in this order:

- An unknown `order` (see `show-order`) gives `unknown-order`.
- An order that is not shipped gives the following, with its state.

      {"error":"not-shipped","state":"open"}

- If `count` is more than what was ordered of the item minus what was already
  returned from this order, the answer is the following, where `left` is that
  difference. For an item that is not in the order it is 0.

      {"error":"too-many","left":1}

Last, the limit of the place applies (see "Full places"). The order stays
`shipped`, and `show-order` shows it as before.

### `undo` (no fields)

Takes back the last change and names the command that made it.

    {"do":"undo"}
    {"ok":{"undone":"receive"}}

Afterwards everything is exactly as it was before that change. Another `undo`
takes back the change before that one, and so on back to the start, without
limit. If there is nothing left to take back, the answer is
`{"error":"nothing-to-undo"}`.

This holds for every command that changes anything the program keeps, also for
every later one. Each such call answered with `ok` is one change, however much
it did, and also when it happened to set something to the value it already had.
Calls that only ask for something and calls answered with an error are not
changes; `undo` passes over them. `undo` itself is not a change that can be
taken back by `undo`.

### `redo` (no fields)

Makes the change that was last taken back by `undo` once more and names its
command.

    {"do":"redo"}
    {"ok":{"redone":"receive"}}

Afterwards everything is exactly as it was before that `undo`. After several
`undo`, several `redo` bring the changes back one by one, the one taken back
last first. A change brought back can be taken back again by `undo`, which then
names the original command, not `redo`.

As soon as a new change is made by any other command than `undo` and `redo`,
nothing can be brought back any more. Calls that only ask for something and
calls answered with an error do not have this effect.

If there is nothing to bring back, the answer is `{"error":"nothing-to-redo"}`.
This is the only error `redo` gives; no limit of a place stops it.

### `minimum` (`item`, `count`)

Sets how many pieces of the item should always be there. Here `count` may be 0
to 1000000; 0 removes the minimum.

    {"do":"minimum","item":"tea","count":5}
    {"ok":{"item":"tea","minimum":5}}

### `price` (`item`, `price`)

Sets how much one piece of the item costs, in cents. `price` is an amount, so a
wrong one gives `{"error":"bad-count","field":"price"}`. A new price replaces
the old one.

    {"do":"price","item":"tea","price":250}
    {"ok":{"item":"tea","price":250}}

An order keeps the prices that hold when it is made; later price changes,
also by `undo`, do not affect it. An item without a price at that time costs 0
in that order.

### `discount` (`item`, `from`, `percent`)

Whoever orders at least `from` pieces of the item in one order gets `percent`
percent off that line. `from` is an amount; `percent` may be 0 to 100, and 0
removes the discount. A wrong one gives `bad-count` with its field. An item has
one discount at most; a new one replaces the old one.

    {"do":"discount","item":"tea","from":10,"percent":15}
    {"ok":{"item":"tea","from":10,"percent":15}}

What counts is the line as `show-order` shows it, with joined entries. Its
`amount` is price times count, less the percentage, rounded to whole cents, half
a cent upwards: 11 pieces at 33 cents are 363 cents, less 15 percent 308.55, so
`amount` is 309.

An order keeps the discounts that hold when it is made; later changes of a
discount, also by `undo`, do not affect it.

### Warning of low stock

An item is low when its total in all places, minus the pieces of it in all open
orders, is smaller than its minimum. The difference may be negative. Shipped and
cancelled orders do not count. An item without a minimum is never low.

Whenever a call is answered with `ok`, whatever command it is, also every later
one, and after it an item is low that was not low before it, the answer gets the
additional key `low` beside `ok`. It holds the names of these items, sorted by
character codes. With 7 `tea` on the shelf and a minimum of 5:

    {"do":"take","item":"tea","place":"shelf","count":3}
    {"ok":{"count":4},"low":["tea"]}

With 10 `tea` in stock and a minimum of 5, an order can cause the warning too:

    {"do":"order","customer":"ann","lines":[{"item":"tea","count":6}]}
    {"ok":{"order":1},"low":["tea"]}

Shipping this order then gives no warning, since the item was low already.

This includes `minimum` itself, `undo` and `redo`. Items that were already low before
the call are not named. If there is no item to name, the key `low` is absent.

### `limit` (`place`, `count`)

Sets how many pieces, all items together, fit into the place. A new limit
replaces the old one. Places without a limit hold any number.

    {"do":"limit","place":"shelf","count":10}
    {"ok":{"place":"shelf","limit":10}}

The limit may be smaller than what is there already; nothing is moved then.

### Full places

Every command that puts pieces into a place, also every later one, is refused
if the place would then hold more than its limit:

    {"error":"place-full","room":3}

`room` is how many more pieces would have fitted at the moment these pieces were
to be put in; it is 0 if the place is already full or over its limit. In a list,
earlier entries count, and the error gets `line`. If something else is wrong with
the call too, the other error is reported.

`undo` and `redo` are the exceptions: they are never refused because of a limit.

### `recipe` (`kit`, `parts`)

The shop packs gift boxes (kits) from its own goods. This says what one kit
consists of. `kit` is a name, and the kit is itself an item. Each entry of
`parts` has the fields `item`, `count`; several entries for one item are joined
into one part, at the position of the first, with the sum of their counts. A new
recipe replaces the old one. The answer says how many different items are
needed.

    {"do":"recipe","kit":"box","parts":[{"item":"tea","count":2},{"item":"jam","count":1}]}
    {"ok":{"kit":"box","parts":2}}

If an entry names the kit itself, the answer is the following, with the `line`
of the first such entry. As usual, all names and amounts are checked first.

    {"error":"own-part","line":2}

### `build` (`kit`, `place`, `count`)

Takes the parts for `count` kits from the place, then puts the finished kits
there, and answers how many of the kit are now at that place.

    {"do":"build","kit":"box","place":"shelf","count":3}
    {"ok":{"count":3}}

Once the names and `count` are right, the checks are, in this order:

- A kit without a recipe gives `{"error":"no-recipe"}`.
- If the place holds too few of a part, the answer is the following for the
  first such part of the recipe, where `have` is what the place holds, possibly
  0.

      {"error":"not-enough","item":"tea","have":4}

Last, the limit of the place applies (see "Full places"). The parts are taken
out before the kits are put in, so they make room for them.

### Anything else

Any other or missing `do` gives `{"error":"unknown-command"}`.

## Choices beyond the requirements

- A line that is not a JSON object is also answered with `unknown-command`.
- A whole number too long for Python to read (thousands of digits) is treated
  like any other number out of bounds.

## Layout

- `main.py`: reading and writing lines
- `commands.py`: one function per command, listed in `COMMANDS`
- `fields.py`: the fields of calls and list entries, and their checks
- `replies.py`: the `ok` and `error` answers
- `names.py`: what counts as a name
- `amounts.py`: what counts as an amount
- `stock.py`: the stock, orders, minimums, prices, discounts, limits and recipes
  themselves
- `history.py`: the changes made, for `undo` and `redo`

## Adding a command

List it in `COMMANDS` and say there whether it changes anything. Keep whatever it
stores in dicts inside `Stock` and write them only with `history.put` and
`history.remove`; a write
made any other way is not undone, neither by `undo` nor when the call is
answered with an error, and not made again by `redo`. The `low` warning is added to every `ok` answer by
`answer`, so a command does nothing for it. Limits are checked by `Stock.add`,
so put pieces into places only through it, after all other checks of the
command (pieces that must fit all together are checked first, as in
`Stock.move_all`); the `place-full` answer is then made for you. Declare a list with `list_field` and carry out its
entries with `carry_out`, which adds `line` to an entry's error. A changing command also needs a
sample call in `tests/test_undo.py`.
- `tests/`: tests that run the program
