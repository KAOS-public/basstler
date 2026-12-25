## 1. Check and print the member file

Build a program that checks and prints the text file in which a club keeps its members. It is started as `python3 main.py <command>` and reads the file, as UTF-8, from standard input. Results and messages all go to standard output.

Each line holds one statement: words separated by one or more spaces. Spaces around it do not matter; other white space does not occur. The only statement is

`member anna "Anna Berg"`

with an id and a quoted name. Quoted text is one word, has at least one character (a space is enough) and contains no double quote. Blank lines are skipped, but counted.

`check` prints `ok`. `print` prints every member in the form above, with single spaces, ordered by id. Whenever a command, now or later, has nothing to print, it prints `none`. The exit code is 0.

For every other line the program prints `line 3: bad statement` (lines count from 1) and no results; exit code 1.

Any other way of starting it prints only `usage: main.py <command>`, literally, whatever the file holds; exit code 2. Empty arguments do not occur.

## 2. Rules for ids

Every id in the file, whatever kind of thing it names, now or later, has 1 to 20 characters: first a letter `a` to `z`, then letters `a` to `z`, digits `0` to `9` or hyphens. Otherwise the line gets the error

`line 4: bad id Anna`

An id belongs to one thing in the whole file, even where the things are of different kinds. The first line that declares it without an error keeps it. Every later line that declares it again gets an error naming that first line:

`line 7: id anna already used in line 2`

These errors are reported like a bad statement: one output line each, no results, exit code 1.

## 3. How errors are reported

These rules hold for every error in the file, also for kinds of errors that come later, and for every command.

If the file has errors, the program prints only the error lines, by ascending line number, and exits with 1.

A line gets at most one error, the first one found in this order:

1. `bad statement`: the first word is no known statement (case matters), there are too many or too few words, or quotes are missing, superfluous or in a wrong place, as in `anna"Anna"`.
2. The other words from left to right; for each, first whether it is well formed, then whether what it names exists.
3. Rules about the statement as a whole.

A line with an error counts as not being there: it declares nothing and changes nothing. So after a faulty `member anna Anna`, a second line `member anna "Anna Berg"` is fine, and does not get `already used`.

## 4. Groups

The club has groups, such as a choir. A new statement declares one, with an id and a quoted title:

`group choir "The Choir"`

`print` prints all groups after all members, in the same form as the statement, with single spaces, ordered by id. There is no empty line between members and groups.

Example input:

```
group choir "The Choir"
member bob "Bob Lind"
member anna   "Anna Berg"
```

`print` answers:

```
member anna "Anna Berg"
member bob "Bob Lind"
group choir "The Choir"
```

## 5. Members join groups

`join anna choir` puts the member `anna` into the group `choir`. The first id must be that of a member, the second that of a group. The errors are:

- `line 3: unknown member anna`
- `line 3: unknown group choir`
- `line 3: anna is already in choir`, when an earlier line has put this member into this group.

An id of the wrong kind is unknown too: if `choir` is a group, `join choir choir` gives `unknown member choir`.

In this and in every later statement, an id may only be used after its declaration: what is declared on a later line, or on the same line, is still unknown.

`print` prints the joins after the groups, as `join anna choir`, ordered by the member's id and then by the group's id.

## 6. Roster of a group

The new command `roster <group>`, for example `python3 main.py roster choir`, lists the members of one group. There is one output line per member, with the fields id and name, separated by a space, a vertical bar and a space:

```
anna | Anna Berg
bob | Bob Lind
```

The lines are ordered by the member's id. The exit code is 0.

If the file has no errors but declares no group with the given id, the only output is `unknown group choir`, without a line number, and the exit code is 1. This is also the answer when the argument could not be an id at all, such as `Choir!`.

`roster` without a group, or with more than one, is a wrong way of starting the program.

## 7. Yearly fees

`fee choir 2024 30` says that being in the group `choir` costs 30 in the year 2024. A second fee for the same group and year gives `line 5: fee for choir 2024 already set`.

Two rules hold for the whole program, also for later statements; digits in all numbers are only `0` to `9`:

- A year is exactly four digits, from `1900` to `2099`. Otherwise: `line 5: bad year 24`.
- An amount of money is one to six digits, optionally followed by a dot and exactly two digits: `30`, `0`, `7.50`. Otherwise: `line 5: bad amount 7.5`. Amounts are always printed with two decimals and without needless leading zeros: `30.00`, `0.50`. Sums may grow beyond six digits.

`print` prints the fees after the joins, as `fee choir 2024 30.00`, ordered by the group's id and then by year.

## 8. List of groups, and one order for everything

The new command `groups`, without further arguments, lists all groups, one per line, with the fields id, title and number of members:

