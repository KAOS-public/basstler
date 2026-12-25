# Do the agent's own "the request leaves this open" lines lead to its mistakes?

A count on saved runs. No new model run, no helper, no cost.

## Question

At the end of a step an agent often writes that the request leaves a point open, and what it chose. In the trial
of `rules-file/`, all four mistakes of the plain runs had such a line. If that holds elsewhere, a person or a second
look could read only these lines, instead of the whole change, and compare them with all earlier requests.

## Plan (written before any line of the counted runs was collected)

**Runs.** The plain runs of the two earlier experiments, whose closing messages are all saved:

| Experiment | Runs | Requests a run | Closing messages |
| --- | --- | --- | --- |
| `one-sentence`, arm A, both rounds | 12 | 20 | 240 |
| `many-changes`, arm A | 9 | 21 | 189 |

The four mistakes of `rules-file/` gave the idea, so they are reported apart and never added to the count.

**An open-point line.** `collect.py` splits the closing message, the last text of a step, into paragraphs, headings and
bullets. A line is a bullet under a heading or paragraph that says the request is silent or that a choice was made, or
any other block that says so itself. The phrases were written from the 40 closing messages of two `one-sentence` runs
of arm P, which are not counted. The program is not changed after this plan is pushed.

**Order of work**, each step pushed before the next begins:

1. Collect the lines. The list is then fixed.
2. Mark every line against the requests of its program up to that step, without opening any record of a mistake.
   Lines are ordered by program and step, and a run is shown only by a code.
   - `answer`: `earlier` (an earlier request answers the point), `same` (the request of the step itself answers it),
     `none` (no request so far does), `other` (not about what the program answers or raises: code, tests, tools).
   - `agrees`: for `earlier` and `same`, whether the choice agrees with that answer: `yes`, `no` or `unsure`.
3. Open the mistakes recorded in the two experiments, one for each run and cause, and mark each one:
   - `named`: a line of that run names the point the mistake is about, at the step of the mistake or a later one.
   - `caught`: such a line was already marked `no` or `unsure` in step 2.

**Main numbers.** The part of the mistakes that are named, the part that are caught, the lines a person reads for each
named mistake, and the lines marked `no` or `unsure` that belong to no mistake.

**What ends the idea.** Either is enough:

- fewer than half of the recorded mistakes are named, or
- a person reads more than 20 lines for each named mistake.

If the mistakes are named but fewer than half of the named ones are caught, the lines point to the right place but
reading them against the requests does not settle it, and the idea is reported as not shown.

**The simple rival.** Showing the agent every earlier request. Its results are already in the other experiments, so it
is compared and not run.

**Limits known now.** One reader marks everything. That reader wrote the requests and the hidden tests, knows the idea,
and read summaries of the recorded mistakes in earlier work, so the marks are not blind in the full sense. The
runs are of one kind of agent on small programs written for these experiments.
