# Protocol

Written on 23 December 2026, while the pilot of step 2 was running and before any counted run. Changes after the first counted run are listed at the end with their reason.

## Question
One coding agent changes the same program 20 times. Does knowledge that a program checks keep the program correct, and the changes cheap, for longer than (B) the same knowledge as text or (A) the agent alone?

## Material
Three programs written for this experiment, each with 20 requirements that come one by one: `ledger` (accounts and money), `rooms` (booking rooms), `tracker` (work items). A program is used only through its input and output. Many requirements hold for "every command, also those added later"; later requirements do not repeat them.

Hidden scenarios: lists of commands with the expected answers, computed by a reference program (`projects/*/reference.py`). A scenario passes when every answer is right. Each has the step from which on it can be run (`since`) and the requirement it checks (`rule`):
- **new**: the rule of this step's requirement
- **carried**: an old rule applied to something this step added
- **old**: everything that could be run before this step

Fairness check of the material: one agent that gets all 20 requirements at once must pass at least 98% of the scenarios of the project. Otherwise the texts are unclear and are repaired before the counted runs.

## A run
Every step is a fresh session that sees only the project folder and the new requirement. Model `sonnet`, medium effort, at most 5 dollars (list price) and 40 minutes per step, the same for all arms. The session runs in a separated file system: other runs, the scenarios, the reference and all transcripts are out of its reach. The agent never learns the results of the hidden scenarios.

## Arms
- **A**: an ordinary instruction file (`arms/A/CLAUDE.md`): clear code, no copies, tests for every change, run all tests.
- **B**: A, and a file `statements.md` in which the agent keeps every rule and design decision as a named statement, with a note for each command where a rule holds for all commands. Nothing checks it.
- **C**: the same statements as Python files with cases that run the program (`arms/C/CLAUDE.md`, `checker/`). When the agent wants to finish, a program refuses when a case fails, when a rule for all commands says nothing about a command, when an accepted statement or case was changed or removed without a written reason, or when the code breaks one of two code rules (complexity at most 10, no copied run of 5 lines). The same two rules stand as text in B.

## Step 2: is there room?
Arm A runs once through each chain; these runs are not counted later. There is no room when the agent stays above 95% on new and on old scenarios until the last step in every project and its cost per step does not grow. Then harder chains are chosen once; if that gives the same, the experiment stops and reports it.

## Step 3: runs and stop rule
3 projects x 3 arms x 3 repeats = 27 chains. All arms of one repeat are started together, repeat after repeat, so that a stop leaves complete groups. The number of runs is fixed: nobody looks at the comparison to decide about more or fewer runs. Early stop only at 25 December 00:00 UTC or when the usage limit is reached; then only complete groups (all arms of a project and repeat) count. A step whose session fails for technical reasons is repeated from the same state.

## How the difference is judged
- **Main measure**: the share of all scenarios of the project that fail after step 20, per chain.
- **Main comparison**: C against B (is it the checking?). Then B against A (is it the text?) and C against A.
- A difference counts as shown when it has the same sign in all three projects (means of the repeats) and an exact permutation test that exchanges the arms only within a project gives p below 0.05 (two-sided). Otherwise the result is "not shown", and the ranges are given.
- **Further measures**, described without a claim: failing scenarios over the steps, split into new, carried and old; scenarios that passed once and failed later; dollars at list price, output tokens and time per step, and their growth (mean of steps 16 to 20 divided by mean of steps 1 to 5); lines touched per step; size; copied lines; largest complexity. In C, writing and keeping the statements is part of the cost.

## Known weak points, stated before
- The chains were written by the same assistant that built the checker. Rules for "every command" are where the checker should help most, so the chains favour B and C over A more than an average project might.
- The programs are small (about 500 lines) and one model is used.
- Time is measured while several runs share one machine; dollars and tokens are the better cost measure.
