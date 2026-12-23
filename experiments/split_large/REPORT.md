# Splitting pull request 486 into parts one can read

## The problem

Draft pull request 486 changes about 8,000 lines in 166 files. Nobody reads that in one sitting, so it
does not land, and other people keep pushing to it.

## The idea

Cut it into an ordered row of **parts**. A part is one commit that could be a pull request of its own: it stands on
the parts before it and passes its checks without the ones after it (part 9 is the one exception, see H2). A small file, the **description**
(`capability.toml`), says what goes into which part. A script rebuilds the whole row from any state of 486 and any
`main`, and lists what no longer fits.

## How to try it

Open `parts.html`. It says where to start, which four parts carry a decision, and where to stop. One question runs through the whole change: what may the tool safely tell you not to read?

## The result

| Promised before cutting | Measured | |
|---|---|---|
| H1: 90 % of the parts have at most 400 changed lines without test data, none over 600 | 28 of 30 (93 %), largest 518 | held |
| H2: every part passes its checks | 29 of 30. Part 9 breaks a rule of the repository in one line, which is 486's own and breaks it there too | **refuted by the letter** |
| H3: the last part equals `main` with 486 merged | the same tree hash | held |
| H4: one commit of 486 later, a rule still names 90 % of the lines | 91.7 %; after ten commits 90.5 % | held |
| H4b: the same after ten commits, for the lines named one by one | 97 % without the import lines, which no rule names; 80 % with them (82 % before any commit) | held only without imports |
| H4c: after ten commits, 80 % of the parts pass without a repair | **2 of 29** | **refuted** |
| H5: readers of one part find as many planted faults as readers of the whole | 4 and 3 of 4, one of each only a guess; the whole: 4 and 4, all sure | **refuted** |
| H6: the page's first screen has at most 40 words | 40 | held |
| H7: at most 2 % temporary code, lines that a later part removes again | 41 lines (0.5 %) | held |
| H8: the parts with a decision hold at most half the lines | 16 % | held, but I chose which parts those are |

**H2.** I had written that a red part which moving lines cannot repair refutes the whole idea. This is such a part. The code had to stay
486's own, so I left the line; one changed line repairs it. No part fails because of the cut.

**H5.** I had written that this refutes the idea too. An agent does not read a part better than the whole. It says nothing
about a person, who would have to read 8,000 lines: no person took part.

**A fault nobody planted.** All four readers named it, and it is real: 486 can say "you need not read this" about a change of
behaviour. See *Before part 16 lands*. A judge found a second one, see *Before part 18 lands*.

**H4c.** 94 of 8,693 lines had no place, and the script named each of them. Among them was one change that
nearly all other code relies on. The script puts lines without a place last, so every part before failed for that one reason.
Moving them took 16 new and 6 removed lines in the description. After that, 622 (a piece of 486) landed, `main`
moved and 486 got a new head: every line had a place, and 28 of 29 parts passed without a repair.
That was an easy test: 486's own new commits only changed the order of imports and blank lines. In the ten earlier commits about one changed
line in six (94 of 581) had found no place.
So whoever uses the script has to run it after each push and repair what it lists. An unrepaired row is not to be trusted.

## What the cut costs

- 82 changed lines to read beside the 7,326.
- 13 minutes of tests over the whole row, against 5 once.
- A description of 953 lines, written by hand.
- About 2,800 lines of Python for the script, the measuring and the page, and 380 of tests.
- All of it was tried on one pull request only.

## What it does not do

- It does not make reading short: at least 4 hours for parts 1 to 19, an hour and a half of that for the four decisions. This is an
  estimate from line counts, for one reading without checking anything.
- It does not free you from the common question: nine parts let more files go unread (2,707 lines).
- It does not judge the code, which is 486's, unchanged, nor say which cut is good.

## What I recommend: keep the page as a reading list, land none of this

1. Do not land the script or the description, and do not open this row beside the authors' own pull requests. The script is large for one use, and H5 speaks
   against reading in parts.
2. If you agree, offer the authors of 486 the page as a reading list.
3. Ask them to move the code of parts 20 to 29 (2,360 lines, a third) into the pull requests that use it. Nothing in 486 does, and this needs no script.
4. Settle first what is wrong today: the pending review (before part 5), the names that change meaning (part 16) and the
   type check (part 18), all described below.

