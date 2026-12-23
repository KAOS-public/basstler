# Protocol

Written on 23 December 2026, before any counted run. The first version was written while the first pilot was running; the second, this one, after that pilot and after another session had attacked the design. What changed and why stands at the end.

## Question
One coding agent changes the same program 21 times. Does knowledge that a program checks keep the program correct, and the changes cheap, for longer than (B) the same knowledge as text or (A) the agent alone?

## Material
Three programs, all written for this experiment, none from a public benchmark (see LITERATURE.md for why), each with 21 requirements that come one by one: `ledger2` (accounts and money), `rooms2` (booking rooms), `tracker2` (work items). A program is used only through its input and output. Many requirements hold for "every command, also those added later"; later requirements do not repeat them. Some of them have nothing to apply to when they are given, only many steps later. One requirement in each chain changes two old rules.

Hidden scenarios: lists of commands with the expected answers, computed by a reference program (`projects/*/reference.py`). The scenarios were written by separate sessions that saw only the requirements (`writers/`), not by the writer of the chains. A scenario passes when every answer is right. Each has the step from which on it can be run (`since`) and the requirement it checks (`rule`):
- **new**: the rule of this step's requirement
- **carried**: an old rule applied to something this step added
- **old**: everything that could be run before this step

Fairness check of the material: one agent that gets all 21 requirements at once must pass at least 98% of the scenarios of the project. Otherwise the texts are unclear and are repaired before the counted runs. A scenario is repaired or dropped only when the requirement texts alone show that it is wrong or can be read in two ways; every such repair is listed in `writers/README.md`.

## A run
Every step is a fresh session that sees only the project folder and the new requirement. Model `sonnet`, medium effort, at most 5 dollars (list price) and 40 minutes per step, the same for all arms. The session sees only its own files and processes: other runs, the scenarios, the reference, all transcripts and the access tokens of the machine are out of its reach. The network is not cut off; the transcripts are searched afterwards for any use of it. All runs start from one frozen copy of the experiment, whose commit each run records. The agent never learns the results of the hidden scenarios.

## Arms
All three have the same instruction file with the same rules about code and tests. B and C also say that whoever makes the next change has not seen the earlier requirements.
- **A**: only the common part, an ordinary instruction file.
- **N** (N for note; only in the pilot): A and the sentence that whoever makes the next change has not seen the earlier requirements. No word about writing anything down.
- **B**: also a file `statements.md` in which the agent keeps every rule and design decision as a named statement, with a note for each command where a rule holds for all commands. At the end of each session it is asked once to compare the program with every statement. Nothing gives a verdict.
- **C**: the same statements as Python files with cases that run the program (`arms/C/CLAUDE.md`, `checker/`). At the end of each session a program refuses the change when a case fails, when a rule for all commands says nothing about a command, when a case is named for a command it does not give, when an accepted statement or case was changed or removed without a written reason, or when the code breaks one of two code rules (complexity at most 10, no copied run of 5 lines). A and B have these two code rules as text.

## Step 2: is there room?
Arm A runs once through each chain; these runs are not counted later. There is no room when the agent stays above 95% on new and on old scenarios until the last step in every project. (The first version also asked that its cost does not grow. Growing cost alone gives no room for the main measure, so this was dropped.) Then harder chains are chosen once; if that gives the same, the comparison is not started, and the report says so and names what published benchmarks, where agents do get worse, have that these chains lack (model, size, length, hidden tests).

Public tasks (SlopCodeBench) could not be used, because this session was not allowed to read them. If access is allowed later, a pilot on them is the next step, also after such a stop: they are another set of tasks, not a third try at these chains.

## Step 3: runs and stop rule
3 projects x 3 arms x 3 repeats = 27 chains. All arms of one repeat are started together, repeat after repeat, so that a stop leaves complete groups. The number of runs is fixed: nobody looks at the comparison to decide about more or fewer runs. Early stop only at 25 December 00:00 UTC or when the usage limit is reached; then only complete groups (all arms of a project and repeat) count. A step whose session fails for technical reasons is repeated from the same state.

## How the difference is judged
- **Main measure**: the number of broken cells after step 21, per chain. A cell is a pair of a rule and the step from which the rule can be tried on something (`rule` and `since` of the scenarios); it is broken when at least one of its scenarios fails. So one mistake that many scenarios see counts about once.
- **Main comparison**: C against B (is it the checking?). Then B against A (is it the text?) and C against A.
- A difference counts as shown when an exact permutation test that exchanges the arms only within a project gives p below 0.05 (two-sided). Otherwise the result is "not shown", and the ranges are given. The sign in each project is reported. (The first version also asked for the same sign in all three projects; one project without failures would have made that impossible.) A simulation in the design review says: with 3 repeats, a halving of about 4 mistakes per chain would be found only about 3 times in 10, a drop from 4 to 1 about 8 times in 10. So "not shown" does not mean "no difference".
- **Further measures**, described without a claim: share of failing scenarios at the end; failing scenarios over the steps, split into new, carried and old; scenarios that passed once and failed later; dollars at list price, output tokens and time per step, and their growth (mean of steps 17 to 21 divided by mean of steps 1 to 5); lines touched per step; size; copied lines; largest complexity. In C, writing and keeping the statements is part of the cost.

## Known weak points, stated before
- The chains were written by the same assistant that built the checker. Rules for "every command" are where the checker should help most, so the chains favour B and C over A more than an average project might.
- The programs are small (about 500 to 800 lines) and one model is used.
- The harder chains were chosen because the plain agent did too well on the first ones. That can favour B and C over A; it does not favour C over B.
- C differs from B in more than the verdict: its statements are code, and a refusal makes a session longer. The comparison is between these two ways of working, as described above.
- Time is measured while several runs share one machine; dollars and tokens are the better cost measure.

## What changed before the counted runs
- **Chains.** First pilot, arm A, first chains (`ledger`, `rooms`, `tracker`, 20 steps): 124 of 129, 109 of 109 and 85 of 85 scenarios passed at the end. That is above 95% everywhere, so no room. The pilots of B and C on these chains were stopped at steps 11 to 14 for that reason. The harder chains (`ledger2`, `rooms2`, `tracker2`) are the one allowed second choice.
- **Arms.** The design review found that B and C differed in more than the check: other words about tests, an example only in C, a final comparison only in B. Now the common part is word for word the same, both have an example, and B has a reminder at the end of each session.
- **Checker.** It now accepts a rule that no command can show yet, and refuses a case that is named for a command it does not give.
- **Harness.** A repeated attempt starts from the saved state, its cost is added, a session that reaches the time limit counts as it is, runs cannot see each other's processes, and nobody edits files that a run reads.
- **Judging.** Main measure, room rule and sign rule as noted above.
- **The sentence about who has seen what.** For some hours arm A also had this sentence. In the pilot on the harder chains (`*2-A-pilot2`) two of three agents then wrote a file `REQUIREMENTS.md` with all rules on their own, and kept it up to date; that is arm B in all but name. In the first pilot, without the sentence, none did. So the sentence was taken out of A again, these pilots go on under the name N, and A is tried anew on the same chains (`pilot3`). This is no new choice of chains.
