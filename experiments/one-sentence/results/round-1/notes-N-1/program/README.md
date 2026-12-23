# Recipes

`python3 main.py <command>` reads recipes, kept as plain UTF-8 text, from
standard input. This file holds every requirement so far; keep it up to date.

## The text

Lines end with `\n`; no other line ends occur. Blanks (spaces and tabs) at both
ends of a line do not count, and a line with nothing else is skipped. Every
other line is a mark and a text, or an information line (see below). Blanks
between mark and text do not count:

```
# Soup
- water
> Boil it.
```

`#` gives the title and starts a recipe, `-` is an ingredient, `>` a step of
the recipe above. A text may have no recipes. `+` tells what is at home (see
What is at home).

## What is at home

Lines with the mark `+`, before the first title, tell what is at home:

```
+ flour: 1 kg
+ salt
```

They are written like ingredients, but `?` and `@` have no special meaning:
`+ pepper?` is the name `pepper?`. Without an amount there is always enough.
They belong to no recipe, so `--only` keeps them all. `show`, `scale`, `json`
and `names` do not use them.

`buy` and `plan` take away what is at home:

- An ingredient at home without an amount is not bought at all, even if other
  lines at home give it an amount.
- Otherwise amounts are subtracted where `buy` would add them up. If nothing
  remains, the line is left out; otherwise what remains decides the unit.
- An ingredient needed without an amount is not bought if any of it is at home.

Lines at home never decide how `buy` spells a name.

The command `stock` gathers the lines at home, added up and printed as `buy` does
with ingredients (see The shopping list and Lists). But an ingredient there
without an amount gets only one line, its name. A name is spelled as at its first
place among the lines at home.

## Information about a recipe

Between its title and its first ingredient or step a recipe may have information
lines of the form `<key>: <value>`. Blanks around key and value do not count.
Keys are written exactly as given here:

| Key      | Value                                                            |
|----------|------------------------------------------------------------------|
| `serves` | the number of servings, a whole number from 1 up without leading zeros |
| `time`   | how long the recipe takes (see Time)                             |
| `tags`   | the groups the recipe is in (see Tags)                           |

```
# Soup
serves: 4
- water: 2 l
```

## Time

The value of `time` is `<n> min`, `<n> h` or `<n> h <n> min`. Each number is a
whole number from 1 up without leading zeros, with blanks between the parts. The
minutes may be 60 or more.

A time is always printed in hours and minutes, with fewer than 60 minutes and
without a part that is zero: `90 min` becomes `1 h 30 min`, `120 min` becomes
`2 h`, `1 h 5 min` stays. Hours are never turned into days. This holds wherever
a time is printed, also in `show` and `scale` (only `json` gives minutes, see JSON); `scale` does not change how long a
recipe takes.

```
# Soup
time: 1 h 30 min
```

The command `time` prints one line for each recipe that has a time, in the order
of the text, and after them the sum:

```
Soup: 1 h 30 min
Cake: 45 min
total: 2 h 15 min
```

Recipes without a time are not mentioned. If no recipe has a time, there is no
`total` line either, so the list is empty (see Lists).

## Tags

The value of `tags` is one or more tags with commas between them. A tag is a
name (see Names) and may have several words. Blanks around a tag do not count.
An empty tag, as in `quick,,cheap`, and a tag that occurs twice in the line are a
`bad value`.

```
# Soup
tags: quick, for guests
```

`show` prints the tags in the order of the line, separated by a comma and one
space.

The command `tags` gathers all tags (see Lists) and prints each with the number
of recipes that have it:

```
for guests: 1
quick: 2
```

The command `tagged <tag>` prints the titles of the recipes that have this tag,
one per line, in text order. The tag is a name. A tag that no recipe has, even an
empty one, is not an error: the list is then empty.

## Ingredients

An ingredient has three forms:

```
- salt
- egg: 3
- flour: 200 g
- milk: 0.5 l
- butter: 1/2 cup
- sugar: 1 1/2 cup
```

