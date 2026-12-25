# Two cases added afterwards

`../../../open-points` found two mistakes in the plain runs that no hidden test covers. Here both cases are run on the saved final programs of all three ways. No model runs. The old results stay as they are.

## Written before the run

**Known already.** Both plain runs of each program fail these cases as I first read them; that is how they were found. For `notes` even more is known: `judge/REPORT.md` says that `plan` with `--only` is wrong in all four runs of A and P and in none of N. For `query` I saw while writing this that N's programs keep a full list of the words of the language, that three programs of A and P keep a list of four words, and that the reference program has no check. So this is no blind test; it repairs a count.

**Both were found by looking at plain runs only.** Mistakes that only N or P make could not be found that way. An added case can therefore only make A look worse, never N.

### Case 1, notes: counted

`plan "Soup=1" "Dough=2" --only Dough`, where Soup has no `serves` line. Expected: `flour: 2 g`, exit code 0.

- **The sentence that decides**, request 12: "The other recipes, even those the call names, are left out of the result and cause no `cannot:` error, but their wrong lines are still reported." The request also says "Every command, also each later one".
- **How a fair reader could read it otherwise**: request 19 is newer and says "Each named recipe must exist and have a `serves` line. Otherwise the answer is `cannot: …`". Someone may let the newer sentence win. The reader who wrote the hidden tests did list `plan` with `--only` as a place with several readings (`writers/unclear-notes.md`, 7); after that the writer made all those places clear.
- **Why it counts**: the text as the runs got it names this very situation, "even those the call names" and "no `cannot:` error". Only `plan` names recipes in its call besides `--only`, so the words would mean nothing under the other reading. (`tagged` names tags, not recipes.)
- **Not included**: a named recipe that does not exist at all. "The other recipes" can mean only those in the text. The judge called that open, and it stays uncounted.

Beside it, the same call where Soup is right in itself is run and only shown.

### Case 2, query: unclear, not counted

`from t | select where`, where `t` has the column `a`. Expected as I first read it: `bad query`.

- **The sentence**, request 1: "Names are an English letter, then English letters, digits or `_`, and never a word of the language, now or later."
- **How a fair reader could read it otherwise**: the sentence before it is "Tables are always well formed", and the one after it is about the names in tables. So it can be a promise about the input: no table or column has such a name. Then `where` in a query is just a name that no column has, and `unknown column where` is right. The reference program, by the writer of the requests, has no check for it either.
- **Verdict**: open. `open-points` called this a mistake; that was too sure. It is run on all programs and shown, and enters no count.

### How it is counted

- A run that fails case 1 gets one mistake more, whatever else it does. A message may stand on either output, as in the later rule of `PROTOCOL.md`.
- The tests are the ones of `PROTOCOL.md`: for each program the mean of the two rounds, sign test over the six programs, shown only if all six point the same way.
- **What can change is limited beforehand**: the tie is in spans, and neither case is about spans. In notes N was already below A. So "not shown" could become no better; it could only become worse, if N failed case 1.
