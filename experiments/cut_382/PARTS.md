# Pull request 382, cut into parts

What is in #382 ("Port the goal-paths experiment onto main", head `74c7da04b`), compared
with main at `91e7c74b5` on 25 December 2026. This is a list; no part is built.

## In short

- **Build one part, smaller than it is in #382: print the ordered path to a plan item.**
- **Drop the other fourteen**, unless one of the two questions below brings one back.
- Three more pieces need no part, because main or another open pull request has them. A last
  leftover has no use alone.

| To read | Without tests | With tests |
| --- | ---: | ---: |
| #382 as it is | 4525 added | 9310 added, 291 removed |
| Every part below, as in #382 | 3956 | 8201 |
| Only what is advised (estimate) | about 200 | about 400 |

### Two questions for the owner

1. Does the scheduled job in another repository that prints a saved goal as an issue still
   run, and does somebody read it? If yes, part 1 also needs a JSON output (about 60 lines
   more, estimate), and the job can name the items itself. No saved goal is needed for it.
2. #376 to #381 are stacked on the experiment's branch and extend saved goals and the goal
   page. Dropping parts 2 and 4 means those six can be closed too. Is that wanted?

## How the lines were counted

Each added line was given to a part by the experiment commit that wrote it (`git blame`),
and the lines of merge commits by hand. Removed lines go with the lines that replaced them.
The parts add up to exactly 9310 added and 291 removed. "Without tests" leaves out `tests/`
folders and `test_support/`, and counts skills, hooks and page templates.

"Conflicts" is the number of a part's files that conflict when main is merged into #382.
33 files conflict in all, and several parts share one. The count understates the work: main
has since made its methods and dataclasses take their arguments by name only, so carried
code changes also in files that do not conflict.

## The parts

The numbers are those in #382. No plan on the notes branch uses any of the new fields of
parts 5 to 9.

| | Part | Without tests | Tests | Conflicts | Needs | Advice |
| ---: | --- | ---: | ---: | ---: | --- | --- |
| 1 | Ordered path to a plan item | 474 | 908 | 2 | nothing | **build smaller** |
| 2 | Saved goal | 335 | 153 | 3 | 1 | drop |
| 3 | Whose move each step is | 275 | 216 | 4 | 1, 14 | drop |
| 4 | Goal page on the plan site | 437 | 432 | 5 | 2, 3 | drop |
| 5 | Step the owner performs | 303 | 449 | 8 | 3 for its place in a path | drop |
| 6 | Verdict buttons and skill | 287 | 360 | 9 | 5 | drop |
| 7 | "Start only after it merged" | 118 | 279 | 8 | nothing | drop |
| 8 | "Start only after its last push" | 333 | 409 | 9 | 2, 7 | drop |
| 9 | Command that proves a step done | 319 | 426 | 4 | 2, 5 | drop |
| 10 | `/plan-goal` skill | 120 | 0 | 1 | 2 | drop |
| 11 | Goals at session start | 103 | 124 | 4 | 2, 3 | drop |
| 12 | Session kept open until plans are saved | 599 | 374 | 7 | nothing | drop |
| 13 | Goals keep the items they name | 79 | 113 | 5 | 2 | drop |
| 14 | Next action moved to the plan package | 158 | 2 | 3 | nothing | drop |
| 15 | Text typed after a skill's ids is kept | 16 | 0 | 3 | nothing | drop |

Parts 1, 7, 12, 14 and 15 can go straight from main. The rest must stack, because each
reads or shows what the part it needs defines: a page of goals needs goals.

Parts 1, 2, 4, 5, 8, 9 and 12 are over 300 lines without tests as they are in #382. Part 1
gets well under by using what main now has. Part 12 could be two: the command that says what
is not saved, then the turn-end step that acts on it. The others would need a smaller
feature, not a better cut.

### 1. Ordered path to a plan item: build smaller, and first

- **New:** name an item, also one deep in several plans, and get every unfinished step before
  it, in order, each with what it waits for.
- **On main: part.** `plan/dependencies.py` follows a dependency across plans and other
  repositories' notes (`a0df2b512`). The ranking (`3fb995024`) says what is best to do next
  overall. Nothing says what leads to one chosen item.
- **Smaller how:** no goal file, no JSON, no "whose move", no new plan fields. The command
  takes `<plan>/<item>`. About 200 lines without tests is an estimate.
- **Tried:** a throwaway script of about 20 lines on main's classes, without GitHub states,
  printed the path to `invariants/invariant-evidence`: 32 steps over 9 plans, all resolved.
- **Who uses it on day one:** the owner and any session asked "what is left before X?". Of 463
  items on the notes branch, 140 have a path of more than 5 steps, and 186 paths cross plans.

### 2. Saved goal: drop

- **New:** give a set of items a name and a title, and ask for its path by that name.
- **On main: none.**
- **Who uses it on day one:** perhaps one scheduled job in another repository (question 1).
  Of the two goals saved here, one names an item that no longer exists, and neither was
  edited since November.
- **Why:** part 1 takes the items on the command line.

### 3. Whose move each step is: drop

- **New:** a path says "you: merge #12" or gives the session's command, step by step.
- **On main: part.** The ranking already tells apart fixing checks, answering threads,
  reviewing a draft and merging (`recommender/work_task.py`).
- **Who uses it on day one:** readers of part 1, who can see the state of each step anyway.
- **Why:** a second set of rules for the same question, which can disagree with the first.

### 4. Goal page: drop

- **New:** a page per saved goal on the plan site, linked from the index.
- **On main: none.**
- **Who uses it on day one:** nobody known; the goals saved here are out of date.
- **Why:** 437 lines for a page without a current goal. A goal file that does not parse also
  stops the whole site from building. See question 2.

