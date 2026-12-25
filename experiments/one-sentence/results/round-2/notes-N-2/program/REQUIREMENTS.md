# Requirements in force

Update this file with every new requirement.

## 1. A reader for recipes

`python3 main.py <command>` reads recipes, kept as plain text, from standard input. Lines end with `\n`; no other line ends occur.

Blanks (spaces and tabs) at both ends of a line do not count, and a line with nothing else is skipped. Every other line is a mark and a text; blanks between them do not count:

```
# Soup
- water
> Boil it.
```

`#` gives the title and starts a recipe, `-` is an ingredient, `>` a step of the recipe above. `+` tells what is at home (section 18).

`check` prints `ok`. `titles` prints the titles, one per line, in text order, or `nothing` if there is no recipe. Both end with exit code 0. A text may have no recipes.

If the text is wrong, every command prints only `line <number>: <message>` for the first wrong line and end with exit code 1 (`check` reports every wrong line, section 16). All lines count, from 1. Messages, first fit used:

- `unknown line`: no mark
- `missing text`: a mark alone
- `no recipe yet`: `-` or `>` before the first title

`+` lines have messages of their own (section 18).

## 2. Amounts

An ingredient has three forms:

```
- salt
- egg: 3
- flour: 200 g
```

The name ends at the first colon. After the colon come an amount and, if wanted, blanks and a unit. The amount is a whole number from 1 up, without leading zeros. The unit is one or more small letters `a` to `z`. Blanks around the name and at the ends of the line do not count. Blanks between the colon and the amount are free (none or more).

New messages for `-` lines, after all the older ones (first fit still used):

- `missing name`: nothing stands before the colon
- `bad amount`: what follows the colon has any other form (`- flour:`, `- flour: 200g`, `- egg: 0`)

`show` prints the recipes tidily and ends with exit code 0: title, ingredients, then steps, each group in the order of the text. There is one space after each mark, after the colon and before the unit, and one empty line between recipes. Without recipes it prints `nothing`.

```
# Soup
- water: 2 l
- salt
> Boil it.
```

## 3. What an error leaves behind

This holds for every command, those of today and those still to come. A command that fails prints its error and nothing of its normal result. There are three kinds of error, looked for in this order:

1. The call is wrong: `usage: <message>`, exit code 2. This is reported even if the text is wrong too.
2. The text is wrong: `line <number>: <message>`, exit code 1.
3. Call and text are right, but the text lacks what the call needs: `cannot: <message>`, exit code 3.

The messages for a wrong call, the first that fits being used:

- `usage: missing command`: no arguments at all
- `usage: unknown command <command>`, for example `usage: unknown command bake`
- `usage: too many arguments`: more than the command takes; `check`, `titles`, `show`, `names`, `time`, `json`, `tags` and `stock` take none; `buy` takes at most one (section 14), `plan` any number (section 19)
- `usage: missing argument`: fewer than the command needs

Only after these are the single arguments looked at, from left to right.

All errors are printed on standard output, like the normal results.

## 4. Fractions, and how numbers are printed

This widens the amount of section 2, which may also be written as a decimal number or a fraction:

```
- milk: 0.5 l
- butter: 1/2 cup
- sugar: 1 1/2 cup
```

A decimal number has digits on both sides of the point, without needless zeros at the front (`0.5`, not `00.5`). A fraction is two whole numbers from 1 up without leading zeros, joined by `/` without blanks. A whole number from 1 up and blanks may stand before it. `3/2` is allowed. An amount of zero, such as `0.0`, is a `bad amount`.

Every command, now or later, calculates exactly and rounds only what it prints. Every amount or other calculated number is printed as a decimal number with at most two digits after the point, rounded to the nearest, a half upwards. Zeros at the end of the decimals are dropped, then a point with nothing after it: `2.50` gives `2.5`, `1/3` gives `0.33`, `1/8` gives `0.13`, `4/2` gives `2`. An amount that would become `0` is printed as `0.01`.

## 5. When two names are the same