```
band | Brass Band | 0
choir | The Choir | 12
```

There is one order for everything the program lists, in all commands and in each block of `print`, now and later. Lines are ordered by the ids and years in them, from left to right: the first one decides, among equals the next one, and so on. Ids are compared character by character, a hyphen before digits, digits before letters, and a shorter id before a longer one that starts with it. Years go from early to late. Names, titles, amounts and counts play no part. Lines that are still equal keep the order of the file.

## 9. Notes

The secretary wants to write remarks into the file:

`note anna "Has a key"`

The id may be that of a member or of a group. If it is neither, the error is `line 6: unknown id anna`. The same id may have any number of notes, even with the same text.

`print` prints the notes after the fees, in the same form as the statement, with single spaces. Notes of members and of groups are not separated: they form one block. No other command shows notes.

## 10. Comments

A `#` outside quoted text starts a comment. Reading from the left, a double quote opens quoted text and the next one, even after a `#`, closes it. The comment goes to the end of the line; the program treats the line as if it ended just before the `#`, even when no space stands there. A line that has only a comment is skipped like a blank line, but counted.

```
# founders
member anna "Anna Berg"# since 1998
member bob "Bob #1"
```

The first line is skipped, the second declares Anna Berg, and the third declares a member whose name is `Bob #1`. What stands in a comment, including double quotes, never causes an error. `print` does not print comments.

## 11. The bill for a year

The new command `bill <year>`, for example `bill 2024`, prints what each member owes for that year: the sum of the fees for that year of all groups the member is in. A group without a fee for that year costs nothing.

```
anna | Anna Berg | 45.00
bob | Bob Lind | 30.00
total | 75.00
```

The fields are id, name and amount. Members who owe 0.00 are left out. The last line has the word `total` and the sum of the amounts above it. If no member owes anything, the total line is not printed either.

If the file has no errors but the argument is not a valid year, the only output is `bad year 24`, without a line number, and the exit code is 1. `bill` needs exactly one argument.

## 12. Statements in any order

Until now an id could only be used on lines after the one that declares it. This rule is withdrawn. From now on a statement may use an id that is declared anywhere in the file, before or after it. An id is unknown only if no line without an error declares it as the needed kind of thing.

So this file is correct:

```
join anna choir
group choir "The Choir"
member anna "Anna Berg"
```

Where two lines contradict each other, such as two declarations of one id, two equal joins or two fees for the same group and year, it is still the later line that gets the error.

## 13. Options, and output for spreadsheets

Arguments that begin with `--` are options. For every option, now and later: it may stand anywhere among the arguments, even before the command, and at most once. An option that is given twice, is unknown, or is not meant for the command is a wrong way of starting the program. `--` alone and forms with an equals sign, such as `--csv=x`, are unknown options.

The first option is `--csv`. It is meant for every command, now and later, whose results are lines of fields separated by ` | `; so not for `check` and `print`. With it, the fields are separated by a comma without spaces, and a field that itself contains a comma is put in double quotes:

```
anna,"Berg, Anna",45.00
total,45.00
```

This holds for the total line too. The answer `none` and all error messages stay as they are.

## 14. Payments

`paid anna 2024 20` says that the member `anna` has paid 20 for the year 2024. A member may have several payments for one year, even equal ones; all of them count.

`print` prints each payment on its own line at the very end, after all other statements, as `paid anna 2024 20.00`.

The new command `due <year>` looks like `bill <year>` and has the same argument error, but its amounts are what is still to be paid: what `bill` says the member owes for that year, minus the sum of the member's payments for that year. Members for whom this is zero or less are left out, and do not reduce the total. If nobody is left, there is no total line. `bill` itself does not look at payments.

## 15. No more notes

For reasons of privacy, remarks about people must disappear from the file. Until now a line such as `note anna "Has a key"` attached a remark to a member or group, and `print` printed it. This feature is withdrawn altogether. From now on `note` is no statement: every line that begins with this word, however it goes on, gets the error an unknown statement gets, for example

`line 6: bad statement`

Whoever wants to keep a remark can write it as a comment. `note` is still allowed as an id, as in `member note "Nora Oten"`.

## 16. Members are ordered by name

Until now members were ordered by their ids, like everything else. From now on, wherever the order of lines depends on a member, the member's name decides instead of the id. Names are compared character by character as they are written, from the first character on; `A` to `Z` count as `a` to `z`, all other characters go by their Unicode number, and a shorter name comes before a longer one that starts with it. If two members have the same name by this comparison, their ids decide as before.

This holds for all lists of members and also in `print`: for the `member` lines, and for statements that name a member, such as `join` and `paid`. What follows the member on such a line decides only within the same member.

Groups are still ordered by id. The total line stays last.

