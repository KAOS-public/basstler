# Places that can be read in two ways (no test written)

1. Requirement 1, "separated by one or more spaces": a tab or another white-space character between or around words may count as a space, or make the line a bad statement.
2. Requirements 2 and 7, "digits": for years, amounts and percentages it is not said that only `0` to `9` count; digits of other scripts could be accepted or refused.
3. Requirement 1, quoted text of spaces only (`member anna " "`): valid because it has a character, or empty in meaning and so a bad statement.
4. Requirements 6, 11 and 19, an empty argument (`roster ""`): a message ending in a space (`unknown group `), or a missing argument and so usage.
5. Requirements 19 and 21, `show` for a leader: it "prints what the file says about one member", so it could mark the leader; or it keeps exactly the listed blocks.
6. Requirement 13, `--` alone or an option with an equals sign (`--group=choir`): an unknown option, or the usual shell meaning.
7. Requirement 10, a `#` after a quote that is never closed, with a further quote behind it (`member anna "Anna # "x"`): inside or outside quoted text.
