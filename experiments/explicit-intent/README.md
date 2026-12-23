# Does stating what every function is for, needs and leaves true help an agent reuse it?

**Not measurably, in this sample.** Given seven functions to write at once, an agent with plain search reused the right
existing function in 77% of cases. With the statements as text it was 82%, and with a program answering from checked statements
83%. Neither step passes the test fixed beforehand. Given one function at a time, the program's arm was *lower* than plain search
(73% against 82%). What the statements were good for is something else: they noticed 11 of 20 changes that made them
false, 4 of which the project's own tests let through.

A *statement* is one record per function: its purpose, its *needs* (what must hold before the call), its *outcomes* (what
holds after it), its errors and side effects. Needs and outcomes are a sentence plus, where possible, a Python condition a
program can run.

## Results

Protocol: [`PROTOCOL.md`](PROTOCOL.md), pushed at d8472e2f before the first counted run. 240 of 240 runs finished; none was repeated or dropped.

### Main setting: seven functions per task (8 tasks, 3 repetitions, 45 goals with something to reuse)

| | A: search | B: statements as text | C: program answers |
|---|---|---|---|
| Right reuse | 77.0% | 81.5% | 83.0% |
| Right or part reuse | 94.1% | 94.8% | 98.5% |
| Wrong reuse | 0.7% | 0.7% | 2.2% |
| Repeats existing code | 20.7% | 17.0% | 17.8% |
| Repeated lines per function | 3.7 | 2.6 | 3.2 |
| Judged correct | 96.3% | 96.3% | 91.9% |
| Seconds per task | 98 | 103 | 103 |
| Tokens read per task | 584k | 746k | 522k |
| Tokens written per task | 15.5k | 16.4k | 15.1k |
| Dollars per task | 0.58 | 0.67 | 0.53 |

- Gain from text, B minus A: +4.4 points, 95% interval 0.0 to 10.0. Not above zero: **no gain shown.**
- Gain from checking and answering, C minus B: +1.5 points, interval 0.0 to 3.3. Not above zero: **no gain shown.**
- C minus A is +5.9 points, interval 0.7 to 12.2. This was not one of the two tests, and the other setting points the other way.
- C was judged correct less often than B: -4.4 points, interval -8.9 to -0.8.

### One function per task (56 tasks, 1 repetition)

Right reuse A 82.2%, B 80.0%, C 73.3%. C minus A: -8.9 points, interval -17.8 to -2.2. Seconds 23, 24, 24; dollars 0.13, 0.15, 0.11.

For the 11 goals nothing achieves, no arm wrote code that repeats the project; one run of B in the single setting reused something wrongly.

### D: the program alone, no model

