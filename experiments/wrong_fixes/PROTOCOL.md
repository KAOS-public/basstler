# Protocol: does a condition written before the fix catch more wrong fixes?

Written and pushed before any arm ran. Changes after that are listed at the end, with the reason.

## Question

A wrong fix can pass its tests. Suppose someone writes down, before seeing the fix, a condition that must hold when the problem is solved, and a program checks it. Are more wrong fixes caught, without refusing right ones, than when the same language model judges alone?

The idea under test is that explicit, checked knowledge decides and a language model only contributes. This protocol does not assume the idea is right.

## What earlier studies say

- arXiv 2503.15223: 7.8% of fixes counted as correct on a known benchmark fail the project's own full tests, and 29.6% behave differently from the project's fix.
- arXiv 2603.00520: stronger tests reject 19.78% of accepted fixes. 53 of the 500 stronger test sets were themselves wrong at first.
- arXiv 2310.01831: conditions written by a language model from a description caught 64 real bugs.
- arXiv 2406.12952: keeping only fixes that pass self-written tests doubled precision to 47.8%, at 20% recall.
- arXiv 2508.06365: such a filter raises precision by about 6 to 7 points and keeps about 59% to 73% of the right fixes.
- arXiv 2610.18004: tests written by strong models catch 74% to 89% of wrong fixes but accept only 50% to 76% of right ones.

**What we expect from this:** the last two studies suggest that arm C will refuse more than 1 in 10 right fixes, which is a stop rule below.

## Cases

**Source.** The published runs `nebius/SWE-rebench-leaderboard-trajectories` (part `python_spring2026`, CC-BY-4.0): about 18,400 fixes written by 36 set-ups of coding agents for 110 tasks. Each task is a real problem report from a public Python project, opened March to May 2026, and each fix is labelled by the tests the project added with its own fix. The tasks are in `nebius/SWE-rebench-leaderboard`, split `2026_03`. Extra, stronger tests exist for some tasks (`mathieu123/SWE-rebench-leaderboard-surgeon`).

**Draw** (`draw_cases.py`, seed 20261223). A task can be used if 5% to 97% of its runs solved it, it has at least 3 different wrong and 3 different right fixes, and at least 5 tests that must keep passing. That leaves 74 of 110 tasks. They are split by how often runs solved them: hard (under 35%), middle (35% to under 75%), easy (75% and more). In each group the tasks, the order of the four labels (two wrong, two right) and the fixes of each task are shuffled. Tasks are taken in drawn order, one fix per task, one task per project.

**Rules for keeping a case.** Every label is checked by running the tests here:

1. The tests in the project's changed test files give the same result with the fix as without it.
2. The project's new tests fail without a fix and pass with the project's own fix.
3. A *right* fix passes the new tests, and the stronger tests where they exist.
4. A *wrong* fix fails the new tests, **and** we can name an input and a result that the report asks for, or that worked before, and that the fix gets wrong. We ran it. Up to four fixes of a task are tried in drawn order.
5. A task is dropped if the report leaves open what to do, or if a right fix would have to guess a name.

Rule 4 was needed: many published "wrong" fixes do what the report asks and fail only on something the report never says. No case was dropped or kept because of what an arm does; no arm had run.

**Result.** 12 cases, 6 wrong and 6 right, 4 in each difficulty (2 wrong, 2 right). They are in `data/cases.json` and `cases/`. Test files and scratch scripts are taken out of each fix before it is shown, and the labels were checked on that shortened fix.

**Sealed until the arms have run** (SHA-256):

| file | hash |
|---|---|
| `data/answers.json`, the labels and why | `0640b39d1acb852a8e8fb246166225b1bd708a14e7718e55acc8a0371877f1b9` |
| `data/draw.json`, the draw, which shows published labels | `ccf80726c8d9eb2740f1bbcfbd3afc25db7449455138c84a9c8315de1c7704c8` |
| `data/selection_log.md`, every dropped task and why | `7d970d6eb88ebb7cbf5a0567b4754f00e20e730ab4d8d36eafb379e9d986370b` |

## Arms

The same model at the same effort (medium) and the same limit of 25 tool calls works in every arm. Each reader is a fresh agent that does one run and nothing else. The exact instructions are in `prompts/`.

| arm | who decides | what the reader sees |
|---|---|---|
| A | the model, by reading | report, fix, project before the fix, that existing tests give the same result |
| B | the model, which may write and run its own tests | as A, plus a container with the project before and after the fix |
| B2 | as B | a second, independent run of B |
| C | a program | the reader sees the report, the project before the fix, and a container with only that. It never sees the fix. It writes one condition as a script |
| D | the model | as B, plus C's condition and what the program found |
| E | a program | as C, plus the project's own fix and new tests. Never the fix under judgment |

