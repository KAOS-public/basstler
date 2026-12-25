# Text renderer

Turns a marked-up text into plain text of a limited width.

    python3 main.py render [--width N] [--page N] < input.txt
    python3 main.py outline [--width N] < input.txt
    python3 -m pytest

- `main.py`: command line and the options of each command
- `options.py`: reads and checks the options
- `render.py`: splits the text into blocks and joins the printed blocks
- `outline.py`: the overview of the headings
- `blocks.py`: paragraphs, headings, bullet and numbered lists, rules, boxes, quotes, columns and
  verbatim text, the table of contents, and how each is printed
- `table.py`: reads the rows of tables and prints them
- `nesting.py`: puts the parts into their blocks; settings and room in each
- `directives.py`: the directive table and the reading of directive lines
- `errors.py`: the error about a line of the text
- `names.py`: the rule for names that users invent; puts values in for `{name}`
- `numbering.py`: counts the numbered headings
- `notes.py`: numbers the references to notes and prints the list of notes
- `fill.py`: fills words into lines and shortens text that stays on one line
- `align.py`: aligns the filled lines of a paragraph
- `pages.py`: cuts the output into numbered pages
- `tests/`: tests

## Requirements in force

### 1. Fill paragraphs

`render` reads the text from standard input and prints the result, with exit
code 0. If the first argument is missing or not a known command, the program
prints `error: usage` and exits with code 2.

The input holds only printable ASCII characters, spaces, tabs and line ends.
"Blanks" means spaces and tabs. A line with nothing but blanks is a blank line.

Neighbouring lines that are not blank form a paragraph. Its words, separated by
blanks, are printed with one space between them, as many on each line as fit
into the width (see 2). A word longer than the line starts on a new line and is cut
(see 14). The next words follow its last piece.

One empty line is printed between two paragraphs. No printed line ever ends in a
space. An input without words prints nothing.

### 2. Choose the width

`--width N` sets the width of the output, from 20 to 200. Without it the width
is 60.

This holds for all options, now and later. Options follow the command, in any
order, and each takes the next argument as its value, whatever that looks like.
A number is written with digits only and without a leading zero.

Wrong arguments are reported before the text is looked at, with one line and
exit code 2. They are checked from left to right and only the first error is
printed. For one option the checks come in this order:

- `error: unknown option: --foo` for an argument that stands where an option
  should and is no option of this command (`foo` gives
  `error: unknown option: foo`)
- `error: option given twice: --width`
- `error: missing value: --width` if no argument follows
- `error: bad value: --width: 12` for a value that is not allowed
  (`error: bad value: --width:` if empty)

A missing or unknown command is reported before all of these.

### 3. Headings

A line that starts, in its first column, with one, two or three `#`, then at
least one blank and at least one word, is a heading of level 1, 2 or 3. Its
title is its words, one space between them. Any other line with `#` is ordinary
text. A heading needs no blank lines around it: it ends the paragraph before it,
and the next line starts anew.

Level 1 is printed with a line of `=` below, level 2 with a line of `-`, both as
long as the printed title. Level 3 is the title alone. One empty line separates a
heading from its neighbours.

Everything in the output that has to stay on one line, as a title does, is
shortened if it is longer than its room: it is cut to three characters less than
the room, and `...` is added. In a room of three characters or less, only dots
are printed, as many as fit. This holds for later additions too.

### 4. Directives and errors

A line with `.` in its first column and a letter right after it is a directive.
Its name runs to the next blank. The rest is its argument, without blanks at its
ends, every run of blanks inside turned into one space. Case matters. A directive
ends the paragraph before it.

`.rule` takes no argument and prints a full line of `-`.

For all directives and errors in the text, now and later:

- One empty line separates neighbouring parts of the output. A part that prints
  nothing leaves none.
- An error prints only its line, no layout, with exit code 1.
- Reading goes from top to bottom and stops at the first error it meets. Only if
  it meets none, errors that show at the end count: the smallest line number,
  there the leftmost.