Splitting further by package, as the authors do now, is nearly used up: without test data, 6,573 of 486's 7,326 lines are in the one package `review-triage`.

---

*The two minutes end here. The rest is for whoever goes on.*

## What each decision is

- **Part 5: does a comment count as having reviewed everything before it?** 486 says yes. The triage starts at your last submitted review, a plain comment too: with one comment review at the newest commit it listed 0 of 6 files.
  The same start is the default of `mark-viewed`, and so of the hook that runs it at the end of a turn (`stop_hook.py`).
- **Part 7: may a file that only a merge of the base branch changed go unread?**
- **Part 16: may the two modules go unread when a definition moves between them?** Today also when a name in it changes its meaning, see below.
- **Part 18: may a caller go unread that now names a new subclass?** Today also when it asks `isinstance`, see below.

Parts 7 to 9, 12 to 14 and 16 to 18 all let more files go unread. The question of the whole change is the same each time: is that safe?

## The key `RestReview.commit` (part 2)

GitHub's public description of its interface lists `commit_id` as always present and sometimes null, so requiring the key and accepting null is right.
basstler saves no review: it reads each one fresh from GitHub, so nothing older can lack the key. Only recorded test data had to gain it.

**A problem right beside it.** The same page says `submitted_at` is *not* always there: a pending review, one that is started and not yet submitted, comes without
it. `RestReview` requires that key too, and refuses such a review (tried: null is accepted, a missing key is not). That is so on `main` already. But part 5 makes
the plain command read all your reviews, so your own unfinished review would stop it. The test data hides this, because its pending review has the key with null.
I did not try it against GitHub itself. The repair is one default value.

## Before part 16 lands: a moved definition can change its meaning unseen

486 compares the text of a moved definition, not what its names stand for in the new module. In each case below `PullRequestTriager().triage(changes=...)`, run on 486 at 86c9fb113, calls every file
mechanical and leaves none to read:

| The function that moves, unchanged | Old module | New module | |
|---|---|---|---|
| `return count < LIMIT` | `LIMIT = 3` | `LIMIT = 5` | real |
| `return state is Status.DONE` | `Status` from `package.a` | `Status` from `package.b` | real |
| `return count < LIMIT` | `LIMIT = 3` | no `LIMIT` at all, so the call fails | real |
| `from . import settings` inside it | package `small` | package `large` | real |

The cause: `imports_only_moved_names` looks only at names the new module *newly* imports, and `arrival_changes` compares texts. All four are still there in 487, 488, 495, 299, 301 and 306. Neither 486's description and
comments nor basstler's plans call it a known limit; the plans' rule, that only a proven change is mechanical, speaks against it.

Two smaller remarks of the readers:

- **Relative imports under `src/`: real, but harmless, and solved from 487 on.** When a class moves, `from .old import Task` becoming `from .new import Task` is mechanical in `package/`, yet needs review in `src/package/`. It costs reading and hides nothing.
- **`other_version` unused in `spans`: not real in 486.** It is a flaw of my part 16, see *The four readers*.

Failing tests for the four cases, in the style of 486's own, are on the branch `experiment/moved-name-meaning`.

## Before part 18 lands: a type check can change its answer unseen

When a new subclass `NamedBranch` takes a property over from `Branch`, 486 accepts the subclass wherever a caller names it. A caller that changes `isinstance(value, Branch)` to `isinstance(value, NamedBranch)` is called mechanical,
although a plain `Branch` now gets the answer no. Real at 86c9fb113; the failing test is on the same branch.

## The two cuts

| | by capability (built) | by layer (only written down) |
|---|---|---|
| Idea | each new proof with all it needs, the soonest useful first | first what all code needs, then its users |
| Parts, and how many are at most 400 lines | 30, 28 | 17, 8 |
| Largest part | 518 | 730 |
| Lines before the first decision | 1,143 | 488 |
| Temporary code | 41 lines | 8 lines |
| When the command first changes | part 4 | the last part |
| Code nothing uses yet | together at the end | spread over the row |

By layer reaches a decision sooner and needs less temporary code. By capability wins because each part shows what it is for, and because one may stop after part 19.

## What each group of parts frees

