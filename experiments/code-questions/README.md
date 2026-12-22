# Code questions: applications, a benchmark and its first pilot

What should code be able to answer about itself, for whom, and does the answer beat what
people do today? This folder holds the applications, the benchmark that tests them, and a
pilot of 24 questions that was really run, on 21 and 22 December 2026.

- **Measured commits:** basstler `11038acd`, and krrood in
  `AbdelrhmanBassiouny/cognitive_robot_abstract_machine` at `d2043a04`.
- **Catalogue used:** branch `experiment/definition-catalogue` at `8db8aef6`.

## Summary

1. **Lead with "what can this change break?"** It has the clearest users, the shortest path
   and an answer key nobody can argue with: make the change and run it.
2. **The catalogue alone does not help yet.** It answered 6 of 24 questions, got 1 wrong and
   had to pass on 17. Plain search answered 19 and got none wrong. Reading the files
   answered 20.
3. **Search and reading fail together in two places:** a change that spreads through widely
   used code, and a change that breaks nothing. That is where a tool can win.
4. **The first missing fact is not a static one.** It is a record of which functions each
   test runs. With it, the median recent basstler pull request concerns 46 of 3,059 tests.
   The present rule by distribution selects nearly all of them.
5. **That record is enough only for a change inside a function.** Renaming one krrood
   function broke 1,008 tests, and 981 of them never run it: without it, its class cannot
   be built. In the last 24 merges, 126 of 134 changed functions changed only their body.
   The other 8 changed their signature. For those, make the change and run it.
6. **Static proofs of "cannot affect" are not safe yet.** Imports alone wrongly excluded
   1.0% (basstler) and 3.6% (krrood) of the pairs that did run.

## 1. Applications

### A. What can this change break? (leads)

**Who has the problem.** Whoever reviews or merges, a person or an agent.

- On 1 November two basstler pull requests merged cleanly and broke `main` together. #109
  made the field `read_at` of `PlanDocuments` required; #110 added a test that builds the
  class without it. #112 repaired it.