The name ends at the first colon; blanks around it do not count. After the colon
come an amount and, if wanted, blanks and a unit. Blanks between the colon and
the amount do not count. The unit is one or more small letters `a` to `z`.

The amount is above zero and has one of these forms:

- a whole number from 1 up, without leading zeros (`3`)
- a decimal number: digits on both sides of the point, without needless zeros
  at the front (`0.5`, not `00.5`)
- a fraction: two whole numbers from 1 up without leading zeros, joined by `/`
  without blanks (`1/2`, `3/2`); a whole number from 1 up and blanks may stand
  before it (`1 1/2`)

### Ingredients one can leave out

A `?` at the end of an ingredient line makes the ingredient optional:

```
- parsley: 5 g ?
- pepper?
```

One `?` and the blanks before it are taken away first, then the rest is read as
an ingredient without the `?` would be. So `- ?` has a `missing name`,
`- egg: ?` a `bad amount`, and `- pepper??` the name `pepper?`.

`show` and `scale` print the mark after one space: `- pepper ?`. In `json` an
optional ingredient has `"optional":true` as its last key. `buy` leaves optional
ingredients out, unless it is called with `--all`, and `plan` always does; every
other command, `names` too, treats them like all others.

## A recipe inside a recipe

An ingredient can be another recipe, standing above or below:

```
# Pizza
- @Dough: 2
# Dough
serves: 4
- flour: 500 g
```

This needs 2 servings of `Dough`. After `@` and optional blanks come title,
colon and amount (the amount as above, without a unit). A missing title is a
`missing name`; a missing amount or a unit is a `bad amount`. The line may be
optional (`?`). A name that starts with `@` is always such a title.

`show` and `scale` print the line as `- @Dough: 2`, `scale` with the calculated
amount. In `json` it is `{"recipe":"Dough","amount":2}`, with `"optional":true`
as its last key if optional.

`buy`, `plan` and `names` replace the line by that recipe's ingredients, at any
depth; `buy` and `plan` multiply their amounts by the needed servings divided by the recipe's
`serves`. If the line is optional, so is all it brings. The first place of a
name is still the first in the text among all lines it is gathered from. `Dough`
also still counts as a recipe of its own. With `--only Pizza`, `buy` and `names`
still take in what `Pizza` needs from other recipes.

## Amounts inside the steps

A step can name an ingredient of its own recipe in braces. Wherever steps are
printed (`show`, `scale`, `json`), amount, unit and name replace the braces, with
single spaces between:

```
# Bread
serves: 2
- flour: 500 g
- salt
> Mix {flour} and {salt}.
```

`show` prints `> Mix 500 g flour and salt.`, and `scale 4` prints
`> Mix 1000 g flour and salt.`

The name is a name (see Names). It is printed as spelled in the ingredient line,
without a `?`. If several ingredient lines of the recipe have the name, the first
counts; they may stand below the step. A recipe used as an ingredient is named
without `@`: `{Dough}`, not `{@Dough}`, gives `2 Dough`.

The name goes from a `{` to the next `}`; reading continues after that. A `{`
without a later `}`, and a `}` outside such a pair, are ordinary characters. If
the recipe has no right ingredient line with the name, also for `{}`, the step
line is wrong: `unknown ingredient`. Ingredients inside a used recipe do not
count.

## Names

This holds for titles, names of ingredients and every other name that a text or
a call contains, also those still to come. Commands, marks and units are not
names.

Two names are the same if they differ only in capital and small letters or in
the number of blanks between their words: `Olive  Oil` is `olive oil`. Blanks at
the ends of a name never count. Names are compared in small letters, so `ß` is
not `SS`; `İ` does not occur.

A name is printed as it is written, but with exactly one space between words.
Where one printed line stands for several places in the text, the spelling at
the first of these places is used. A name that an error message repeats from the
call is spelled as in the call, also with single spaces.

