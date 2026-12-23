# Answer to the judge

`REPORT.md` is the judge's report, unedited. The judge was a fresh session that had not built the experiment. Its scripts expect a copy of `experiments/many-changes` as `exp/` and of the three reference programs as `ref/` beside them; both were left out here because they only repeat this folder.

## Accepted, and corrected in the README and on the page
- B and C also contain the sentence of N. So "B against A" is not the effect of the text file. With N and B both at zero, no effect of the text file beyond the sentence was seen.
- "None of A wrote the rules down" is wrong. None made a file for them, but A wrote many into docstrings and comments. Checked in `ledger2-A-1`, whose first docstring is a long list of rules.
- The main measure counts a mistake once for each command in which it shows. By cause the judge finds 1 to 4 per chain of A (mean 2.4) and a mean of 0.22 for C. Both counts are now given.
- With the three programs as the unit, an exact test cannot go below p = 0.25. The p values speak about these three programs only.
- "Without a mistake" was too strong for N and B. In `tracker2-B-1` and `tracker2-N-3` a user name longer than 12 characters that is only looked up is answered with `bad_value`; the text limits only names that are added. Checked on all twelve `tracker2` programs: only these two do it. The hidden tests do not ask for it. So N and B passed every hidden test, which is what is now written.
- N was added because it did well in a pilot on these same programs, so the counted runs repeat that pilot; they do not test the sentence on new programs.
- "List price" and the third program were not explained on the page.

## Not accepted
1. **`left` in the answer of `interest` as a second honest reading.** Requirement 3 of `ledger2` says that every command that takes money out of an account, also those added later, answers with `left`. The requirement of `interest` says that it is paid out of `bank`. Nothing is left open. That my reference program first lacked the field was an oversight, the same one that A made; two readers of all requirements got it right. The table without it is in the report. It changes no conclusion.
2. **"The only such case" as a mere lower bound because of 44 rewritten cases.** The judge did not read them. I read all 44: each fails because the new requirement changes what the case expected (the new fields `day`, `failed`, `minutes` and `blocked_by`, `block` with `blocker` instead of `by`, and the two changed rules in 16 or 18). None is a break of the program that the check caught. The count of one stands for what the transcripts show; long outputs are cut there, so it stays "that we found".
3. **"Nothing is shown" as a verdict on the main result.** The unit and the test were fixed before the first counted run, and the test exchanges runs only within a program. For these three programs it holds. It says nothing about other programs, which is now written beside the numbers.

## Open, neither accepted nor refused
- Three points that the requirements leave open and no hidden test asks for (`by` with an unknown user while protection is off, archived items in `inbox`, `set_limit` for `bank` below zero). For the last one all twelve programs differ from my reference, so the reference may well be the one that is wrong. No result depends on it.
- Whether the file helped or the extra care: the data cannot tell. A run where the agent gets the sentence but may not write notes would.