## 17. Discounts

`discount anna 50` gives the member `anna` a discount of 50 percent on everything, in all years. The percentage is a whole number from `1` to `100`, without leading zeros or a percent sign. Otherwise the error is `line 8: bad percentage 0`. A second discount for the same member gives `line 9: discount for anna already set`.

What a member owes for a year is now the sum of the fees, reduced by the discount. The reduction is applied once to the sum, not to each fee. The result is rounded to whole cents, half a cent upwards: 50 percent off 0.25 leaves 0.13. `bill` and `due` both use this amount.

`print` prints the discounts after the fees and before the payments, as `discount anna 50`.

## 18. Fees stay valid

Until now a group without a fee for the asked year cost nothing in that year. From now on a fee stays valid until the group has a newer one: if a group has no fee for the asked year, the fee of the latest earlier year that has one counts. Only when the group has no fee for the asked year or any year before it does it cost nothing.

With

```
fee choir 2020 30
fee choir 2023 0
```

the choir costs nothing in 2019, 30.00 in 2020, 2021 and 2022, and nothing from 2023 on.

This holds wherever the program works out what members owe. `print` still prints only the fees that are in the file.

## 19. Everything about one member

The new command `show <member>` prints what the file says about one member:

```
member | anna | Anna Berg
discount | 50
group | band | Brass Band
group | choir | The Choir
paid | 2024 | 20.00
```

The blocks come in this order: first the member with id and name; then the discount, if there is one; then one line per group the member is in, with id and title; then one line per payment, with year and amount.

If the file has no errors but declares no member with the given id, the only output is `unknown member anna`, without a line number, and the exit code is 1. `show` needs exactly one argument.

## 20. Joining for certain years

A join may end with one or two years:

- `join anna choir 2022`: in the group from 2022 on, without an end.
- `join anna choir 2022 2024`: in the group from 2022 up to and including 2024.

For years outside this period the member owes nothing for this group. A join without years counts for all years, as before.

If the second year is before the first, the error is `line 4: bad period 2024 2022`. Such a line may also repeat a join; the bad period is then reported. A member can still be put into the same group only once, whatever the years.

`print` prints the years that were given, as `join anna choir 2022 2024`. Everything that does not work out what is owed treats these joins like all others: the member is in the group.

## 21. Group leaders

`leader anna choir` makes the member `anna` the leader of the group `choir`. The member must be put into the group by a correct `join` line, anywhere in the file; otherwise the error is `line 5: anna is not in choir`. A group has at most one leader. A second `leader` line for the group, even with the same member, gives `line 6: leader of choir already set`. If both errors apply, the first is reported.

`print` prints the leaders after the joins and before the fees, as `leader anna choir`.

Until now `roster` ordered all members of the group by name. There is now one exception: the leader's line comes first, and has the word `leader` as a third field. The others follow, ordered by name as before, with two fields:

```
zoe | Zoe Adler | leader
anna | Anna Berg
```

All other lists keep their order, and `show` does not mention leaders.

## 22. Results in spite of errors

Until now a file with errors gave nothing but its error lines. There is now one exception, the option `--force`, meant for every command except `check`. With it, the program first prints the error lines as usual, and directly after them exactly what the command would print if the faulty lines were not in the file. The exit code is 1.

`print --force` for

```
member anna Anna
member bob "Bob Lind"
```

prints

```
line 1: bad statement
member bob "Bob Lind"
```

What comes after the error lines may also be `none` or a message about an argument, such as `unknown group choir`. If the file has no errors, `--force` changes nothing, not even the exit code. Without `--force` everything stays as it was.

## 23. Overview of the years

The new command `years`, without further arguments, prints one line for each year that is written in at least one `fee` or `paid` statement:

```
2023 | 75.00 | 75.00 | 0.00
2024 | 75.00 | 50.00 | 30.00
```

The fields are the year, the sum of what all members owe for it, the sum of all payments for it, and the sum of what is still to be paid. The second field is the total of `bill`, the fourth the total of `due` for that year, or `0.00` where these commands print no total. As a member may pay too much, the fourth is not always the second minus the third.

A year appears even if all its amounts are `0.00`. Years that only appear in `join` statements are not listed. There is no total line.

## 24. Bill for one group only

The commands `bill` and `due` get the option `--group <id>`, for example `bill 2024 --group choir`. The argument directly after `--group` is the group's id. If there is none, or it begins with `--`, that is a wrong way of starting the program.

With the option, only members who are in this group are listed, whatever years their join is limited to. Their amounts do not change: they still cover all their groups. The total is the sum of the listed amounts.

If the file declares no such group, the only result is `unknown group choir`, without a line number, with exit code 1. If the year is wrong as well, only the message about the year is printed.
