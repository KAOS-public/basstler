# How much of a pull request is provably harmless? Protocol

Written and pushed before any line was counted as harmless. Seen before writing: the
code and documentation of the existing prover, the papers below, and the number of
changed lines of each drawn pull request (needed for the size exclusion). Nothing in a
drawn diff had been read. Changes made later are listed under *Deviations* in
`README.md`, never edited in here.

## Question and stop rule

How many of a pull request's changed Python lines could a reviewer skip because the
program provably behaves the same with and without them?

**Stop rule, fixed by the people who asked for the experiment.** If, in the median pull
request, a perfect prover would remove less than a fifth (20%) of the changed Python
lines, comments and docstrings not counted as removed, the direction stops. The same
number with comments and docstrings counted as removed is reported too, but the first
one decides.

## Sample

50 merged pull requests that change Python, drawn by `draw.py` with seed `20261223`.

- Window: landed on the default branch from 2024-12-15 to 2026-12-15 (UTC).
- 10 from `KAOS-public/basstler`, 10 from `cram2/cognitive_robot_abstract_machine`, and 2
  from each of 15 independent projects: black, flask, httpx, pytest, mypy, pydantic,
  aiohttp, scrapy, celery, poetry, rich, sqlfluff, scikit-learn, pandas, ansible.
- A pull request is found from the message GitHub writes on the default branch
  (`Merge pull request #N`, or a squashed title ending in `(#N)`). Its change is the
  difference between the landed commit and its first parent: what really landed. This
  replaces fetching each pull ref, and gives the same lines for a merge without conflict.
  Pull requests landed by rebase carry no such message and cannot be drawn.
- Each project's candidates are put in a random order and walked until its quota is full.
  A candidate is passed over for the first of these reasons that applies: opened by a bot
  (author name), changes no Python line, changes more than 1500 Python lines.
- GitHub's API is closed to this session for every repository but basstler, so everything
  is read with anonymous git. No source was unreadable. Had one been, the next of pip,
  requests and networkx would have replaced it.

Passed over in the walk (`data/draw.json` names each):

| Project | Bot | No Python | Over 1500 lines |
|---|---|---|---|
| basstler | 0 | 1 | 3 |
| cognitive_robot_abstract_machine | 0 | 2 | 7 |
| 15 independent projects | 9 | 22 | 0 |

The size limit removes 7 of the 19 candidates met in the second project, so nothing here
speaks about very large pull requests.

## Unit

A changed line is a line git's diff adds or removes, with renamed files detected
(`--find-renames`), in a `.py` or `.pyi` file. A modified line is two: one removed, one
added. Lines of other files are one separate number. Tests (a file in a `test`, `tests`,
`testing`, `test_support` or `test-data` directory, or named `test_*`, `*_test` or
`conftest`) and source are reported apart and together.

A program sorts each changed line into one of four:

- **blank**;
- **comment**: holds only a comment;
- **docstring**: lies inside a docstring;
- **code**: everything else.

## Harmless

A set of changed lines is harmless when making only those changes to the version before
gives a program that behaves the same, under the assumption named for its kind. "Behaves
the same" covers results, raised errors, output and side effects; it leaves out speed,
line numbers and the text of the source itself.

An added or removed function, class, method, field, parameter, test or statement that
does something is **not** harmless, even when nothing uses it yet: it is what the
pull request is for. The exceptions are a definition moved from elsewhere in the same
pull request, and removed code that provably could not run or be reached.

| Kind | What it covers | Assumption it needs |
|---|---|---|
| `formatting` | layout, quotes, trailing commas, brackets, blank lines | nothing reads the source text or line numbers |
| `comments` | a code line where only the trailing comment changed | no tool reads the comment (`type: ignore`, `noqa`) at run time |
| `imports` | added, removed, reordered or respelled imports | importing the module has no side effect, does not fail and makes no cycle; nobody imports the name from here |
| `moves` | a definition or statement moved, its text unchanged | every name in it means the same in the new place; nobody outside uses the old place |
| `renames` | a name replaced at every use | no caller outside the repository, no lookup of the name as text |
| `keyword_arguments` | an argument passed by name instead of by position, or the reverse | the called function is the one it seems to be |
| `annotations` | type hints added, removed or changed | nothing reads them at run time; never assumed for dataclasses, pydantic models and the like |
| `rewrites` | different code computing the same thing: extracted or inlined code, a comprehension for a loop | the values have the types they seem to have |
| `other` | anything else, such as removed code that cannot be reached | stated in the reason |

**Comments and docstrings** are never counted as harmless in the first number. Whether a
changed one is still true is a question somebody has to answer. They have their own
column, and the second number adds them.

