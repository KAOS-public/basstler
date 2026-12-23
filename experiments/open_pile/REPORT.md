# The open pile: report

23 December 2026, corrected the same day after a judge studied the branch.

**Drop the command.** The rule set beforehand: drop it if a reader chooses the same group for fewer than
23 of 25 pull requests. It was 21. Do not act on [`pile.html`](pile.html): 11 of its 19 questions are
wrong, already answered or cannot be answered yet. Three pieces of advice stay, without a tool.

**The problem.** 116 pull requests were open that morning, 45 of them for more than two weeks. Of those
opened since 8 November, 56 % merged within a day; of those open after a week, 8 % merged in the next.

**The idea.** `basstler stack sort-open --page pile.html` sorts every open pull request into groups with one
action each, so that many questions become a few.

## Measured against the numbers committed first

| | Claim | Needed | Found | |
|---|---|---|---|---|
| H1, H1b | settled as a group; without those that only wait | 70 %; 50 % | 85 %; 69 % | met, but some groups are wrong |
| H1c | answers left | at most 15 | 19 | **refuted** |
| H2 | a reader who has not seen the answer agrees | 23 of 25 | 21, and 20 before two late corrections; **9 of 13** without "waits" | **refuted** |
| H2b | "already there" is never wrong | 0 wrong | closing was wrong for 5 of 5, though no work would be lost | **failed** |
| H3 | beats "older than 14 days: close" on the past | by 10 points | 83 % against 86 %, one and two weeks before the end | **no advantage** |
| H4 | a cause separates stuck from quick | factor 2 | met, but it is two projects | **no general law** |
| H5 | ten seconds | 40 words, and a reader | 19 words, no reader | half measured |

One reader answered all 25 of H2, not a fresh one for each as planned. In H3 the rules led only four weeks
before the end, where no merged case exists.

## What the command got wrong

- **#455, #496, #371 and #383 are work for a session, not "rebuild or drop".** When `main` changes one line
  beside a new class, the whole class counts as conflicting. #523 made every dataclass keyword-only, and
  that alone raised them from 0, 0, 7 and 2 % to 47, 95, 29 and 22 %. With mechanical edits only, the judge
  got 684 of 686 plan tests to pass on #455.
- **#313 and #328 wait for others.** Their base branches gather open pull requests; the rule took them for
  abandoned.
- **"Never merges" catches too much**: #624 says "Not to be merged before the owner says yes".
- **It does not read the plans.** They already answer #299, #235, #381 and #382; #396 cannot be decided yet.
- **"Lines freed" misleads.** Splitting frees none, and 24,321 of the 81,822 are #299's, which has the
  identical git tree to #495.

Eight questions are real today: #315, #409, #212, #349, #370, #486, #559, and the batch of five.

## What made the pile

Stuck means still open after 7 days; 233 pull requests, even and odd numbers apart.

| | Stuck | Of the others |
|---|---|---|
| Built on another open pull request | 26 of 29, 22 of 31 | 10 of 85, 8 of 88 |
| 1,500 lines or more | 16 of 30, 11 of 27 | 20 of 84, 19 of 92 |

- **Two projects are stuck.** The 60 built on another are 11 chains; one family of 42 (39 stuck) and one of
  7 (all stuck) make the difference. Outside them it is 2 of 11. It is also partly true by construction:
  what waits for something unfinished stays open.
- **Large ones get stuck about twice as often**, not three times as first reported: the script measured
  the size when `main` already held the work, so nearly every quick merge had size 0.
- **The change to the review limit is withdrawn.** 49 chains stand open, far above the limit, and it was
  passed on nearly every day since 10 November, so all new work would stop. Only 14 of the 49 are in a
  plan, and the change would reward building on open pull requests.

## The advice that stays

1. Follow the plan for #299: close it once #495 has landed.
2. Let sessions port #455, #496, #371 and #383 to today's `main`.
3. After a mechanical rewrite of the whole repository, run the same rewrite over the open branches.

## To recompute

`CLONE` is a bare clone with `main` and `refs/pull/*/head`; GitHub's answers are in `data/`.

- the problem: `measure_problem.py`, `compare_simple_rule.py`
- groups: `sort_recorded.py CLONE` (overwrites the warning on the page); before the late corrections:
  `data/pile_with_frozen_rules.json`
- H3: `measure_history.py CLONE even` and `odd`
- built on another: `measure_causes.py even` and `odd`; **the sizes it prints are the wrong ones**

No script here gives the corrected sizes, the chains, the effect of #523 or the 49; they were checked by
hand. The judge's 25 answers are not in the branch, and `ask_readers.py` never ran. The command leaves one
reference for each pull request, 119 in all with the base branches, under `refs/basstler/` in the clone.
