# Judgement of "a pull request as named actions" (commit 96495c361)
Scripts are beside this file; they need the project clones in `clones/` here.
## Verdict
"Does not work yet" holds. Bar 1 fails clearly. Bar 2 fails too, but by how much depends on
what counts as wrong. The report's safety claims are stronger than the evidence.
## 1. Numbers and protocol
My own replay and line count (recompute.py, stats.py) reproduce the result:
- Median share of lines explained 12.98% (95% 3.4 to 22.8). 20 of 70 reach a third. 18 get 0.
- All lines pooled 24.4%. With blank lines 11.4% (report: 11.5).
- Items against hunks: fewer in 8, more in 34. 568 actions plus 429 hunks against 760.
- Wrong actions: the maker's 86 / 2 / 5 / 7 verdicts add up to 12.

Protocol: committed 09:11:23, pushed 09:11:25, before the first code commit.
The first run that was thrown away: the claim holds. All 22 crashes are one NameError
(`PLACEHOLDER`). The other 48 results equal the final ones apart from seconds. The frozen
copy equals ede678553. Later program code differs by one import line.

Not said in the README:
- 50 of the 70 diffs had been marked line by line in the earlier harmless-edits experiment,
  committed at 08:40, before this protocol. I see no sign that this helped: median 6% on
  those 50 against 22% on the 20 new ones.
- "Actions plus the rest give the head byte for byte" proves nothing about the actions.
  The rest is computed as the diff from the replayed state to the head (measure.py,
  `is_reproduced`). It can only catch a broken patch. The report lists it under "what works".
- Matching never pairs a definition of fewer than 12 words and signs across places.
## 2. My own judgement of 50 drawn actions (seed 7), made before opening the verdicts
I had seen the README's summary of the errors, so I was not fully blind.

On "did this change happen, is the behaviour label right" I agree on all 50: #6 (pandas,
only 2 of 4 places become `result1`) and #68 (pydantic, a guard around a no-op) are wrong.
The other disagreements are about how strict to be:
| # | Sentence and judgement | Code | Mine | Maker |
|---|---|---|---|---|
| 54 | remove `extract_zipped_paths` import; "loading the module may have done something" | `.utils` is still imported by the same statement | reason false | right |
| 62 | remove `from .globals import current_app`; same reason | `.globals` is still imported three times | reason false | right |
| 11,12,43,45,53,55,92 | add a name to an import; "loading the module may do something" | the module was already imported | reason false | right |
| 90 | add `HTTPStatus` to 4 files; "the file used such a name before" | false for 3 files in the base | reason false | order only |
| 4 | use `expanded_extras.keys` instead of `set` | `set()` was an empty collector in a loop that was rewritten | misleading | right |
| 70 | use `size` instead of `self` | `self.width` became `size.width` | misleading | right |
| 18 | change a foreign key in `PointSpatialRelationDAO` | that class is not in the base; earlier actions make it | order only | right |
| 80 | add arguments to `create_autospec(…)` | the base had `AsyncMock()`; I missed this | right | order only |
The maker did count false reasons on removed imports as wrong (#73, #94). By that same rule
#54 and #62 are wrong too. In all 100, 14 actions give a "loading the module" reason for a
module already imported (imports_reason.py). None is among the 12. So:
- only "what happened" is wrong: 5 of 100. The bar (at most 5) would be met.
- the maker's count: 12. Bar missed.
- false reasons counted evenly: about 26. Bar missed by far.

Unfair the other way: 4 of the 12 are one renaming mistake in one pull request. Without
them it is 8, still over.

A serious case nobody drew: flask 5818, action 0, "Rename variable `app` to `ctx` in 12
places", **keeps behaviour**. In fact the variable now holds the app context, not the app
(`ctx = app_ctx._get_current_object()`, then `ctx.app...`). Of 6 "rename variable, keeps
behaviour" actions in the real data, at least 3 are such false accounts (this and both
pandas ones).
## 3. Matching
Matching does not explain the low share. I paired removed and added functions and classes
myself (60% or more equal words, any name): 41 pairs. The program names 27. It lists 8 as
"maybe". It misses 6, of which 3 are unrelated 3-line methods. The real misses are two
renamed tests and `RequestContext.copy` to `AppContext.copy`; one `__repr__` is doubtful.
No renamed files. Methods of renamed classes are covered by the class action.
Even if every "maybe" and every miss were explained, the median rises only from 13.0% to
15.6% (230 lines). Lines that reappear word for word elsewhere are 8.7% of all lines.
This differs from the robot-plan experiment. Matching of single statements was not tested.
## 4. Is 13% fair? (newdefs.py)
Wholly new functions and classes hold 4,754 of 10,467 changed lines (45%). The report's
"a bit more than a third" is a mean per pull request.
| Variant | Median | 95% | Reach a third |
|---|---|---|---|
| as measured | 13.0% | 3 to 23 | 20 |
| new definitions out of both sides | 29.1% | 19 to 40 | 32 |
| also comments and docstrings out | 34.9% | 25 to 55 | 37 |
| "add function X" counts as one action | 72.5% | 62 to 81 | 56 |
- Leaving them out is honest as a second number: "of changes to existing code". It does not
  flip the bar, but it is close. The report should show it. 13% undersells the idea on edits.