Two recipes may not have the same title; the title line of the second one is
wrong. The same ingredient may stand in a recipe several times.

## Numbers

This holds for every command, also those still to come. Commands calculate
exactly and round only what they print.

Every amount or other calculated number is printed as a decimal number with at
most two digits after the point, rounded to the nearest, a half upwards. Zeros
at the end of the decimals are dropped, then a point with nothing after it:
`2.50` gives `2.5`, `1/3` gives `0.33`, `1/8` gives `0.13`, `4/2` gives `2`. An
amount that would become `0` is printed as `0.01`.

## Commands

| Command  | Prints                                                  |
|----------|---------------------------------------------------------|
| `check`  | `ok`; of a wrong text all wrong lines (see Wrong text)  |
| `titles` | the titles, one per line, in text order                 |
| `show`   | the recipes tidily (see below)                          |
| `scale <servings>` | the recipes for that many servings (see below) |
| `names`  | the name of every ingredient in the recipes, each once  |
| `buy [--all]` | the shopping list (see below)                      |
| `plan <title>=<servings> ...` | the shopping list for chosen recipes (see Planning a week) |
| `stock`  | what is at home (see What is at home)                   |
| `time`   | the time of each recipe and the sum (see Time)          |
| `json`   | the recipes as JSON, for other programs (see JSON)      |
| `tags`   | each tag with its number of recipes (see Tags)          |
| `tagged <tag>` | the titles of the recipes with this tag (see Tags) |

All end with exit code 0.

## One recipe only

Every command, also those still to come, accepts the option `--only <title>`
anywhere among its arguments, even before the command. The argument after
`--only` is always taken as the title, whatever it is. The command then answers
for this recipe alone: `buy --only Soup` is the shopping list for the soup.

The other recipes, even those the call names, are left out of the result and
cause no `cannot:` error, but their wrong lines are still reported. Nothing else
is left out.

If the text has no recipe with this title, the answer is
`cannot: no recipe <title>`. This comes before every other `cannot:` error and
holds for `check` too. The title is a name (see Names).

## Lists

This holds for every command, also those still to come.

A command that has a list to print and finds it empty prints `nothing` and ends
with exit code 0. `json` is the exception: it prints `[]`.

A gathering command prints one line for a thing, however many recipes contain
it; `names`, `buy`, `plan`, `stock` and `tags` are such commands. It sorts its lines by name. Names are compared in small
letters, character by character, by Unicode number; a space counts as a
character. If several lines have the same name, a line without a unit comes
first, and the others follow in alphabetical order of the unit printed on them.

A command that prints something for each recipe is not gathering. It keeps the
recipes in the order of the text.

`show` prints each recipe as its title, then its information lines, then its
ingredients, then its steps, each group in the order of the text. There is one
space after each mark, after each colon and before the unit, and one empty line between recipes. Amounts are
printed as said under Numbers.

## Cooking for more people

`scale <servings>` prints all recipes as `show` does, but calculated for that
number of servings. Every amount is multiplied by the wanted servings and divided
by the servings of its recipe, and the `serves` line gives the wanted number.
Everything else is printed as `show` prints it; units do not change.

With `scale 6`

```
# Soup
serves: 4
- water: 1 l
- salt
```

becomes

```
# Soup
serves: 6
- water: 1.5 l
- salt
```

The servings are a whole number from 1 up without leading zeros or blanks.
Anything else gives `usage: bad servings`. If a recipe has no `serves` line,
nothing can be calculated: `cannot: no serves in <title>`, for the first such
recipe of the text.

## The shopping list

`buy` gathers what all recipes of the text need together, less what is at home
(see What is at home). Amounts of the same
ingredient with the same unit are added up, and so are its amounts without a
unit. `g` and `kg` of an ingredient are also added into one sum, and so are `ml`
and `l`; 1 kg is 1000 g and 1 l is 1000 ml. All other units stay apart.
Optional ingredients are left out, as if their lines were not there.
`buy --all` counts them like all others. `--all` is the only argument `buy`
takes.