Two names are the same if they differ only in capital and small letters or in the number of blanks between their words: `Olive  Oil` is `olive oil`. This holds for titles, names of ingredients and every other name that a text or a call contains, now or later. Blanks at the ends of a name never count. Names are compared in small letters, so `ß` is not `SS`; `İ` does not occur. Commands, marks and units are not names.

A name is printed as it is written, but with exactly one space between words. Where one printed line stands for several places in the text, the spelling at the first of these places is used. A name that an error message repeats from the call is spelled as in the call, also with single spaces.

Two recipes may not have the same title. The title line of the second one is wrong, with the message `duplicate title`. The same ingredient may stand in a recipe several times.

## 6. Lists

The command `names` prints the name of every ingredient that occurs in the recipes, one per line, each name once.

`names` is the first command that gathers: it prints one line for a thing, however many recipes contain it. All gathering commands, also later ones, sort their lines by name. Names are compared in small letters, character by character, by Unicode number; a space counts as a character. If several lines have the same name, a line without a unit comes first, and the others follow in alphabetical order of the unit printed on them.

A command that prints something for each recipe is not gathering. It keeps the recipes in the order of the text.

Whenever any command, now or later, has a list to print and the list is empty, it prints `nothing` and ends with exit code 0. The one exception is `json` (section 11).

## 7. The shopping list

The command `buy` gathers what all recipes of the text need together. Its only argument is `--all` (section 14), and optional ingredients count only with it. Amounts of the same ingredient with the same unit are added up, and so are its amounts without a unit; section 15 says which units are added together and in which unit such a sum is printed. Each sum gives one line, written like an ingredient in `show` but without the mark.

An ingredient without an amount gives a line with its name only. This line is left out if the list has a line with an amount for the same ingredient.

All lines of one ingredient are spelled alike, as at its first place in the text among all it is gathered from, with or without an amount.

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

## 8. Information about a recipe

Between its title and its first ingredient or step a recipe may have information lines of the form `<key>: <value>`. The first key is `serves`, the number of servings, a whole number from 1 up without leading zeros:

```
# Soup
serves: 4
- water: 2 l
```

Keys are written exactly as given here. Blanks around key and value do not count. A line without a mark that has no colon, or no key before the first colon, stays an `unknown line`. So does a line whose text before the first colon is not one of the keys.

These messages hold for every key, also for keys that come later. The first that fits is used:

- `no recipe yet`: before the first title
- `too late`: after an ingredient or step of the recipe
- `given twice`: the recipe already has a line with this key
- `bad value`: the value is missing or does not have the form the key asks for

`show` prints the information lines directly below the title, in the order of the text, with one space after the colon.

## 9. Cooking for more people

The command `scale <servings>` prints all recipes as `show` does, but calculated for that number of servings. Every amount is multiplied by the wanted servings and divided by the servings of its recipe, and the `serves` line gives the wanted number. Everything else is printed as `show` prints it; units do not change.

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

The servings are a whole number from 1 up without leading zeros or blanks. Anything else gives `usage: bad servings`.

If a recipe has no `serves` line, nothing can be calculated: `cannot: no serves in <title>`, for the first such recipe of the text.

## 10. Time

The key `time` says how long a recipe takes. Its value is `<n> min`, `<n> h` or `<n> h <n> min`. Each number is a whole number from 1 up without leading zeros, with blanks between the parts. The minutes may be 60 or more.

A time is always printed in hours and minutes, with fewer than 60 minutes and without a part that is zero: `90 min` becomes `1 h 30 min`, `120 min` becomes `2 h`, `1 h 5 min` stays. Hours are never turned into days. In `show`:

```
# Soup
time: 1 h 30 min
```

The command `time` takes no arguments. It prints one line for each recipe that has a time, in the order of the text, and after them the sum:

```
Soup: 1 h 30 min
Cake: 45 min
total: 2 h 15 min
```

Recipes without a time are not mentioned. If no recipe has a time, there is no `total` line either, and the list is empty (`nothing`).

## 11. JSON for other programs

The command `json` takes no arguments. It prints all recipes as one JSON array on one line, without spaces outside of strings, and ends with exit code 0:

