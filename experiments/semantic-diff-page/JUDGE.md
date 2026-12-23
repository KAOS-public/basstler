# The page of lines left to read: what an independent judge found

The judge did not build the page. It read the code at `d84b6ad1a` and measured with its own scripts
on 23 December 2026.

**Verdict: dropping the page is right. Two claims of the report need correcting.**

| Claim | Judge |
| --- | --- |
| Protocol first, tool frozen before the held-out pull requests | Holds. That the way of deciding was chosen on the tuning pull requests alone cannot be seen from the commits. |
| 0.0% fewer source lines, 1.5% fewer test lines | Holds. Counted again for all 32, an exact match. |
| Without renamed functions counted twice, still 0.0% and 1.5% | Only with each pull request capped at zero. The kindest count, only lines git also shows, gives 7.5% and 3.3%: still far below 20%. |
| 83% of the lines left are new or removed code no proof can remove | Too strong. About 76% is safe: the rest are lines git does not show as changed. |
| After the repair, no planted change is missed | **Only for that set of 130.** Of 88 new edits, each shown by running to change behaviour, the repaired tool calls 22 the same. About half need code that looks at itself; the others are ordinary. |
| The review triage's holes are on an unmerged branch | **Wrong for imports: they are on main today.** The moved functions and the crash are on the unmerged branches only. |

The report's "8 moved functions" are 7 moves and one swap of star imports.

## What the review triage on main calls mechanical

`PythonComparison.text_changes` in `review_triage/comparison.py` and `ImportBindings.agrees_with` in
`review_triage/python_source.py` compare imports as a set, so these pass as "imports" or "formatting"
and `mark-viewed` would hide the file:

- an import removed while the file still uses the name;
- `from one import v` and `from two import v` swapped, which changes what `v` is;
- a star import swapped with an import of a name it also gives;
- an import moved below the line that uses it.

## What is worth keeping

The planted changes, as tests of the review triage. Whether the page's order of reading helps, the data
does not say.