- "Add function X" as an explanation is a trick. The reader must still read every line.
- Dropping comments too is fitting the number to the bar.
## 5. Length (length.py)
The explanation is not shorter. Sentences plus left lines against the diff, in words:
- changed lines only: median ratio 1.00. Shorter in 24, longer in 28.
- with context lines: median 0.98. Shorter in 41, 20% shorter in 21, longer in 12.
Fewer items than hunks: 8 (cram2 117 and 212, pytest 14568, pydantic 12640, aiohttp 11776,
rich 3861, httpx 3699, pip 13246). It can be told before reading: of 15 pull requests with
an edit in 3 or more places, 7 get fewer items. Of the other 55, 1 does.
## 6. Making it lie (adversarial.py, adv_cases.py, adversarial_output.txt)
35 small changes, each run before and after. Six false "keeps behaviour":
| Change | Said | Truth (run) |
|---|---|---|
| remove `import json`, read as `module.json` via importlib | keeps | AttributeError |
| add `from math import pow`; another file star-imports this one | keeps | prints 8.0, not 8 |
| rename parameter; a caller builds the keyword from two strings | keeps, "nobody passes it" | TypeError |
| rename local; a helper reads the caller's `f_locals` | keeps | KeyError |
| add a defaulted parameter; signature read indirectly | keeps | prints 2, not 1 |
| re-wrap a list in a file that prints its line number | keeps, "nothing reads line numbers" | 4, not 5 |
The last three need unusual code.
Handled well ("unknown" or "changes"): moved function lacking `math`; helper left behind;
new module with another `LIMIT`; `__name__`; module logger; swapped star imports; `eval` and
`locals()`; changed default; renamed dataclass field; removed registering import.
Weak spots:
- A small function moved to a module where it behaves differently is reported as "Remove
  `area` from a.py" plus new lines. That is the wrong account: it moved. I found no such
  case in the 70.
- A rename missed by a getattr string shows as "Use `self.handle_load` instead of
  `self.on_load`", with no warning that the old name is built from a string.
- A guard around a no-op is "changes behaviour".
So "0 of 130 harmful called harmless" mostly shows that the program rarely says "keeps"
(39 of 568). It is not evidence that "keeps" can be trusted.
## 7. Code, five worst places
383 tests pass; ruff reports only S101 in tests. New kinds are found without a list.
1. kinds/: `ActionInPlaces.parts` reads `self.places`, which it never declares; subclasses
   redeclare it, and `target`, `text`, `before`, `after`, with several types for one name.
2. `MovedNames.doubt` (moves.py, about 28 branches) and the other `doubt` methods are long
   condition chains; every new risk edits them.
3. The layout action judges `KEEPS` with no check at all (files.py `judge`).
4. summarise.py `record` builds the whole result in one 60-line method of string keys.
5. Report page: "places" means hunks in "66 changed lines in 24 places" and edit sites in
   "in 8 places", side by side. "Items" is explained only in passing.
## 8. "Show only actions that replace several places" (several.py)
| Rule | Actions | PRs of 70 | Lines | Hunks | Net items saved | Drawn, not right |
|---|---|---|---|---|---|---|
| removes 2+ hunks | 45 | 18 | 556 (5%) | 196 (26%) | 151 | 0 of 7 |
| 2+ places | 100 | 24 | 620 (6%) | 155 (20%) | 55 | 3 of 18 |
- With the first rule, the median helped pull request saves 13.5 lines and 8 hunks, 6 net.
- These are upper values, counted in the full sequence. Replayed alone, only 26 of the 45
  apply: 321 lines and 105 hunks. 10 pull requests save 3 or more hunks.
- Wrong rate: 0 of 7 is too few to say. Some are true only after another action
  (`ctx.app` instead of `ctx`).
- Three pull requests (cram2 117, pip 13246, basstler 13) hold most of the gain.
My view: too small to build as this program. It could be worth a small "same edit in N
places" grouping (rename, replaced name or literal, redirected import, repeated removal),
with no behaviour claim. It would help noticeably in about 1 pull request in 7.
## Claims that hold
- Both numbers, and that both bars are missed by the maker's rule.
- Protocol pushed first. The thrown-away run changed nothing.
- New text an action writes stands in its sentence (hidden.py; only f-strings and copies
  are flagged). Only 1 of 98 layout blocks touches other statements.
- No crash. Fewer items in 8 pull requests, more in 34. pip: 24 hunks to 12 items.
- The maker's verdicts on what happened: we agree on all 50 (I missed one order-only case).
## Claims that fall
- "7 wrong about behaviour or reason": an undercount by the maker's own rule.
- "Byte for byte" as something that works: true by construction.
- "130 harmful, none called harmless" as a sign that the judgements are safe.
- "Keep actions like the pip example": pip is one of the best of 70, not typical.
- That matching may explain the low share: it does not. It is new code and the form.
## Not checked
- The other 50 drawn actions, except by script for the import reason.
- The maker's 20 full reads; missed variable and parameter renames.
- The planted set (not re-run). Who read the earlier diffs.
- Cited papers, run times, determinism, the page in a browser, statement matching.