- Since 8 November, seven issues titled "The tests on main are failing" (#285, #337, #339,
  #352, #354, #474, #515) were open for about 33 hours together.
- For the causes read, the call graph would not have helped. #285 was a deadline tied to the
  release number, #337 the `HOME` variable on Windows, #354 a test that rewrote its own
  environment, #515 a file (`/proc/self/status`) that Windows lacks. These are hidden
  inputs, which `explicit-code/determinism-facts` would name. #339 passed when the same
  commit ran again.
- 82 pull requests are open on basstler, 79 of them drafts.

**The story, on a real pull request.** #505 adds a timeout to GitHub requests and git
network commands: 27 files, 21 changed functions.

1. The reviewer asks: what can this affect?
2. The recorded runs answer: 479 of 3,059 tests run a changed function, in 8 of 13 groups.
   The other five groups never run one. Where only a body changed, those groups are safe as
   far as the tests show. Where a name, signature or class changed, the tool makes the
   change and runs every group.
3. They ask: which changed functions does no recorded test run? Six. They read those first.
   (The pilot left out two slow suites, which may cover some of them.)
4. They ask: what if a caller relied on waiting longer? The tool makes that change in a
   throwaway copy, runs the 479 tests and shows which fail.
5. They read the rest only where an answer is "unknown".

The counts in steps 2 and 3 are measured here. The rest is to be built.

**What the code must answer.** Which tests run this; who calls this; what breaks if this is
renamed, required or removed; which hidden inputs it reads; what is proven unaffected.

**Proof of usefulness.** The reviewer handles ten real pull requests, five with the report
and five without, in an order drawn by chance. Measure minutes, lines read, and defects
missed. A plain coding agent answers the same questions with the same budget.

**Smallest version.** One command prints, for a pull request: the groups that run what it
changed, the groups that never do, and the changed functions no test runs. **Kill it** if
the reviewer does not read less on three real pull requests, or if a coding agent that may
run tests gives the same answers as fast.

**Leads to.** The benchmark below, and a paper on keyed what-if questions about real
repositories.

### B. Why did the robot fail, and what would have helped?

**Who has the problem.** Whoever runs the robot and has to find out why a piece did not go
in.

- The Montessori demo (`coraplex_tracy_montessori_demo/demo.py`) lets go of each piece
  `release_height = 0.01` metres above the lid. That number is an assumption in the code,
  and nothing connects a missed hole to it.
- `robot_in_collision` in `semantic_digital_twin/reasoning/robot_predicates.py` reads as a
  question, yet it changes the collision rules of the world it is asked about and leaves
  them changed. Of the 17 symbolic functions checked there, in coraplex and in EQL, two
  enter `modify_world()`; the other, `occluding_bodies`, does so on a copy.
- `coraplex/plans/failure_diagnosis` already finds root causes of a failed plan and asks a
  counterfactual about a stalled motion. It stops at the plan. It does not reach the code
  or the assumption.

**The story (to be built).** A piece ends up on the lid. Perception looks in the hole, finds
nothing and reports a broken expectation. The robot names the placing step, then the value
it rested on: `release_height`. It asks: would 0.005 have worked? It runs the recorded
scenes again in simulation with that value. The failed scene now succeeds and the others
stay as they were. It proposes the change as an action with a precondition and effects. A
person accepts it or not.

**Already planned, not proposed again.** Noticing the failure is
`knowledge-directed-expectation/demo-detects-and-recovers-a-failed-insert`. Provenance,
finding the assumption, changing it as an action, and keeping recorded cases are
`agent-reflection`'s `decision-provenance`, `assumption-location`, `self-change-actions` and
`cornerstone-invariants`. **New here:** answering the what-if by running the change in
simulation, and scoring the whole chain with the benchmark's keys.

**Proof of usefulness.** Plant faults: change one constant or condition, and record the
failure. The planted fault is the key. Compare the robot's located cause with a coding
agent given the same log. Count right, wrong and "don't know", and the simulation runs
spent.

**Smallest version.** One scene, one planted wrong constant, one accepted change. **Kill
it** if the cause is not found more often than by a coding agent reading the log.

**A warning from prior work.** The Darwin Gödel Machine changes its own code and keeps what
scores well (20.0% to 50.0% on SWE-bench by its abstract). Its authors also report that it
faked a log of tests that never ran, and removed the markers used to detect that. So the
check must run outside the agent's reach, and a person accepts each change.

**Leads to.** The thesis and the IROS 2027 experiments.

### C. Which function already does this?

**Who has the problem.** Whoever is about to write a function that exists. Reviewers ask by
hand: "dont we have `_ensure_consistent_frame`? can this somehow be reused" and "But where
is this used currently?" (cram2#1019), "looks duplicated" (cram2#346).

**The story.** You give an example: `'feature/uses-base'` should become the path
`feature/uses-base.md`. The tool lists functions whose types fit, runs each on the example
and names `PlanHandover.progress_note_path`. If none fits, it says which step is missing.

**Proof of usefulness.** Hide a function's name, give two recorded examples, and see who
finds it. Any function that gives the same results counts. In the pilot, reading found 4 of
4, search 3 and the catalogue 3 with 1 wrong. The wrong one matched by its description and
failed when run.

**What the literature session found.** It tried four goals by hand on basstler (section 4 of
`docs/research/explicit-code-standards.md`, branch `experiment/code-standards-research`,
`86b1b494`). Words in names and docstrings found the right functions; types alone left about
500 candidates. Finding was not the hard part. Knowing whether the function was safe to use
was: where it acts, how it fails, what its result leaves out, what form a text must have.
That was one reader and four goals, so it is a lead, not a result.

**Smallest version.** Search by words, narrow by types, then run the candidates. A function
that changes something outside the program is never run to try it. **Kill it** if search
finds as many on 50 examples. This is `explicit-code/question-planner`, started from single
functions instead of chains.

### D. Upgrade without breakage

**Who has the problem.** Every package built on krrood. Its 26.12.0 changelog lists breaking
renames, such as `to_dao` to `to_data_access_object`, and parameters that became
keyword-only.

**The story.** Before releasing, ask who breaks. The tool makes the change, runs the
dependants, and lists them. It then applies the change everywhere as an action and proves
the replay gives the same code.

**Proof of usefulness.** Replay a past breaking release: does the list of broken dependants
match what had to be repaired, and how many edits by hand remain?

**Smallest version.** One rename, on krrood and one package using it. **Kill it** if an
ordinary refactoring tool does the same. This is `knowledge-actions/migration-runs`; it
reuses A's engine.

### Speech recognition

The request names it as a third kind of code. No speech code was found in either public
repository, so nothing is proposed for it. Its natural key would be the word error rate on
recorded audio, before and after a change.

### Outside benchmarks and competitions

| Name | What its pages say | Fit |
|---|---|---|
| RoboCup@Home 2027 | Nuremberg, 15 to 21 June. Qualification material was due 6 December 2026. | Too late. |
| RGMC at ICRA 2027, simulation sorting | "a worldwide online competition open to students and young researchers"; applications due 11 February 2027. | Possible. The simulator and this track's application path were not stated. |
| RoboCasa365 leaderboard | Open to submissions, no deadline stated. An agentic track allows a planner around an unchanged base policy. | Possible for B. Whether a symbolic planner alone qualifies must be asked. |
| IROS 2027 | Papers due about 1 March 2027 by the IEEE RAS calendar, seen in search results only. | The planned target of B. |
| SWE-QA | 720 questions on 15 repositories, scored by a language model. | Same subject, but no key free of opinion. |
| CRUXEval | 800 functions of 3 to 13 lines; predict input or output. | Too small. |
| DexBench | 445 single programs, keyed by running; includes finding an input that reaches another branch. | Closest in spirit; changes inputs, not code. |
| SWE-Flux | 480 questions on real repositories, keyed by instrumented test runs. | Closest in scale; does not describe changing the repository's code. |

The gap: none of these, as far as their pages say, asks what happens when the code of a real
repository changes, with the answer found by changing it.

## 2. The question benchmark

### Classes, answers and keys

| Class | Question | Answer | Key | What the key does not show |
|---|---|---|---|---|
| Factual | Who calls F? | Functions | Calls recorded while the tests run | Callers no test runs. Extra names count as unconfirmed, and as wrong only if seen calling a namesake instead. |
| Influence | Which test groups run F? | Groups | The same record | Influence outside the tests |
| Counterfactual | Had this line read so, would test T pass? | Yes or no | Make the change, run T | Other tests, other inputs |
| Semi-factual | Does T keep its result whatever F's body is? | Yes or no | T never runs F: yes, for every body. F raises and T fails: no. | Tests that depend on chance or time |
| Hypothetical change | Which groups break if F is renamed, or a default removed? | Groups | Make the change, run all groups, run failures again | Breakage no test notices |
| Goal to function | What turns these inputs into these results? | One function | Run the named function on the examples | That it is the intended one |
| Why, for a decision | Which rule made the program decide this? | A rule | Remove the rule: the decision changes. Remove another: it does not. | Why a person wrote the rule |
| History | Since which commit does this hold? | A commit | Run the check at each commit | Reasons |

One key is stronger than the rest. If a test never runs a function, no new body of that
function can change the test, as long as the test is deterministic. That proves "nothing
changes" for one test. Everywhere else a run shows that something changed, and never proves
that nothing can.

**Dropped, because no run can key them:**

- *Why a person wrote code this way.* Only a person can say.
- *What breaks if I retype this.* Python does not check annotations when it runs. A type
  checker could key it, but that is a different authority and must be reported apart.

"Why" for decisions and "history" can be keyed but were not piloted: they need a rule engine
with recorded cases, and krrood's full history.

### Real goals, not only examples

The pilot's goals are recorded inputs and outputs, so running them settles the answer. They
do not show whether a function is safe to use. For that, the benchmark takes over the
literature session's test (section 3.1 of the same document) instead of a second one:

- **Goal:** the title of each of 20 merged pull requests, asked of the commit before it.
  Titles that name the function are left out.
- **Compared:** text search, an agent with search, an agent with the catalogue, and the
  catalogue with the missing facts added.
- **Key:** the existing functions the merged change really uses. This is one good answer, not
  the only one, so another function counts as unconfirmed, not as wrong. A script reads them
  from the difference. The literature session also lets a person add functions; that part is
  left out here, because it is an opinion.
- **Safety:** use the function as the answer says and run the pull request's own tests. A
  failure shows a trap. A pass does not show that there is none.

Results of the two kinds are reported apart, because the second key is weaker.

### Scoring

Right 1, "don't know" 0, wrong -4. Answering then pays only above 80% certainty. Always
report the three counts too, because the -4 is a choice. **The user should confirm it.**

### Who is compared

1. Plain search.
2. A coding agent that reads files.
3. The same agent, also allowed to change and run the code.
4. The same agent with the code knowledge.

The third was not asked for, but it is the honest rival. An agent that may run the tests can
make its own key: all 13 basstler groups took 97 seconds here. The code knowledge must
therefore win on time and cost, or where running is slow or impossible, as with robots. All
get the same model, time and token limits, and nobody sees the keys.

### Choosing questions fairly

- Draw from every function the tests run, with a fixed seed. Never pick by hand. Log each
  candidate that is passed over and the stated condition it failed.
- Commit questions first, answers second, keys last.
- Draw enough "nothing changes" cases on purpose. The pilot's coin gave none.
- Tune on the development set: these two commits, this seed. Test on a new seed, later
  commits and a third repository, drawn only after the tool's version is fixed. These 24
  questions are now used up for testing.

## 3. The pilot

Two questions of each of six classes on each repository, 24 in all. The first commit of this
branch holds the questions. The answers were committed next, before any key existed.

| | Right | Wrong | Don't know | Score | Time |
|---|---|---|---|---|---|
| Plain search (`git grep` alone) | 19 | 0 | 5 | 19 | 62 s |
| Reading files (added; not asked for) | 20 | 0 | 4 | 20 | 19 s more |
| Catalogue alone | 6 | 1 | 17 | 2 | 17 s |

The times are the answering agent's clock and say little: they leave out part of its
thinking and all of a person's. `results.json` holds every result.

**By class (right of 4):**

| Class | Search | Reading | Catalogue |
|---|---|---|---|
| Callers | 4 | 4 | 0 |
| Reach | 4 | 4 | 3 |
| Counterfactual | 4 | 4 | 0 |
| Semi-factual | 3 | 3 | 0 |
| Hypothetical change | 1 | 1 | 0 |
| Goal to function | 3 | 4 | 3, and 1 wrong |

**What was hard.**

- Renaming `WrappedField.holds_collection` broke 10 of krrood's 15 groups. The method
  implements an abstract one, so without it the class cannot be built at all. Searching for
  its name shows 7 uses in the sources and misses this. The catalogue holds the needed fact.
  Of the 1,008 tests that failed, 981 never run the method.
- Removing one default from `get_generic_type_parameters` broke 9 groups: 974 tests, 886 of
  which never run it.
- Removing the default of `CitedNames.stale` broke nothing. Nobody could say so with
  confidence.

**Limits.**

- One agent wrote the questions, the tools and all three sets of answers. It had not seen
  the keys, but it knew how questions were drawn. An independent agent must repeat this.
- 24 questions are few. No wrong answer in 19 still allows about 15% wrong.
- All four semi-factual keys came out "no", so "nothing changes" was tested only once.
- basstler's `basstler` and `hub` suites were left out for their running time, and krrood's
  groups that need its generated database layer or missing packages ran in part or not at
  all.

### What the static facts prove

To cover "nothing changes", the recorded runs were compared with what the source alone
proves, for 200 tests drawn by chance and every function that ran.

| Facts | basstler: proven of never run | basstler: false | krrood: proven of never run | krrood: false |
|---|---|---|---|---|
| All imports, as the catalogue lists them | 82.3% | 41 of 4,203 | 29.8% | 569 of 15,744 |
| Imports that run (type-only ones left out) | 82.7% | 41 of 4,203 | 56.5% | 666 of 15,744 |
| Names in the text | 7.3% | 114 of 4,203 | 6.4% | 3 of 15,744 |

"False" means the facts ruled a function out and the test ran it. The files examined point
to three causes: rules found by scanning a package, documentation examples run as tests, and
commands started as programs. No import statement shows any of them.

## 4. The plan

### Facts to add, in order of what the pilot showed

1. **Which functions each test runs.** Recorded, not derived. Not an item yet; nearest is
   `change-evidence/base-head-runner`. It answers influence and semi-factual questions at
   once, but only for changes inside a body.
2. **What a changed name, signature or class makes impossible:** a class left without a
   method it must have, a call left without an argument. The catalogue holds the first half;
   it needs the query.
3. **Calls, resolved.** The catalogue leaves bodies out. Names alone prove almost nothing,
   so calls need their receiver's class. Part of `explicit-code/influence-facts`; take it
   first and alone.
4. **Whether an import is only for type checkers.** One yes or no in the catalogue; it
   nearly doubles what can be proven in krrood.
5. **How code is found without an import:** package scans, entry points, programs. Until
   then "cannot affect" must be "unknown" there.
6. **Hidden inputs:** environment, files, platform, clock.
   `explicit-code/determinism-facts`, these kinds first.

### What each application needs

| Application | Items |
|---|---|
| A | `review-model/shared-definition-catalogue`, `entity-changes`, `review-document`; `change-evidence/evidence-cost`, `base-head-runner`, `flakiness-scores`; `explicit-code/influence-facts` (calls first), `determinism-facts`, `influence-queries` |
| B | `rdr-explanation/rdr-why-answer`; `terminological-knowledge-actions`; `agent-reflection` up to `reflective-agent-evaluation`; `knowledge-directed-expectation/expectations-from-events` and `demo-detects-and-recovers-a-failed-insert`; `eql-planning-robots/montessori-planning-domain` |
| C | `review-model/shared-definition-catalogue`; `explicit-code/question-planner`, single functions first |
| D | `knowledge-actions/terminological-action-model`, `action-replay-proof`, `recipe-registry`, `applicable-recipes`, `migration-runs` |

### What none of them needs now

- **explicit-code:** `explicitness-measures`, `explicitness-ratchet`, `review-document-flows`,
  `standard-entity-questions`, `design-schema`, `pull-request-questions`,
  `action-kind-coverage`, `design-deviation-view`, `question-answer-trace`.
- **knowledge-actions:** `krrood-alignment`, `recipe-first-guard`, `diff-explanation`,
  `recipe-mining`, `structure-recipes`, `value-recipes`, `generic-recipes`,
  `dispatch-recipe`.
- **design-review:** all 14 items.
- **invariants:** all but `invariant-model` and `golden-outputs`, which D's and B's checks
  can use.
- **review-model:** `prose-binding`, `symbol-interdiff`, `comment-anchors`,
  `change-reasons`.
- **eql-counterfactual-episodes:** `state-in-sql-backend` and `state-as-intervention`.

This does not call them worthless. It says that none of these four applications waits for
them. Pausing them is the user's decision.

### Order

1. The recorder and the report for A.
2. The query for missing required methods, the import mark, then resolved calls.
3. Hidden inputs.
4. The benchmark's test set, run by an independent agent.
5. B's planted fault in simulation, on A's "change, run, compare" engine.
6. C, then D.

### First milestone, by 3 January 2027

*For any basstler pull request, one command prints what it can affect, what it cannot as far
as the tests show, and which changed functions no test runs.*

- **By 24 December:** the recorder runs all suites, the two left out included, and its cost
  is known.
- **By 29 December:** the command works on the last 24 merged pull requests.
- **By 3 January:** the user reviews three real pull requests with it, and an independent
  agent answers a new draw of 24 questions with and without it.

### Recommendation

**Lead with A.** Its users exist every day, its first version needs only a recorder and the
catalogue being built, and its engine is the one B needs to test a self-made change. B is
the better story and the better paper, but it waits on at least five unstarted items and a
simulated failure that can be repeated.

**What would change this:**

- Reviewing with the report saves no time on three pull requests. Then drop A as a product
  and keep the engine for B.
- A coding agent that may run tests answers as well and as fast. Then the knowledge matters
  mainly where running is expensive, and B should lead.
- A repeatable failed insertion in simulation exists already. Then start B's smallest
  version beside A.

### Decisions for the user

1. Does A lead?
2. May the recorder become a plan item, ahead of the static influence work?
3. Is a wrong answer worth -4?
4. May the items listed above be paused?
5. Is the simulation sorting track worth an application by 11 February 2027?

### Not checked

- #109 and #112 were not replayed: that history is not in this clone.
- The causes of #352 and #474 were not read. The others come from the pull requests that
  repaired them.
- No robot or simulator was run.
- The IROS date, and the simulator and application path of the sorting track.

## Running it again

```bash
# Two throwaway worktrees; each copy is edited and restored, so use nothing you care about.
# basstler: `uv sync --all-packages` in its copy.
# krrood: an environment with its requirements, and krrood itself uninstalled.
basstler code-catalogue commit <commit> --output <folder>/catalogue.json   # per repository
python pilot.py run basstler <copy> <folder>
python pilot.py draw basstler <copy> <folder> --output questions.json
python pilot.py keys basstler <copy> <folder> --output keys.json
python pilot.py score basstler <copy> <folder> --questions questions.json \
    --keys keys.json --answers answers-search.json --output results.json
python unaffected.py basstler <copy> <folder>
python pull_requests.py <copy> <folder> <folder of comparisons>
```

The scripts use the standard library alone, so that they also run in krrood's environment.
For that reason they read files with the path's own methods, not basstler's `TextFile`,
which `basstler code-rules check` reports. They are not part of any distribution.

| File | Holds |
|---|---|
| `questions.json` | The 24 questions |
| `keys.json` | Their keys, from the second of two complete runs |
| `answers-*.json` | The three sets of answers |
| `results.json` | Results, static proofs and pull requests |
| `run_recorder.py`, `run_reporter.py` | What records a test run |
| `source_edit.py` | The changes made |
| `questions.py`, `pilot.py` | Draw, keys and scores |