Parts 1 and 2 are pull requests 635 and 636. After part 9 a planned judgment for generated files can start. Part 24 frees pull request 487 and a planned catalogue of definitions,
part 27 frees 492, part 28 frees 495 and part 29 frees 488.

## Remarks on 486's code, not repaired

- Broken but unused: `CommitModules.class_headers` builds `ClassHeader` from positions, which it refuses; `DefinitionIndex.file_definitions`
  reads a dictionary nothing fills.
- Never used: `RenameDetection.file_candidates`, `RenameMap.identifier_renamed`, `PythonSource.referenced_names`, `PythonSource.annotated_parameters`, `CommitModules.files_subclassing`,
  `AttemptedGraphQLRequest.from_response`, `PullRequestTriager.sampling`, and the test helpers `FlakyWriter`, `flaky_listing_of` and
  `DefinitionMoveSameModulePathSample`.
- Until part 27 only tests use the enumeration that part 1 copies from krrood (360 lines, with a metaclass and its own `__new__`, `__eq__` and `__hash__`).
- `test_script.py` holds a class and no test. `test_the_split_refuses_conflicting_starts` passes only because the command it calls does not exist.
  `test_the_module_documentation_rule_skips_nothing_else` runs with the rule off.
- `BindingRename` documents two methods of `Rename` that do not exist.
- Line 271 of `test_comparison.py` breaks the repository's rule on reading text. `PythonSource.parses` catches an exception, which the rules forbid.

## How it was measured

- Written first: `HYPOTHESIS.md` (commit 025096e23), then the description at 486's state f64433fb5 (commit 881183fb3), before the script saw any later state.
- Final row, the commits after this report on the branch: `main` at 14d07201b, 486 at 86c9fb113, 635 at 3d5e9dc07, 636 at 841328102.
  `main` has moved once more since, to 1fe7a39d6; there the description still places every line, but that row was not checked.
- `python experiments/split_large/measure.py report` recomputes every number above from the files in `data/`, except those about the readers and the fault they named. The sizes and fits in `data/` come from its commands `parts` and `heads`, the checks from
  `check_row.py`. `split.py build` writes the row and `split.py fit` lists what no longer fits; the head of each file shows how to call it.
- Checks per part: `ruff check`, `ruff format --check`, `basstler code-rules check` on its changed files, and the tests of every package it changes. The first runs had one more failure, in the
  notes package: that test reads a variable of the session it is started from, and fails on plain `main` in the same way. Those checks were repeated without the variable; both runs are in `data/`.
- One script run was cut short by my own mistake and repeated for that part.
- To check the end: `git diff <main with 486 merged> <last part> -- . ':!experiments'` is empty.

## The four readers (H5)

Four faults were planted in the class `DefinitionMoveComparison`. Four fresh readers, all agents, got one of two texts without test data: part 16 alone (516 lines) or the whole
of 486 (8,611 lines).

| Text | Found of 4 | Of these only a guess |
|---|---|---|
| part 16 alone | 4 | 1 |
| part 16 alone | 3 | 1 |
| the whole | 4 | 0 |
| the whole | 4 | 0 |

The missed fault is in `imports_only_moved_names`. The readers of the whole also saw two things the part hides: nothing uses `referenced_names`, and relative imports are resolved from the
repository's root. Two readers per text are few, and none was a person.

The part also raised one false alarm. Its `spans` takes `other_version` and promises section headers, but the code for both comes with part 17. The cut should have moved the promise there too. I left it, because
part 16 is what was read.

The faults are in `data/planted-faults.md` and the counts in `data/readers.json`. The checksum of the faults, published before anyone read, was
`a7b326636ac44337ac8747c135e8a3dcdfcf7c354a1c35a7db7b1ff33d7d5513`.

## Corrected after a judge read this

Part 18 is now a decision, and part 1 a look instead of nothing to judge. `test_a_rename_declared_by_argument_is_applied` moved from the leftovers to part 8, since it is the only test of a rename given as an argument; the row was built again and parts 8 to 30 were checked again; parts 1 to 7 did not change.
One flaw of the cut stays: the help text of `--from-merge-base` speaks of your last review in part 4, which is true from part 5 on.

## Why `ruff check .` is red on this branch

It reports `assert` in this experiment's own tests (rule S101, 16 places), because the repository allows it only in the test folders of its packages. I made no exception: this branch never lands.
The parts themselves are not affected.