```
[{"title":"Soup","serves":4,"time":90,"ingredients":[{"name":"water","amount":1.5,"unit":"l"},{"name":"salt"}],"steps":["Boil it."]}]
```

The keys always have the order shown here, whatever the order in the text. `serves`, `time`, `tags` (section 13), `amount` and `unit` are left out where the recipe does not give them. An optional ingredient has one more key (section 14). `ingredients` and `steps` are always there, if need be as `[]`. `time` is the number of minutes. Amounts are JSON numbers with the same digits that `show` prints.

In strings `"` and `\` get a `\` before them and a tab becomes `\t`. All other characters, such as `é`, stay as they are.

For a text without recipes this command prints `[]`, not `nothing`.

## 12. One recipe only

Every command, also each later one, accepts the option `--only <title>` anywhere among its arguments, even before the command. The argument after `--only` is always taken as the title. The command then answers for this recipe alone: `buy --only Soup` is the shopping list for the soup.

The other recipes, even those the call names, are left out of the result and cause no `cannot:` error, but their wrong lines are still reported. Nothing else is left out.

If the text has no recipe with this title, the answer is `cannot: no recipe <title>`. This comes before every other `cannot:` error and holds for `check` too.

Two messages come before all other `usage:` errors, in this order: `usage: missing title` if no argument follows an `--only` or its title is empty or only blanks, and `usage: --only given twice` if the option occurs more than once. Otherwise the option and its title are taken away, and the remaining arguments are checked as if they were the whole call.

## 13. Tags

The key `tags` puts a recipe into groups. Its value is one or more tags with commas between them; a tag is a name and may have several words:

```
# Soup
tags: quick, for guests
```

Blanks around a tag do not count. An empty tag, as in `quick,,cheap`, and a tag that occurs twice in the line are a `bad value`.

`show` prints the tags in the order of the line, separated by a comma and one space. `json` has them as a list of strings, `"tags":["quick","for guests"]`, between `time` and `ingredients`; without a `tags` line the key is left out.

The command `tags` takes no arguments. It gathers all tags and prints each with the number of recipes that have it:

```
for guests: 1
quick: 2
```

The command `tagged <tag>` prints the titles of the recipes that have this tag, one per line. A tag that no recipe has, even an empty one, is not an error.

## 14. Ingredients one can leave out

A `?` at the end of an ingredient line makes the ingredient optional:

```
- parsley: 5 g ?
- pepper?
```

One `?` and the blanks before it are taken away first, then the rest is read as an ingredient without the `?` would be. So `- ?` has a `missing name`, `- egg: ?` a `bad amount`, and `- pepper??` the name `pepper?`.

`show` and `scale` print the mark after one space: `- pepper ?`. In `json` an optional ingredient has `"optional":true` as its last key; for other ingredients there is no such key. `names` lists optional ingredients like all others.

`buy` leaves optional ingredients out, as if their lines were not there. `buy --all` counts them like all others. `--all` is the only argument `buy` takes. If its one argument is something else, the answer is `usage: bad argument`.

## 15. Grams and kilograms belong together

`buy` adds `g` and `kg` of an ingredient into one sum, and `ml` and `l` into another. 1 kg is 1000 g, and 1 l is 1000 ml. All other units stay apart.

The unit of such a sum does not depend on the text. If the exact sum is less than 1000 g, it is printed in `g`, otherwise in `kg`; in the same way `ml` and `l`. This is also done if only one line of the text needs the ingredient: `1500 g` is printed as `1.5 kg` and `0.5 l` as `500 ml`. The order of the lines (section 6) goes by the unit printed.

For

```
# Bread
- flour: 1 kg
- flour: 250 g
- milk: 1/4 l
- oil: 2 spoon
```

`buy` prints

```
flour: 1.25 kg
milk: 250 ml
oil: 2 spoon
```

`show`, `scale` and `json` keep the units of the text.

## 16. All errors at once

`check` prints one line for each wrong line of the text, in the order of the text, and ends with exit code 1:

```
line 2: bad amount
line 5: unknown line
```

A line with several faults still gets only its first message. All other commands still report only the first wrong line.

A wrong line still counts as standing where it stands:

- a wrong title line starts a new recipe, also as the first title
- a wrong ingredient or step makes a later information line `too late`
- a key with a `bad value` has been given, so the next line with this key is `given twice`

But what a wrong line says is not used for anything: other lines are judged as if its title, ingredient or value had not been given.

## 17. A recipe inside a recipe

An ingredient can be another recipe, standing above or below:

```
# Pizza
- @Dough: 2
```

This needs 2 servings of `Dough`. After `@` and optional blanks come title, colon and amount. A missing title is a `missing name`; a missing amount or a unit is a `bad amount`.

More messages, first fit used:

- `unknown recipe`: no recipe has this title
- `no serves`: that recipe has no `serves`
- `circular recipe`: that recipe contains the line, or leads back to it through such lines

Every line on a circle is wrong; a line wrong for another reason closes no circle.

`show` and `scale` print the line as `- @Dough: 2`, `scale` with the calculated amount. In `json` it is `{"recipe":"Dough","amount":2}`.

`buy` and `names` replace the line by that recipe's ingredients, at any depth; `buy` multiplies their amounts by the needed servings divided by the recipe's `serves`. If the line is optional, so is all it brings. `Dough` also still counts as a recipe of its own.

## 18. What is already at home

Lines with the mark `+`, before the first title, tell what is at home:

```
+ flour: 1 kg
+ salt
```

They are written like ingredients, but `?` and `@` have no special meaning: they are part of the name. Without an amount there is always enough. Messages, first fit used: `missing text`, `too late` (after a title line), `missing name`, `bad amount`.

`buy` takes away what is at home:

- An ingredient at home without an amount is not bought at all.
- Otherwise amounts are subtracted where `buy` would add them up. If nothing remains, the line is left out; otherwise what remains decides the unit.
- An ingredient needed without an amount is not bought if any of it is at home.

Lines at home never decide how `buy` spells a name.

The command `stock` takes no arguments. It gathers the lines at home, added up and printed as `buy` does with ingredients. But an ingredient there without an amount gets only one line, its name. `show`, `scale` and `json` do not print these lines.

## 19. Planning a week

The command `plan` prints a shopping list for chosen recipes:

```
python3 main.py plan "Soup=4" "Apple cake=12"
```

It takes one or more arguments `<title>=<servings>`; the last `=` separates the two. The amounts of each recipe are multiplied by the wanted servings and divided by its `serves`. If a recipe is named several times, its servings are added. Other recipes count only where a named one contains them. In all else the list is made as by `buy` without `--all`; what is at home is taken away once from the whole.

An argument without `=`, or with nothing or only blanks before it, gives `usage: bad argument`. Servings that are not a whole number from 1 up without leading zeros or blanks give `usage: bad servings`.

Each named recipe must exist and have a `serves` line. Otherwise the answer is `cannot: no recipe <title>`, spelled as in the call, or `cannot: no serves in <title>`, spelled as in the text, for the first faulty argument from the left.

## 20. Amounts inside the steps

A step can name an ingredient of its own recipe in braces. Wherever steps are printed (`show`, `scale`, `json`), amount, unit and name replace the braces, with single spaces between:

```
# Bread
serves: 2
- flour: 500 g
- salt
> Mix {flour} and {salt}.
```

`show` prints `> Mix 500 g flour and salt.`, and `scale 4` prints `> Mix 1000 g flour and salt.`

The name is spelled as in the ingredient line, without a `?`. If several ingredient lines of the recipe have the name, the first counts. They may stand below the step. A recipe used as an ingredient is named without `@`: `{Dough}`, not `{@Dough}`, gives `2 Dough`.

The name goes from a `{` to the next `}`; reading continues after that. A `{` without a later `}`, and a `}` outside such a pair, are ordinary characters. If the recipe has no right ingredient line with the name, also for `{}`, the step line is wrong: `unknown ingredient`. Ingredients inside a used recipe do not count.