- A known function is in the first answer for 17 of 45 goals and in the first five for 25. A first answer made only of known functions: 11 of 45.
- **Order**: 17 goals need two or more known functions. The program answers chains of two calls, and in none of the 17 was a right pair among its first five answers.
- With the checks ignored, no first answer changes. With the purpose sentence alone, 13 are first instead of 17.
- Its best score does not separate goals with an answer (44 to 196) from goals without one (32 to 72).
- One answer takes 1.3 seconds, nearly all of it in the query engine (krrood's entity query language).

### The statements

| | pypdf | basstler |
|---|---|---|
| Functions stated | 535 | 2,557 |
| Statements checked / contradicted / unchecked | 436 / 3 / 96 | 1,922 / 2 / 633 |
| Outcomes checked / contradicted / unchecked | 737 / 14 / 191 | 3,046 / 4 / 1,235 |
| Cost to write | $5.40 | $17.61 |
| Time to check them all, no model | about 1 min | about 5 min |

An outcome is *checked* if it held in every call where it could be judged; it is evidence, not proof. A statement is *checked* if at least
one outcome is, and *contradicted* only if an outcome is contradicted and none is checked. So 10 of the 2,358 checked statements
also hold a contradicted outcome; 15 of the 3,092 statements have one at all. (Corrected afterwards: this paragraph first said
that everything judged in a checked statement held.) Of the outcomes that could be judged, 0.5% were false (1.9% in pypdf, 0.1% in basstler).

### What is an agreement worth?

I read 50 of the 2,358 checked statements, drawn at random (`scripts/draw_statements.py`, seed 50), after the results were known.
My verdict on each is in `statements/hand-reading.json`; nobody else read them.

| | of 50 |
|---|---|
| Says more than the name and signature | 45 |
| A wrong function would pass its checked conditions too | 11 |
| Only repeats the function's own expression or constant | 35 |
| Neither: tells a wrong function from a right one in words of its own | 4 |

The 11 often leave out the point of the function: `clear_spent_promotion_labels` passes without clearing a label,
`ProgressNotesDirectory.remove_finished` passes while also deleting the notes it must keep. The 35 agree by construction, since
the writer read the code: they cannot show that the code was right, only that it changed later. The high share of
agreement is therefore no sign that the code does what it should. It also explains why so little was contradicted.

### Change 20 functions so that their statement is false

| | of 20 |
|---|---|
| Noticed by the check | 11 |
| Noticed by the project's own tests | 9 |
| Noticed by the check alone | 4 |
| Noticed by the tests alone | 2 |
| Noticed by neither | 7 |
| Harmless rewrites flagged (false alarms) | 0 of 20 |

The check noticed 11 of the 15 whose statement it could judge before, and none of the 5 it could not. I read all 20
changes; each does make the named sentence false. For basstler only the tests of the package that owns the function were run.

## How often is something rebuilt? (step 2)

In 8 of 50 merged pull requests that add functions (16%, interval 8 to 28%), about 3% of all merged ones. In only 4 of the 50
(8%, interval 3 to 19%) could better asking have helped; that 8% rests on four cases. See
[`step2/README.md`](step2/README.md).

## Requests that came too late

The session that ordered this experiment sent three requests while it ran; they were read only at 09:02 UTC, after the last run (all times 23 December).

- 07:51: let a second reader at higher effort compare forms of statement and attack the protocol. **Not done.** The form was not compared with others.
- 07:58: try plain search alone first and stop if it reuses rightly in more than 9 of 10. The pilots did that (22 of 24), and the
  protocol names the limit, but the full comparison ran all the same.
- 08:28, half a minute after the protocol was pushed: drop the 168 runs with one function per task, since no gain could show. They
  were complete by 08:54. They stay in the data and are reported, because the protocol registered them, but the main claim does not rest on them.

## Limits

- **Plain search was nearly as good as possible.** At least 94% of its versions reused part or all. Little room was left to show a gain; the protocol says so.
- Two projects, one agent and model, 8 tasks in the main setting. The intervals are rough. Repetitions of a task are averaged, not counted as new goals.
- Only 5 goals are places where a real author missed the existing function. That is the case that matters most, and too few to say anything about it alone. On the 4 in basstler, right reuse was 9, 9 and 10 of 12.
- Two goals come from the same change (`basstler-w55` and `basstler-m442-0`), and two others share the known function `Font.from_font_resource`.
- A language model wrote the goals from the real functions, so their words may be nearer to the code than a developer's.
- A larger model graded, without knowing the arm. Two passes agreed on reuse for 180 of 180 versions, and on correctness for 178. I read 20 verdicts and accept all 20 on reuse; for two I could not confirm "correct" (`runs/hand-reading.json`). The code was read, not run. A judge that agrees with itself can still be wrong the same way twice.
- B and C differ in two things, checking and the form of the help (files against a tool). Had C won clearly, this comparison could not say which did it.
- The prompts of B and C say that their help finds existing functions, which itself nudges towards reuse.
- The staleness test ran on the same machine during part of the main runs, so seconds are rough.
- The statements were written by a model that read the code. A wrong function gets a statement that describes the mistake.

## Recompute the numbers

Standard Python is enough for these:

```
python3 scripts/analyse.py goals/counted.json runs/grades /tmp/comparison.json runs/several runs/single
python3 scripts/check_grades.py goals/counted.json runs/grades /tmp/grade-checks.json runs/several runs/single
python3 scripts/check_isolation.py runs/several runs/single
python3 scripts/count_staleness.py runs/staleness-pypdf.json runs/staleness-basstler.json
(cd step2 && python3 make_findings.py)
```

The program alone needs `krrood-eql`: `python scripts/run_program_alone.py goals/counted.json /tmp/alone.json`.

| Folder | Holds |
|---|---|
| `prompts/` | every prompt, as sent |
| `goals/` | the counted goals, the pilots' goals, the drafts, and the search for goals real authors missed (`missed/`, 145 pull requests) |
| `statements/` | what the model wrote (`raw-*`), the calls seen (`checks/`), and both joined (`pypdf.json`, `basstler.json`) |
| `runs/several`, `runs/single` | every counted run: steps, code, tokens, seconds, and for C what it asked and was told |
| `runs/grades` | the judge's answers with the key from letter to run |
| `runs/staleness-*.json` | the 20 changes, both versions, and what noticed them |
| `pilots/` | runs from before the protocol, not counted |

Paths outside this folder were replaced by `<folder>`, `<work>` and `<own results>`; session and model names were removed.

## Cost

Statements $23, step 2 $22, finding and drafting goals $40, pilots $12, counted runs $64, grading $21, as the tool reported them (the staleness changes were not recorded).
