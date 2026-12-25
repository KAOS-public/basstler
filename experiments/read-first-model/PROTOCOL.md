# Can a language model that sees only the pull request say what to read first?

Written and pushed before the first question to the model. Later changes stand under *Deviations*.

## Question

`experiments/read-first` ranked the changed functions of merged pull requests by simple facts. The best of them, most
complex first, was about as good as chance. Here a language model sees a pull request as it was before its merge and
orders its functions. Do the functions that were repaired later stand early, and does the model say what is wrong?

## The three fixed numbers

1. Reading in the model's order until 30% of each pull request's changed lines are read finds at least 45% of the
   repaired functions, and the 95% interval lies above 30%.
2. That is at least 8 percentage points more than "most complex first" on the same truth, and the 95% interval of the
   difference lies above 0.
3. For at least 25% of the repaired functions the model's sentence names the mistake that was repaired later.

All met: worth trying in front of a real review. 1 or 2 missed: "read less" by an order is closed for this repository,
for simple facts and for a model that sees only the diff. If only an interval fails: "uncertain".

Reported beside 3, without a limit: of 60 sentences drawn at random about functions never repaired, how many
name something that a reader who checks the code calls a real mistake, still on main or not.

## Truth (stored before any question, commit `3e7f665ec`)

- Start: the 296 cases that both readers of `experiments/read-first` call wrong. A case is one repair, one function
  and the lines of one earlier pull request that the repair took away.
- *Only rewrote*: a pull request only rewrote a line when it took away, at the same time, up to three lines standing
  together that hold enough of the line's words. Words are the parts of names and texts in small letters (`NAME_ONLY` is
  two); Python's own words and the names of keyword arguments do not count. Enough is 55% in the function of the
  same name in the same file, 80% in a function of that name elsewhere or in another function of the file (there with
  at least 5 words), and all of at least 8 words anywhere else.
- When at least half of the words of a case's lines are so rewritten (docstrings count only when nothing else is there), the
  mistake is older. We go on with the earlier lines and the pull request git names for most of them, until one wrote
  something new. A mistake whose lines are older than the sample is left out.
- *Test*: the 40 cases of #523, which the judge read as carried over, and cases I read by hand
  (`results/hand_read.jsonl`): 14 drawn from those with a similar earlier line, then 24 more. The rule was tried in five
  versions against these cases, so they are no independent test. The result stands in `results/truth.json`.
- Result: 115 of 296 cases carried over; 32 are older than the sample, 1 fits no function. **210 repaired functions, written
  by 93 pull requests.** #523 wrote none of them.

## Which pull requests count

All 93, also the one with a single function (there every order gives 30%), without five drawn with a seed on which the wording
of the question is tuned (`results/tuning.json`). There is no older and newer half, since nothing else is tuned.

## The question to the model

- One fresh run of `claude --print` (model alias `opus`) for each pull request, without tools, settings or files (`ask.sh`,
  `reviewer_instructions.md`).
- It sees the title as the merge commit has it, the commit messages without the trailers about persons, the
  diff outside tests and without `uv.lock`, and the changed functions with their numbers of changed lines. Names of the project,
  its owner, persons and mailboxes are masked. It is not told that anything was repaired, nor why it is asked.
- The longest diff has about 311,000 letters and fits into one question. So no diff is cut and no rule to merge parts is needed.
- Two runs. The first shows files and functions as the diff does, the second shuffles both with a seed. The numbers
  given to the functions follow the order shown.
- Functions an answer leaves out come last, in the order listed. Of a function named twice the first place counts. An answer
  without a readable line is asked again once.

## Measure

As in `experiments/read-first`: a function read in part counts in part; the interval is from 10,000 draws of whole
pull requests. **The model's number is the average of its two runs**, for each pull request. "Most complex first" and chance are
counted by the script of `experiments/read-first` on the same truth.

*Number 3*: every repaired function has two sentences, one a run. Two fresh readers (same model, no tools) see the repair
and both sentences. A sentence counts when both readers say it names the repaired mistake. The number is the share over
all these sentences, empty ones included as no.

*The 60 sentences*: drawn with a seed from all sentences that are not empty, about functions that stand neither in
this truth nor in the one of `experiments/read-first`. A fresh reader with tools only to read checks them in the code at the
merge and on main (`d7421c455`).

*Position*: the correlation of the order given with the order shown, and of the two runs with each other.

## Controls, before the real measurement

1. A made-up pull request with one obvious mistake in its last function (`control/made_up_pull_request.md`): the
   order must put that function first.
2. The real answers with the repaired functions drawn at random within each pull request, in proportion to
   lines: every order must fall to 30%.

## Questions planned

5 for tuning, 1 control, 176 for the 88 pull requests, about 14 to compare sentences, 10 to check sentences: about 206.

## Deviations

- Before the first question: the limit of 500 lines of scripts is counted without blank lines and docstrings, as
  `experiments/read-first` did; this project asks for a docstring on every field.
- Before the first question: my first prompts carried an older file name and could not be deleted (the command was
  refused); they stayed on my machine, were never asked and are not stored here.
- After the five tuning pull requests: the wording was not changed. The model left about 71% of the sentences empty there, and gave
  every function a place.
- After the answers: the scripts have 637 lines without blank lines and docstrings, and 117 lines of tests. That is over
  the limit of 500.
- After the measurement, not planned: the repaired functions were split by the pull request that first repaired them: one that
  lands several fixes at once (its title begins with "Land "), or another one (`score.py sources`,
  `results/sources.json`). I had seen such titles while reading sentences, but no number. It decides nothing.
- After the measurement, not planned: of the sentences the two readers judged, I read 14 of their "yes" and 6 of their "no"
  again (`results/matches_read.jsonl`): one "yes" is loose, the others hold.
- After the measurement: for the sentences the checking reader calls "still on main" I ran the code of main where that was
  easy (`test_still_on_main.py`). One of them is wrong. The count in `results/measure.json` stays as the reader gave it.
- 206 questions were asked: 1 control, 5 for tuning, 176, 14 to compare and 10 to check sentences. None was asked twice.