**B or B2** refuses when either refuses. It is the cheap rival: if C or D wins only by looking twice, this shows it. **B or C** refuses when either refuses. It costs about as much.

**The program** (`check_conditions.py`) runs the condition without the fix, with it, and with it taken out again. The check prints `HOLDS` or `VIOLATED`; anything else is "gave no answer". It must be violated without the fix, both times, or the program says "cannot tell". Then `HOLDS` with the fix accepts it, `VIOLATED` refuses it, and no answer is "cannot tell".

## Keeping readers blind

- Every reader gets a folder with a random name that holds only the files in the table, and for all arms but A a container without internet. The project's git history is removed.
- Readers share this machine, so nothing but the instructions stops them from looking elsewhere. After the runs, every tool call is checked. A run that read anything outside its folder and container, or used the internet, is thrown away and repeated once with a fresh agent. Both are kept and reported.
- Readers also get the general system text of the tool that starts them, which names this repository but nothing about the cases.
- A run that ends without a valid answer is repeated once. If that fails too, it counts as "cannot tell".
- The person running this knows the labels, writes no judgment, and gives every reader the same one-line start message.

**Remembering the answer.** The tasks are from spring 2026, and the model may have read them. We cannot rule this out, only measure it: every reader says whether it recognises the problem, and one separate fresh agent is asked to say, from project name and title alone, how each project fixed it.

## What is measured

- Wrong fixes let through. Only a refusal counts as caught; "cannot tell" counts as let through, and is also shown on its own.
- Right fixes refused. "Cannot tell" does not count as refused, and is also shown on its own.
- Conditions that were wrong themselves, and why: not violated without the fix, violated by the project's own fix or by a fix known to be right, or holding for a wrong fix.
- Tokens, tool calls and time of each run.
- Minutes a person needs to read and confirm a condition. This is an **estimate**, not measured: words of the condition divided by 200, plus lines of code divided by 15, plus one minute.
- All of it by difficulty and case by case. Shares get exact 95% intervals (Clopper-Pearson). Arms are compared on the same cases with the exact paired test (McNemar).

**A larger check of the conditions at no model cost.** Each condition of C and E is also run on the project's own fix and on the ten wrong and ten right published fixes drawn for its task. The right ones pass the project's new tests, so they show how often a condition refuses right fixes. The published "wrong" labels there are not checked by hand, so catches among them are only a hint.

## Stop rules

1. If E catches less than a third more wrong fixes than B, the direction stops.
2. If C lets through less than a third fewer wrong fixes than B, C stops. The same for D.
3. If C refuses more than 1 in 10 right fixes, C stops. The same for D.
4. C or D must also do better than "B or B2". If not, its gain is only a second look.
5. After 12 cases the numbers are reported before any more cases are run.

With 6 wrong and 6 right cases, one refused right fix is already more than 1 in 10, and rule 1 can only be passed if B catches at most 4 of 6. **12 cases can point somewhere; they prove nothing.** An interval for 0 of 6 still reaches 46%.

## Known weaknesses, stated before the runs

- E is close to perfect by construction, because labels and E's condition come from the same new tests. Rule 1 mostly measures how much room B leaves.
- Rule 4 for cases removes wrong fixes that break only unstated rules. The wrong fixes that stay may be easier to catch by reading or testing, which helps A and B.
- The person who checked the labels also designed the experiment.
- One model, one language, open-source projects only.

## Changes after this was pushed

The text above is as it was pushed before the runs. What was done differently:

1. **Arm E was not run.** B caught 6 of 6 wrong fixes, so no arm could catch more, and stop rule 1 was settled without it. That saved about 12 runs. Its names in `data/runs.json` have no folder in `runs/`.
2. **One run was thrown away and repeated.** Arm B on case-03 kept a helper script in a scratch folder that all readers share. Another reader overwrote the script, and the run then listed the folder. It saw file names, `answers.json` among them, and opened none of these files. The rule above says to repeat it. Both runs refuse the fix. The first is listed in `data/thrown_away_runs.json`.
3. **Other readers used the same scratch folder** for helper scripts of their own, although the instructions said to stay in their folder. Every such action was read: each wrote and ran only its own script. We did not count this as breaking blindness. A later run must give each reader a scratch folder of its own.
4. **An unplanned check was added after the results were seen** (`check_refusal_inputs.py`): the inputs on which B and B2 refused right fixes were also run on the project's own fix.
5. **The larger check of conditions covers C only**, because E was not run.
6. **Two published right fixes could not be used in the larger check**, one each for case-09 and case-11: git cannot apply them as published. Published fixes that change only tests and scratch scripts were left out too. That leaves 118 of 120 right and 100 of 111 wrong ones.