- Within a line, `line 3: unknown directive: .foo` comes first, then
  `line 3: bad argument: .rule` for a missing, unwanted or not allowed argument,
  then any other error.

### 5. Bullet lists

A line made of 0, 2 or 4 spaces, then `-`, at least one blank and at least one
word is a list item of level 1, 2 or 3. With any other indentation it is
ordinary text.

An item ends the paragraph or item before it. Lines of ordinary text directly
below an item belong to it. A blank line, a heading or a directive ends the
list; an item after that starts a new list. Items of one list are printed without
empty lines between them, and the list is one part of the output.

An item is printed with two spaces for each level below the first, then `- `,
then its words, filled like a paragraph into the room that is left. Its further
lines start under its first word. Any level may follow any other.

### 6. Alignment

`.align left`, `.align right`, `.align center` and `.align justify` set how the
paragraphs after it are printed, until the next `.align`. At the start it is
`left`. Headings, list items and everything else that is not a paragraph are not
affected.

- `right`: every line ends at the right edge.
- `center`: the free space is split in two halves. If it is odd, the left half
  is the smaller one.
- `justify`: every line except the last one of the paragraph is stretched to the
  full width. The missing spaces are handed out one at a time to the gaps between
  the words, from left to right, and again from the left until none is missing.
  A line with a single word stays as it is.

Example for a line of 20 characters: `aa bb cc dd ee` has 14 characters, so 6
spaces are missing, and it becomes `aa   bb   cc  dd  ee`.

### 7. Boxes

`.box`, with an optional title as argument, starts a box, `.end` ends it:

    +- Title ----------+
    | text             |
    +------------------+

The box fills its room. Without title both lines are equal. With one the top
line is `+- `, title, space, then `-` up to the final `+`; the title's room is
the box less five characters. The content may be anything, boxes too, laid out
four characters narrower. An empty box is two lines.

For every block (everything closed by `.end`), now and later:

- `.end` closes the innermost open block. If none is open:
  `line 5: nothing to end`. At the end of the text, an open block gives
  `line 2: not closed: .box`, with its first line.
- A block starts with the settings around it. What directives inside it change
  for the text after them is undone at its `.end`.
- A block or list item that leaves less than 8 characters for its text gives
  `line 2: too narrow`, when its first line is read.

### 8. Numbered lists

Written with `+` in place of `-`, a list item is numbered. Everything else about
such a line is the same, and both kinds may be mixed in one list.

It is printed with its number, a dot and a space in place of `- `, so its text
starts further right when the number has more digits. The further lines of an
item start under its own first word.

The number is one more than that of the last numbered item of the same level in
the same list. It is 1 if there is none, or if an item of a higher level (one
with less indentation), of either kind, stands between them.

Input:

    + wash
      + hands
      - face
      + feet
    + eat
      + bread

Output:

    1. wash
      1. hands
      - face
      2. feet
    2. eat
      1. bread

### 9. Verbatim text

`.verbatim`, without argument, starts a block whose lines are printed as they are
written, for code and drawings. Spaces at the start of a line and between words
are kept, and blank lines are printed as empty lines, also the first and last
ones. Blanks at the end of a line are dropped first of all, and every tab that is
left becomes four spaces. Each line of the input is one line of the output; it is
never filled or continued on a next line, so a line longer than its room is
shortened (see 3).

Nothing inside has a meaning. Lines that look like headings, list items or
directives are printed like all others. The block is closed only by a line that
has `.end` in its first column and nothing but blanks after it.

A verbatim block without any lines prints nothing. The whole block is one part of
the output.

### 10. Values

`.set product Super Tool` gives the name `product` the value `Super Tool`. In the
lines after it, `{product}` stands for that value. Names can be set again. Without
name or value the argument is bad. Like every change by a directive, a value set
inside a block is undone at its `.end`.

