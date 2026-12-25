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

## Results

`python3 open-points/count.py` prints every number from `lines.jsonl`, `marks.jsonl` and `mistakes.jsonl`.

| | `one-sentence` | `many-changes` | both |
| --- | --- | --- | --- |
| Runs | 12 | 9 | 21 |
| Recorded mistakes | 21 | 22 | 43 |
| Named by a line | 20 | 20 | **40** |
| Named at the step that made the mistake, not only later | 18 | 16 | 34 |
| Caught: such a line was marked `no` or `unsure` before | 20 | 20 | 40 |
| Lines | 294 | 422 | 716 |
| Lines read for each named mistake | 14.7 | 21.1 | **17.9** |
| Lines marked `no` or `unsure` | 39 | 43 | 82 |
| ... of them about a recorded mistake | 24 | 25 | 49 |

**Neither limit is reached**, so the idea is not ended: 93 percent of the mistakes are named, at 17.9 lines each. The
second limit is close, and `many-changes` alone is above it.

The four mistakes of the `rules-file/` trial are apart from this: all four had a line.

**Is a point really open?** Mostly not. Of 716 lines, 438 are about a point that an earlier request answers, 147 about
one that the request of the step itself answers, 120 about one that no request answers, and 11 about code or tests. For
the 585 answered points the choice agrees in 503, disagrees in 64 and is unsure in 18. The agent calls a point open
because it sees only the program and the new request.

**The three mistakes without a line.** `notes-A-1`: the spelling of ingredients out of a used recipe; a later line even
says that spelling follows the text, which the program does not do. `ledger2-A-3`: `left` is missing in the answer of
`interest`. `tracker2-A-3`: lists show every field; the message says so, but not as an open point.

**The 33 marked lines about no recorded mistake.** 17 are `unsure`. Of the 16 marked `no`, five were repaired by a later
step or never show in an answer, and two were not looked into. For the other nine the finished programs were run by hand
after the count: both `notes` runs refuse `plan` over a recipe that `--only` leaves out, although request 12 rules that
out, and both `query` runs answer `unknown column where` for a word of the language, where request 1 leaves only `bad
query`. No hidden test asks for either. So the lines also show two mistakes, in two runs each, that the tests missed.
This is a judgement on the wording of the requests.

*Corrected later:* the `query` case is open, not a mistake. Request 1 can also be read as a promise about the input, and
the reference program has no check either. So the lines show one missed mistake, in two runs, and the judge of
`one-sentence` had already found it. All three ways were run on both cases: `one-sentence/results/added-cases/`.

## Does a simple way do the same?

Yes, as far as the saved runs go, and with less work. An agent that has every earlier request has no reason for most of
these lines: the answer is there before the code is written, and nobody has to read anything afterwards.

| Saved result | Mistakes |
| --- | --- |
| `one-sentence`: plain, and asked to write for the next reader (all kept the requests in a file) | 21 and 1, in 12 runs each |
| `many-changes`: plain, and the same request | 22 and 0, in 9 runs each |
| `rules-file` trial: plain, own file, every request given | 4, 0 and 1, in 4 runs each |

Only the last row tests exactly this, with four runs. Its one mistake was the newest request misread, not an old one
forgotten. In the other rows the agent kept the requests itself. No run compares the two ways directly.

The second look needs the same earlier requests to compare with. Who has them can give them to the agent at once. What
is left for the lines is the 120 points that no request answers, where only a person can decide, and projects whose
earlier requests are there but were not shown.

## What limits this

- The 716 marks were made in one quick pass of about two minutes, by one reader.
- The one reader wrote the requests with rules that hold for everything later, knew where they bite, and had read
  summaries of the mistakes. That 40 of 40 named mistakes were also caught shows that the lines hold enough to find
  them. It does not show that another person, or a program, would.
- The mistakes of `many-changes` are recorded there as faults, not one by one by cause. `mistakes.jsonl` groups them by
  hand, after the marks were fixed. The total of 22 equals the judge's mean of 2.4 for each run.
- "Named" allows a later step. Only at the step of the mistake it is 34 of 43.
- The limit of 20 lines for each mistake was a guess, not a measured effort.
- One kind of agent, nine small programs, and requests full of rules for later commands.