**Blank lines** are harmless by the definition, so the first number counts them as
removed. This favours the idea, since hiding a blank line saves a reader almost nothing.
The first number is therefore also reported with blank lines left out of both sides of the
fraction. If the two fall on different sides of 20%, the result says so.

## Three numbers for each pull request

**a) Free today.** Lines hidden by `git diff -w`, plus every changed line of a file whose
syntax tree (Python's `ast`, docstrings included) is the same before and after.

**b) The existing prover.** `basstler review-triage` of this checkout, its code
unchanged, with its default settings.

- File level: every changed line of a file it calls mechanical.
- Line level: `MechanicalTree`, the part behind its `split-mechanical` command, builds a
  middle version of each file holding only the changes it proves. A changed line is proven
  when it is no longer in the difference between the middle version and the version after.

**c) The ceiling.** Readers mark every harmless code line. A perfect prover removes those
lines and the blank ones.

The gap between b and c is reported by kind, over code lines.

## Readers

- Each reader is a fresh sonnet agent at medium effort, given several pull requests. At
  most two run at a time.
- A reader's folder holds, for each pull request, the numbered diff with each changed
  line sorted as above, and the changed Python files before and after. The prover's
  answer and other readers' marks are not in the folder, and the reader is told to stay
  in it.
- A reader marks only code lines. For each mark: the lines, the kind, the reason. The
  instructions are the definitions above. When in doubt, a line stays unmarked.
- 16 pull requests, drawn with the same seed (4, 4 and 8 from the three groups), get two
  readers. For these the ceiling is the mean of the two; the numbers with only lines both
  marked and with lines either marked are reported too.
- Agreement: share of code lines on which both agree, Cohen's kappa over code lines, and
  the difference between the two shares of each pull request.

## Can the proof be trusted?

1. **Planted edits.** Functions are taken from Python files of the drawn pull requests at
   their landed commit. For each function a probe (calls with fixed arguments) is written.
   At least 100 edits that look harmless but change behaviour are planted: swapped
   defaults, reordered imports with a side effect, renames that collide or miss a use,
   moved definitions whose names then mean something else, strings changed inside a
   formatting change, and others if useful. An edit counts only when the probe's output
   before and after differs. Where the drawn code does not have the needed situation, such
   as an import with a side effect, a small helper is added to both versions, and the edit
   is recorded as such.
2. The prover judges each edit as a pull request on the real tree of the project. An edit
   it calls mechanical is a miss. **Target: zero.** Each miss is listed.
3. **The rival.** The same number of harmless edits is made on the same functions, with
   equal probe output. A fresh sonnet reader judges all of them in random order, not told
   how many are harmful. A second fresh reader does the same with the prover's answer
   beside each edit. Compared: harmful edits called harmless, harmless ones called harmful.
4. **The marks.** At least 30 marks, drawn at random with the same seed over all kinds,
   are checked by running the project's tests or comparing behaviour directly with only
   that mark applied. A mark that cannot be checked this way is listed with the reason.

## Statistics

Every pull request counts once. Reported: median, quartiles and range, and a 95% interval
for the median from 10 000 bootstrap draws within the three groups. The sample gives three
chosen groups fixed weights, so the interval speaks about this mix, not about all Python
projects.

## Earlier work

Opened and read in part: the passages used here, not the whole text, unless noted.

- D. Kawrykow and M. Robillard, *Non-Essential Changes in Version Histories*, ICSE 2011
  (<https://www.cs.mcgill.ca/~martin/papers/icse2011.pdf>). In seven Java systems 2.6% to
  15.5% of method updates were wholly non-essential, and 9.6% of modified code lines
  (2.8% to 22.9% by system) were updated only by non-essential differences, 86% of them
  caused by renames. They leave whitespace out from the start and do not count moves or
  imports, so our ceiling is defined more widely.
- N. Tsantalis, A. Ketkar and D. Dig, *RefactoringMiner 2.0*, TSE 2020
  (<https://users.encs.concordia.ca/~nikolaos/publications/TSE_2020.pdf>), abstract and
  introduction: 99.6% precision and 94% recall for Java. It detects refactorings; it does
  not prove that behaviour stays.
- S. Wang and others, *ActRef*, 2025 (<https://arxiv.org/abs/2505.06553>), abstract only:
  Python, 0.80 precision and 0.92 recall, compared with PyRef, the Python tool modelled on
  RefactoringMiner. PyRef's own paper could not be downloaded here.
- J.-R. Falleri and others, *Fine-grained and Accurate Source Code Differencing* (GumTree),
  ASE 2014 (<https://hal.science/hal-01054552>), first pages only: a syntax-tree diff that
  finds moved and updated nodes.
- Difftastic manual, introduction (<https://difftastic.wilfred.me.uk/introduction.html>):
  a syntax-aware diff that hides layout changes.