All `{name}` in a line, also inside further braces, are replaced from left to
right before the line is read in any other way, as if it had been written with the
values. This is done in every line, directives included, except in verbatim text.
A value put in is not searched again. A `{name}` without a value is an error, and
`{{` gives a single `{` (see 18). Braces around anything but a name stay as
written.

All names that users invent, now and later, follow one rule. A name is a letter
followed by letters, digits or `-`, at most 20 characters in all. Capital and
small letters are the same: `{Product}` works. A directive that gets something
else as a name reports `line 4: bad name: 2nd`. Errors show a name as written
there, after values are put in.

### 11. Columns

`.columns N`, with `N` one of `2`, `3` and `4`, starts a block whose content is
printed in columns side by side. `.next`, without argument, goes on to the next
column. `.end` closes the block.

All columns have the same width: three spaces stand between two columns, and what
is left of the room is divided by `N`, rounded down. Spare characters stay unused
at the right. Each column is laid out by itself and may hold anything; settings
carry on from one column to the next. All columns start on the same line, and
shorter ones are followed by empty space. Columns that are never reached stay
empty. If no column prints anything, the block prints nothing.

A `.next` after the last column gives `line 9: too many columns`. A `.next` where
the innermost open block is not `.columns` gives `line 9: no columns here`.

Input, with `--width 21`:

    .columns 2
    left
    .next
    right side
    .end

Output:

    left        right
                side

### 12. Tables

`.table`, without argument, starts a block of rows. It is closed only by a line
with `.end` in its first column and only blanks after it. Every other non-blank
line is a row, whatever it looks like, even `|` alone. `|` separates cells.
Blanks around cells are dropped, runs of blanks inside become one space. Short
rows get empty cells at the end.

A column is as wide as its longest cell, at least 1. Two spaces separate
columns. While the table is wider than its room, the widest column loses one
character, of several the rightmost. If it does not fit with all 1 wide, its
`.end` reports `line 3: too narrow` with the line of `.table`.

Below the first row, `-` fills each column. A column stands right, first row
included, if below it are only numbers and empty cells, at least one number. A
number is digits, optionally `-` before and `.` with digits after. Others stand
left.

    Item  Price
    ----  -----
    Tea    2.50

Without rows nothing is printed.

### 13. Table of contents

`.toc` prints a list of all headings of the whole text, those before it and
those after it, wherever they stand, also inside boxes and other blocks. They
come in the order of their lines in the input.

Each heading takes one line: two spaces for each level below the first, then the
title. There are no empty lines between them. The full title counts here, not
what is left of it where the heading is printed in a narrower place. A line of
the list that is longer than the room of the `.toc` is shortened (see 3).

An argument `1`, `2` or `3` limits the list to headings up to that level:
`.toc 2` leaves out level 3. Without argument all levels are listed. If there is
nothing to list, `.toc` prints nothing.

Input:

    .toc
    # Start
    ## First steps

Output:

    Start
      First steps

    Start
    =====

    First steps
    -----------

### 14. Hyphens in cut words

While what is left of a cut word is longer than the line, a piece one character
shorter than the line is printed with `-` after it. The last piece has no `-`,
and the next words follow it on the same line. A word that is exactly as long as
the line is not cut.

This holds wherever words are filled into lines, also in list items, where the
line is the room that is left for the text. Text that is shortened with `...` is
not affected.

Example with `--width 20`, for the input `see abcdefghijklmnopqrstuvwxyz now`:

    see
    abcdefghijklmnopqrs-
    tuvwxyz now

### 15. Quotes

`.quote`, with an optional author as argument, starts a block for quoted text;
`.end` closes it. The content may be anything and is laid out two characters
narrower. Every line of it is printed with `> ` before it; an empty line becomes
a single `>`.

If an author is given, one more line follows directly below the content, without
an empty line between: `> `, then `-- ` and the author, moved to the right edge
of the room. This line stays on one line (see 3). It is printed even if the quote
has no content. A quote with neither content nor author prints nothing.