Each sum gives one line, written like an ingredient in `show` but without
the mark: `flour: 500 g`, `egg: 4`.

The unit of a sum of `g` and `kg` does not depend on the text: if the exact sum
is less than 1000 g it is printed in `g`, otherwise in `kg`; `ml` and `l` are
treated in the same way. This holds also if only one line needs the ingredient:
`1500 g` is printed as `1.5 kg`, `0.5 l` as `500 ml`. Only `buy` does this;
`show`, `scale` and `json` keep the units of the text.

An ingredient without an amount gives a line with its name only. This line is
left out if the list has a line with an amount for the same ingredient.

All lines of one ingredient are spelled alike, as at its first place in the text
among all it is gathered from, with or without an amount.

For the text

```
# Soup
- water: 2 l
- salt
- egg: 1
# Cake
- flour: 1/2 kg
- egg: 3
- water: 1 cup
- salt: 2 g
```

`buy` prints

```
egg: 4
flour: 500 g
salt: 2 g
water: 1 cup
water: 2 l
```

## Planning a week

`plan` prints the shopping list for chosen recipes:

```
python3 main.py plan "Soup=4" "Apple cake=12"
```

It takes one or more arguments `<title>=<servings>`; the last `=` separates the
two. The title is a name (see Names), the servings have the form of those of
`scale`. The amounts of each named recipe are multiplied by the wanted servings
and divided by its `serves`. If a recipe is named several times, its servings are
added. Other recipes count only where a named one contains them (see A recipe
inside a recipe). In all else the list is made as by `buy` without `--all`; what
is at home is taken away once from the whole.

Each named recipe must exist and have a `serves` line. Otherwise the answer is
`cannot: no recipe <title>`, spelled as in the call, or
`cannot: no serves in <title>`, spelled as in the text, for the first faulty
argument from the left.

With `--only`, arguments with another title are left out, whether the text has
such a recipe or not; their form is still checked. If none remains, the list is
empty.

## JSON for other programs

`json` prints all recipes, in text order, as one JSON array on one line, without
spaces outside of strings:

```
[{"title":"Soup","serves":4,"time":90,"tags":["quick","for guests"],"ingredients":[{"name":"water","amount":1.5,"unit":"l"},{"name":"salt"}],"steps":["Boil it."]}]
```

The keys always have the order shown here, whatever the order in the text.
`serves`, `time`, `tags`, `amount` and `unit` are left out where the recipe does not give
them. An optional ingredient has `"optional":true` as its last key, after
`name`, `amount` and `unit`; other ingredients have no such key. `ingredients` and `steps` are always there, if need be as `[]`. `time` is
the number of minutes, `tags` a list of strings in the order of the line.
Amounts are JSON numbers with the same digits that `show`
prints.

