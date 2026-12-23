# Places with two readings (no test written)

1. Req 1/2/17/20: a faulty `-` or `>` line before the first title (`- egg: 0`, `- : 3`, `> {x}`). Reading A: `no recipe yet` first, as the older message. Reading B: the newer `missing name`, `bad amount`, `unknown ingredient` first. The order between the two message lists is not stated.
2. Req 1: which characters end a line (`\r\n`, form feed, U+2028). A: only `\n`. B: all that count as line ends elsewhere.
3. Req 5: letters whose small and capital forms do not map one to one (`ß`/`SS`, `İ`). A: compared in small letters. B: full case folding.
4. Req 8: a key without a colon (`serves`). A: `unknown line`, it has not the form of an information line. B: `bad value`, the value is missing.
5. Req 9: servings with blanks in the argument (`scale " 4"`). A: `bad servings`. B: blanks at the ends do not count; only req 19 names blanks.
6. Req 12/18: `stock --only Soup`. A: all lines at home, as they belong to no recipe. B: only what concerns the soup, or nothing.
7. Req 12/19: `plan "Soup=4" --only Cake`, both existing. A: the soup is left out, `nothing`. B: `cannot: no recipe Soup`. C: `--only` has no effect on named recipes.
8. Req 13: `tagged ""` or only blanks. A: a tag no recipe has, `nothing`. B: a faulty argument.
9. Req 14: `- pepper??`. A: name `pepper?`, optional, printed `- pepper? ?`. B: a second `?` is a fault or is dropped too.
10. Req 16/17: a circle in which one line is already wrong for another reason (`@B` has `no serves`, B leads back). A: the other line is still `circular recipe`, as every line on a circle is wrong. B: it is right, as a wrong line is not used for anything.
11. Req 16/17/20: a step naming a used recipe whose line is wrong only because of `no serves` or `circular recipe`: `unknown ingredient` is consistent with req 16, but whether such checks of the whole text come before the steps are judged is not stated.
12. Req 20: `{@Dough}`. A: `unknown ingredient`, the name is `Dough`. B: the same as `{Dough}`.