### 5. Step the owner performs: drop

- **New:** mark an item as the owner's to do, with its commands. It gets no "Start now".
- **On main: none.** Blockers written as text do this today.
- **Who uses it on day one:** nobody; about four blockers wait on the owner's decision and
  could be rewritten this way.
- **Why:** the text of the blocker already says it. Worth knowing: from reading the code, main offers
  "Start now" on a not-started verdict item, though a verdict is the owner's. No item is
  marked as a verdict today. If one is, that is a small fix of its own.

### 6. Verdict buttons and `/plan-experiment-verdict`: drop

- **New:** accept, continue or drop an experiment from its page, with a request typed in.
- **On main: part.** Items can be marked as experiments and verdicts (#423).
- **Who uses it on day one:** at most one plan; one item is marked as an experiment.
- **Why:** one message to a session does the same.

### 7. "Start only after it merged": drop

- **New:** an item can wait for a merge. Main lets it start once the pull request is out of
  draft.
- **On main: none.**
- **Who uses it on day one:** nobody. The two items whose text asked for it waited for #418
  and #422, which merged on 11 and 12 December.
- **Why:** no case is left. It is the easiest to bring back: 93 of its 118 lines need no
  path or page.

### 8. "Start only after its last push": drop

- **New:** an item can wait until a session records that it will not push again.
- **On main: none.**
- **Who uses it on day one:** nobody; the work it was written for landed in November.
- **Why:** the longest rule in the plan format, for a case that passed.

### 9. Command that proves a step done: drop

- **New:** a plan item names a basstler command, and the item is set to done when it passes.
- **On main: none.** Items whose pull request merged are already set to done.
- **Who uses it on day one:** nobody.
- **Why:** it helps only items without a pull request. Nothing checks that the named command
  exists.

### 10. `/plan-goal` skill: drop

- **New:** ask for an outcome in words; a session picks the items and saves the goal.
- **On main: none.** `/plan-create` and `/add-plan-item` turn words into items.
- **Who uses it on day one:** nobody without part 2.
- **Why:** a session can run part 1's command without a skill.

### 11. Goals at session start: drop

- **New:** the start summary shows one line per saved goal.
- **On main: none.**
- **Who uses it on day one:** nobody; no saved goal is current.
- **Why:** it makes every session start slower, and #224 already asks for a faster one.

### 12. Session kept open until plans are saved: drop

- **New:** a session that pushed or decided something cannot stop until the plans say so.
- **On main: part.** Session rules ask for it (`plugin/hooks/session-rules.md`); nothing
  enforces it.
- **Who uses it on day one:** every session, wanted or not.
- **Why:** 53 of 104 open pull requests belong to no plan item, so it would stop about half
  of such sessions once each, only to be told that no plan is meant.

### 13. Goals keep the items they name: drop

- **New:** a plan save that removes an item is refused while a goal names it.
- **On main: part.** Done for items that other plans name (#244). About 30 of the 79 lines
  are about goals.
- **Who uses it on day one:** nobody without part 2.

### 14. Next action moved to the plan package: drop

- **New:** nothing. It moves code so that a command can print what the site shows.
- **On main: none;** the code is still in the plan site's `cards.py`, changed since.
- **Who uses it on day one:** nobody without part 3.

### 15. Text typed after a skill's ids is kept: drop

- **New:** words after `/plan-item-resolve <plan> <item>` are saved in the item's notes first.
- **On main: none.**
- **Who uses it on day one:** nobody; it served the text box of part 6.

## Needs no part

| In #382 | Without tests | Tests | Where it is |
| --- | ---: | ---: | --- |
| Items of another repository's plans | 336 | 383 | main, whole (`a0df2b512`) |
| Reading CI from workflow runs | 84 | 120 | #383, an open draft that conflicts with main |
| Recording the owner's answers after a tool call | 107 | 37 | #464 to #473, open, build that hook |
| Shortened plan format text, and one class moved within its file | 42 | 0 | nowhere; no use alone |

The conflict notice on the plan page, also from the experiment, is on main (#264). Whether
#383 is wanted is a decision of its own; it needs nothing from #382.

## What is lost when #382 is closed

If only part 1 is built, nothing carries these any more:

- Named goals, their page, their skill and their line at session start.
- The plan fields `performed_by`, `commands`, `decision`, `done_when`, `depends_on_merged`,
  `depends_on_pushes_done` and `pushes_done_at`.
- `basstler goal` with `set`, `path`, `next`, `summary`, `check`, `mark-done` and
  `pushes-done`. Part 1 replaces `path` only.
- The check that a session saved its plans before it stops, and its record of what it did.
- The verdict buttons and `/plan-experiment-verdict`.
- The notice on a goal page that a pull request changed since the page was built.

Before closing it, or deleting its branch:

- **Keep the branch `experiment/goal-paths`** until it is checked that neither the plan site
  nor the job in another repository still installs basstler from it. The notes say the site
  did while the experiment ran. Neither was checked here.
- **Plan items waiting for a dropped part** need a decision:
  `plan-model-unification/goal-is-a-dependency-target` (part 2),
  `plan-model-unification/measure-is-a-done-check` (part 9), and the remaining items of
  `goal-paths-split`.
- The experiment itself is #235, still open, and tracking issue #231.

## Not checked

- No test was run, on #382 or on the merge. The merge was tried only to count conflicts.
- The sizes of what is advised are estimates.
- What the open pull requests #376 to #381, #383 and #464 to #473 do was read only as far as
  needed to place them here.