In strings `"` and `\` get a `\` before them and a tab becomes `\t`. All other
characters, such as `é`, stay as they are.

For a text without recipes `json` prints `[]`, not `nothing`.

## Errors

This holds for every command, also those still to come. A command that fails
prints its error and nothing of its normal result. The kinds of error, looked
for in this order:

| Error                      | Prints                     | Exit code |
|----------------------------|----------------------------|-----------|
| the call is wrong          | `usage: <message>`         | 2         |
| the text is wrong          | `line <number>: <message>` | 1         |
| the text lacks what is needed by a right call | `cannot: <message>` | 3 |

So a wrong call is reported even if the text is wrong too.

## Wrong call

First the option `--only` (see One recipe only) is looked at. These messages
come before all other `usage:` errors, first fit used:

- `usage: missing title`: no argument follows an `--only`, or its title is empty
  or only blanks
- `usage: --only given twice`: the option occurs more than once (an `--only`
  taken as a title does not count)

Then the option and its title are taken away, and the remaining arguments are
checked as if they were the whole call. Messages, first fit used:

- `usage: missing command`: no arguments at all
- `usage: unknown command <command>`, for example `usage: unknown command bake`
- `usage: too many arguments`: more than the command takes; `check`, `titles`,
  `show`, `names`, `stock`, `time`, `json` and `tags` take none, `scale` and `tagged`
  take one, `buy` takes none or one, `plan` takes any number
- `usage: missing argument`: fewer than the command needs

Only after these are the single arguments looked at, from left to right:

- `usage: bad servings`: the servings of `scale` or `plan` do not have their form
- `usage: bad argument`: the argument of `buy` is not `--all`, or an argument of
  `plan` has no `=`, or nothing or only blanks before its last `=`

An argument of `plan` with both faults is a `bad argument`.

## Wrong text

`check` prints one line `line <number>: <message>` for each wrong line, in the
order of the text:

```
line 2: bad amount
line 5: unknown line
```

All other commands report only the first wrong line. All lines count, from 1.
A line with several faults gets only its first message. Messages, first fit
used:

- `unknown line`: no mark, and not an information line: there is no colon, or
  what stands before the first colon is not a key
- `missing text`: a mark alone
- `no recipe yet`: `-` or `>` before the first title
- `duplicate title`: a title that is the same name as an earlier one
- `missing name`: an ingredient with nothing before the colon
- `bad amount`: what follows the colon has any other form (`- flour:`,
  `- flour: 200g`, `- egg: 0`, `- egg: 0.0`)

- `unknown recipe`: no recipe has this title
- `no serves`: that recipe has no `serves`
- `circular recipe`: that recipe contains the line, or leads back to it through
  such lines

- `unknown ingredient`: a step names in braces what no right ingredient line of
  its recipe has (see Amounts inside the steps)

Every line on a circle is wrong; a line wrong for another reason closes no
circle.

On `-` and `>` lines, older messages always go before newer ones.

A `+` line gets one of these messages, first fit used:

- `missing text`: a mark alone
- `too late`: after a title line, even a wrong one
- `missing name`: nothing before the colon
- `bad amount`: what follows the colon has any other form

A `+` line, right or wrong, is no ingredient or step: it makes no information
line `too late`.

A line without a mark that has a key before its first colon gets one of these
messages, first fit used. They hold for every key, also those still to come:

- `no recipe yet`: before the first title
- `too late`: after an ingredient or step of the recipe
- `given twice`: the recipe already has a line with this key
- `bad value`: the value is missing or does not have the form the key asks for

A wrong line still counts as standing where it stands:

- a wrong title line starts a new recipe, also as the first title
- a wrong ingredient or step makes a later information line `too late`
- a key with a `bad value` has been given, so the next line with this key is
  `given twice`

But what a wrong line says is not used for anything: other lines are judged as if
its title, ingredient or value had not been given.

## Not required

Errors go to standard output, like results. This was our own choice.

## Code

`recipes.py` reads the text (recipes and lines at home) and links each `Reference` to its recipe,
`expansion.py` replaces references by what they bring (for gathering commands
over ingredients), `names.py` holds `Name` (use it for every name from
a text or a call: it compares as required and prints with single spaces; it can
serve as an argument reader), `amounts.py` reads and prints numbers (kept as
`Fraction`; print them with `format_amount` or `format_number`), `units.py`
knows which units belong together, `durations.py`
reads and prints times (`Duration`), `tags.py` reads and prints tags (`Tags`),
`steps.py` fills in the braces of steps (print `Recipe.printed_steps`, not
`Recipe.steps`), `json_text.py` writes the recipes as JSON
(a new key of an information line needs its place there), `main.py` holds the commands, `errors.py` the three
kinds of error. A new key of an information line is an entry in
`VALUE_READERS` in `recipes.py`. A new command is a `Command` in `COMMANDS`; arguments that may be left out are
its `optional_readers`, and `repeats_last_reader` allows any number of them. Tests: `python3 -m
pytest`.