Input, with `--width 24`:

    .quote Ada
    Numbers are not the only thing.
    .end

Output:

    > Numbers are not the
    > only thing.
    >                 -- Ada

### 16. Notes

`.note tea Green tea only.` defines a note with the label `tea`, a name, and a
text. Without either the argument is bad. In paragraphs and list items, `[^tea]`
is replaced by its number, as `[1]`, before words are filled into lines.
Elsewhere, note texts included, `[^tea]` stays as written, and so does `[^...]`
around anything but a name.

Notes are numbered 1, 2, 3 in the order of their first reference in the input. A
note belongs to the whole text and may be defined anywhere, before or after its
references.

After all other output comes one last part: a line of ten `-`, and directly below
it the notes that are referred to, by number. Each is `[1] ` and its text, filled
into the full width, further lines starting under the first word. Without
references there is none.

A label defined again gives `line 7: note given twice: tea`. A reference without
a note gives, at the end of the text, `line 2: unknown note: tea`.

### 17. Numbered headings

`.numbering on` makes the headings after it carry numbers, `.numbering off` stops
this. At the start it is off. Any other argument, or none, is bad. Like every
change by a directive, it is undone at the `.end` of the block it stands in.

The number stands before the title with one space between and is part of the
title from then on, wherever the title is shown. A heading of level 1 has the
number `1`, of level 2 `1.1`, of level 3 `1.1.1`.

There is one count for each level. A numbered heading adds one to the count of
its own level and sets the counts of the deeper levels to 0. Its number is the
counts from level 1 to its own level; a level that had no heading yet shows `0`,
as in `0.1`. Headings without number change no count. The counts run through the
whole text: they are never set back by `.numbering` or by the start or end of a
block.

Input:

    .numbering on
    ### Tea
    # Food
    ### Bread

The titles are `0.0.1 Tea`, `1 Food` and `1.0.1 Bread`.

### 18. Unknown values are errors

A `{name}` without a value gives `line 6: unknown value: prodct`, with the name
as written. Of several on one line, the leftmost is reported. As values are put
in before a line is read in any other way, this error comes before every other
error of its line, an unknown directive included. It is reported in every line in
which values are replaced.

To print a brace before a name, it is written twice: `{{` gives a single `{`, and
the search for names goes on behind both braces, from left to right. So `{{tea}`
gives `{tea}`, and `{{{tea}` gives `{` and then the value of `tea`. A `}` never
needs doubling: `{{tea}}` gives `{tea}}`. Braces that hold anything but a name,
such as `{ }` or `{2nd}`, are printed as they are.

### 19. Pages

`--page N`, from 10 to 200, cuts the output of `render` into pages of `N` lines
for printing. Without it nothing changes.

First the whole output is laid out as usual. Then each page takes the next
`N` - 2 lines of it, followed by an empty line and a line with the page number as
`- 1 -`, centred in the width; if the free space is odd, the left half is the
smaller one. Pages follow each other directly.

Empty lines that would be the first ones of a page are left out, on the first
page too. When only empty lines are left, no further page is started. If the last
page has too few lines, empty lines are added before its last two lines, so that
it has `N` lines too. An output without any lines, or with empty lines only,
prints nothing.

### 20. Outline

A second command, `python3 main.py outline`, reads the same kind of text and
prints only an overview of its headings, so that authors find their way in long
texts. Its only option is `--width`, with the same meaning as for `render`.

Each heading of the text, wherever it stands, takes one line, in the order of the
input: the number of its line in the input, `: `, two spaces for each level below
the first, and the title. There are no empty lines between them. The whole line,
number included, has the full width as its room. A text without headings prints
nothing.

A text that `render` refuses at the same width is refused by `outline` with the
same error and exit code.

Input:

    Hello.
    # Start
    ## First steps

Output:

    2: Start
    3:   First steps
