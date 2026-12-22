# Static knowledge: what can code say about itself without being run?

Preparation for a discussion on 22 December 2026. The idea to test: code states enough,
explicitly, that a query can tell what affects what. Running is one way to check, not the
basis.

- **Measured commits:** basstler `11038acd`, and krrood in
  `AbdelrhmanBassiouny/cognitive_robot_abstract_machine` at `d2043a04`, as in
  [the pilot](../code-questions/README.md).
- **Pull request #486** at `a5f2e37a`, merged in a throwaway copy with `main` at the time.

## Summary

1. **Asking code what affects what is not new.** Slicing, CodeQL, type checkers and Infer do
   it, most of them better than we could.
2. **One model of world, actions and program is not new as a claim either.** The CRAM paper
   (2023) states it. krrood already asks `do()` questions about learned models in EQL.
3. **What looks open** is the join: a robot failure followed into the ordinary code and its
   constants, a what-if answered there, and each answer marked proven, estimated or unknown,
   scored against keys made by running. I found nobody doing all of it. My search was short.
4. **The test does not favour static facts on easy questions.** Plain search: 11 right, 0
   wrong, 1 "don't know". Static facts: 10 right, 1 wrong, 1 "don't know".
5. **On #486 they do.** Constructor arguments name exactly the 8 tests that break. An
   ordinary type checker names both faulty lines too, once the base class says it makes
   dataclasses.
6. **Ranges prove little about contact.** On one release, geometry proved success for 2% of
   simulated drops. It was right each time, and silent on the rest.

## 1. What is known, what is new

### What others already do

| Field | What it answers | Compared with us |
|---|---|---|
| Program slicing, dependence graphs | Which statements can affect this value | Settled theory since the 1980s. Use it. |
| Call graphs for Python | Who calls whom | PyCG reports about 99.2% precision and 69.9% recall [1]. So about three calls in ten are missed. |
| Change impact, test selection | Which tests a change needs | Static selection for Java missed tests; reflection was the only cause found [2]. |
| Learned test selection | How likely a test fails | Facebook: half the cost, over 99.9% of faulty changes still reported [3]. We lack that history. |
| Abstract interpretation | Ranges a value cannot leave | Mature for C and numbers. Little for ordinary Python with numpy and meshes. |
| Effect systems | What a function touches | Strong where the language enforces it. Python does not. |
| Symbolic execution | Which inputs reach a branch | Strong on small numeric code, weak on loops and libraries. |
| Code query systems | Any of these, as queries | CodeQL stores syntax, data flow and control flow as a database [4]. Better than our reader in every way for code alone. |
| Separation logic | Memory errors, per procedure | Infer comments on every change at Facebook, and reuses summaries of unchanged code [5]. |
| Probabilistic program analysis | How often a condition holds | DiSE (2026) combines symbolic proof and sampling, with a guaranteed error bound [6]. This is "proven or estimated" already, for one program and a known input distribution. |
| Probabilities over static facts | Which alarm is real | Bingo turns the derivation of alarms into a Bayesian network and learns from the user's labels [7]. |
| Causal models of programs | How strongly one part affects another | CPDA learns it by changing and running the program [8]. Icard treats programs as causal models in theory [9]. |
| Causal models of robot failure | Why it failed, what would have worked | Diehl and Ramirez-Amaro learn a causal network from simulation [10]. Vasantakumaar, Schierenbeck and Beetz correct a rejected action through a causal circuit [11]. |
| Models of the robot's own software | Which component did what | The CRAM paper [12] and the introspection ontology MOI [13]. HAROS extracts models of ROS systems from source [14]. |

Rows without a source are general knowledge; I looked nothing up for them.

### The claim, tested

> The new part could be one explicit, queryable model for a robot's world, its actions and
> its own program, in one query language, with counterfactual questions over all three, where
> every answer is proven, estimated with a probability, or honestly unknown.

**As written it is too broad.** Piece by piece:

| Piece | Verdict | Why |
|---|---|---|
| One model of world, actions and program | **Not new** | [12] says the environment, the robot's body, its data structures, its processes and "the control program itself" are formalized in one ontology, for introspection. |
| One query language | **Partly there, in krrood** | EQL queries objects, plans and probabilistic models. It does not query function bodies. |
| Counterfactuals over world and actions | **Already there** | EQL has `Cause` and `causes_effect` (`krrood-eql/.../operators/causal.py`). `coraplex/plans/failure_diagnosis/counterfactual.py` retries a stalled task in a copy of the world. |
| Counterfactuals over the program | **Known alone, missing here** | Mutation testing and [8] do it by running. No code found here asks it. |
| Proven or estimated | **Known alone** | [6] does both for one program. |
| The three together, reaching from a failure into plain code and its constants | **Not found** | The diagnosis stops at the plan. In [12] the program is a plan language made for inspection; in our robots much of the behaviour sits in ordinary Python functions and default values. |

**A claim I would defend:** *a robot follows its own failure from the world, through the
action, into the ordinary code and the constant it rested on, asks what another value would
have done, and says for each step whether the answer is proven, estimated or unknown. The
answers are scored against keys made by running.*

Two parts of it must be earned:

- **The label must be calibrated.** "Proven" must never be wrong, and "80%" must be right
  about 80% of the time. That can be measured, and a coding agent can be measured with it.
- **The join must pay.** It must find causes that a coding agent with the log and the code
  does not.

## 2. What must be stated, derived or run

| Question class | Plain Python gives | A tool derives | The author must write | Only running or learning gives |
|---|---|---|---|---|
| Influence: what can F affect? | Names, imports, types | Calls with receivers, fields read and written, exceptions, what is touched outside | What is loaded by scan, by name or as a program | Which of the possible paths really happens |
| Counterfactual: this line differs, does T pass? | The code | A path from F to T, or none | The contract: what T relies on | The outcome, wherever a path exists |
| Semi-factual: T stays the same whatever F does | Nothing directly | No path: proven, if nothing is unresolved on the way | That scans and plug-ins are complete | A record that T never runs F |
| What-if change: F renamed, a parameter required | Signatures | Calls left without an argument, classes left without a required method | That a base class makes dataclasses, or loads its subclasses | Breaks that go through data files |
| Goal to function | Types, docstrings | Candidates by type and by what they call | Units, frames, what the result leaves out | That it gives the wanted result |
| Continuous outcome: does the piece fall in? | Default values | Ranges, and which inputs do not matter | Tolerances, units, where a number comes from | Contact, sensor noise, the arm's error |

**Rule of thumb:** derive what can be derived. Ask the author only for meaning: units,
tolerances, assumptions, and how code is found without an import.

The robot side already works this way. Each node of a plan declares what it reads and changes
(`cramph.world_access.WorldAccess`), and causal edges are drawn from that. Ordinary functions
have no such declaration.

## 3. Continuous numbers: letting a piece go

`ShapeSortingPlan.release_pose_over`, in
`coraplex/demos/coraplex_tracy_montessori_demo/demo.py`, says where the robot lets go of a
piece: over the hole's middle, `release_height = 0.01` metres above the lid.

### What the source proves

- The height changes only the target's `z`. **A sideways miss cannot come from
  `release_height` through the commanded pose**, for any value of it.
- The piece's bottom is commanded exactly `release_height` above the lid.
- The cube is 30 mm, the square hole 32 mm (read off the mesh). So it has 1 mm on each side.
- A centred, level cube fits up to a turn of 3.96 degrees.
- With the physics of free fall added: it drifts less than 1 mm if it moves sideways slower
  than 22 mm/s when released from 10 mm, or 31 mm/s from 5 mm.

### What it cannot prove

How far off the arm is, how the fingers let go, and what happens once the piece touches the
lid. None of these is in the source.

### A small simulation

`release_study.py`: one cube, one hole, no robot, in MuJoCo with the demo's contact settings.
Releases have six inputs. Their spread is **my guess** (1.5 mm, 3 degrees, 20 mm/s), so the
rates say nothing about Tracy.

| | Result |
|---|---|
| Time per drop | 2 ms |
| Drops where geometry proves a fit | 89 of 4,000 (2%); all 89 fell through |
| Drops where it proves nothing | 3,911; 21% fell through anyway |
| Fell through from 5 mm / 10 mm | 24% / 27% of 1,500 paired drops each |

So the proof was never wrong and nearly always silent. And the obvious repair, a lower
release, did not help here.

A grid of ten values for each of the six inputs is a million drops: about 35 minutes for this
toy, on one core. With a whole robot each trial costs far more; I did not measure it.

### What expert knowledge adds

The expert's sentence is: "what matters is the clearance left when the piece reaches the
lid". Given that number, a model learns from far fewer trials.

| Trials | Tree on the six raw inputs | Logistic model on their sizes | Told the clearance |
|---|---|---|---|
| 10 | 69% | 75% | 77% |
| 30 | 67% | 75% | 79% |
| 100 | 71% | 77% | 81% |
| 300 | 75% | 78% | 82% |
| 1,000 | 79% | 79% | 83% |

Share of 2,000 unseen drops predicted correctly, mean of 30 repeats (29 for 10 trials).
Always saying "it misses" scores 76%, so all gains are small. Told the clearance, 30 trials
do as well as 1,000 without it.

**The user is right here:** ranges first, then a learned model shaped by an expert, and
simulation to supply the few trials it needs. krrood has most of the parts:
`krrood.parametrization.trials`, probabilistic circuits, and EQL over both. What is missing
is the link from `release_height` in the source to the variable in the model.

## 4. Where the idea is weak

1. **Dynamic Python.** 2% of basstler's facts and 10% of krrood's are uses of a value whose
   type is unknown. (krrood was read without its libraries, which adds to that.) The gaps sit
   where it matters: package scans, plug-ins, programs started by name, data files.
2. **"May" is not "does".** A static path says something *can* happen. My one wrong answer
   came from reading it as "does".
3. **Precision has a price, and continuous values make it worse.** Section 3: 2% proven.
4. **Writing things explicitly costs effort**, and a statement nobody checks goes stale and
   then misleads. Only ask for what a checker or a query uses.
5. **A coding agent with search does as well on ordinary questions.** It answered 11 of 12
   here. Other studies agree in part: a language server cost *more* tokens for finding a
   named symbol, and gave exact references where search gave 76% precision [15]. Light static
   structure improved finding the right function by 2.2 points and halved the variation
   between runs [16].
6. **Running is sometimes cheap, but less often than I first thought.** Two full runs of 13
   basstler groups, 3,059 tests, took under two and a half minutes together. That leaves out
   the two slowest groups. The session building the run-based tool reports 24 minutes for one
   full trial of #486 with all suites. That supports the user. For a robot it holds even more.

## 5. The test

Twelve questions, one of each class per repository, drawn with the pilot's generator and a
new seed (`second_draw.py`). The commits on this branch show the order: the questions with
the reader of bodies, then the answers by search, then the answers by static facts, then the
keys.

| | Right | Wrong | Don't know | Score (wrong is -4) |
|---|---|---|---|---|
| Plain search | 11 | 0 | 1 | 11 |
| Static facts | 10 | 1 | 1 | 6 |

| Question | Search | Static | Fact that settled it |
|---|---|---|---|
| Who calls `PlanVersion.manifest_content` | right | right | calls with resolved receivers |
| Which groups run `PlanSave.stage` | right | right | the same |
| `GitHubPost.from_markdown` with a condition reversed | right | **don't know** | none: the facts hold no conditions |
| Does a test depend on `merge_base`? | right | right | calls, with fixtures as calls |
| `PackageBoundaryChecker.violations` renamed | don't know | **wrong** | class hierarchy, constructor calls, entry points |
| Which function splits this address | right | right | signature and calls |
| Who calls `MatchAssembler._where_block` | right | right | calls with resolved receivers |
| Which groups run `_alternative_parent` | right | right | the same |
| `_order_layers_barycentric` with one number changed | right | right | fields read and written |
| Does a test depend on `may_be_called_positionally`? | right | right | no path |
| A default removed from `attribute_modifier` | right | right | arguments given at calls |
| Which function gives `'None'` and `'False'` | right | right | signature and calls |

**The wrong answer.** Without `violations` the class cannot be built. I said that `core`,
`notes`, `plan` and `rules` break, because all four load the package that lists the rules.
Only `rules` broke. The rule modules are found by a package scan, inside a function that only
tests of `rules` reach. The facts did hold that scan and who reaches it. I joined them
wrongly. That the right query would have answered is hindsight, not a result.

**What the static facts gave beyond a right answer.** For the two "nothing changes"
questions with no path or a complete call, they give a reason that covers every body or every
caller. Search gives a reader's confidence.

### Pull request #486

It makes the commit of `RestReview` required. `main` meanwhile gained tests that build a
`RestReview` without it. Each side passes alone.

- **Run:** merged with `main` (one unrelated conflict resolved by keeping both sides), exactly
  8 tests of `test_owner_words.py` fail that passed before. One other test of `notes`,
  `test_printing_the_status_with_record_keeps_the_plugin_for_the_site`, fails here on `main`
  as well.
- **The fact that finds it:** *constructor arguments*, joined with the required fields. Two
  constructions give `author, state, body, submitted_at` and no commit. Following calls from
  those two places gives 8 tests, the same 8.
- **A type checker finds it too, after one statement.** Today mypy reports 12 false errors in
  that file: `ValidatedJSONModel` turns its subclasses into dataclasses in a hook, and nothing
  tells the checker. With `typing.dataclass_transform` on that one class, mypy reports nothing
  on `main`, and exactly the two faulty lines on the merge.

This is the best evidence *for* the user's idea in this study: one explicit statement turned
an invisible break into a proven one. It also shows that we need not build the prover.

The check must read the merge with `main`. On either branch alone there is nothing to find.

### Which kinds of change need knowledge from the source

The session building the run-based tool (branch `experiment/change-impact`, `988405fd`) looked
at the last 24 merged pull requests that change source functions. By its report, a record of
which functions each test runs hardly narrows them: a full trial still selects a median of
5,610 of 5,618 tests. Each of the 24 also changes something such a record cannot answer for.
Those numbers are its own; they are not written up on that branch and I did not repeat them.

| Kind of change | Pull requests of 24 | Fact that would name the affected code |
|---|---|---|
| Class fields or bases | 19 | Constructor arguments, fields read and written, class hierarchy. Shown on #486. |
| Methods added or removed | 15 | Class hierarchy with calls. Not shown; my one wrong answer was close to this kind. |
| Code outside functions | 13 | Partly: who reads a module's value. Not what loading the module sets off. |
| Removed or renamed | 11 | Calls, mentions and imports |
| Signatures | 10 | Arguments given at calls. One question, right. |

So static facts fit four of the five kinds, and the fifth in part. This is what the facts
hold, not a measurement: they were not run on the 24 pull requests. That is the next test
worth doing.

### Limits of the test

- One agent wrote the reader of facts, both sets of answers and this text. It answered by
  search first, so the static answers were not independent of those.
- It knew what this environment lacks, from a trial run of six krrood groups before the draw.
  It used that for `_alternative_parent`, in both sets.
- The search answers used `git grep` with surrounding lines and short looks at the files it
  pointed to. That is closer to the pilot's "reading" than to its "search".
- 12 questions are few. The difference between 11 and 10 means nothing.
- basstler's `basstler` and `hub` groups were left out, and krrood's groups that need a
  compiled library or its database fixtures ran in part, as in the pilot.

## 6. Where I disagree

**With the user**

- *"Everything explicit"* is too much. Most influence can be derived. Ask authors for meaning
  only.
- *Not basing the approach on running* is right for answering, wrong for judging. Without keys
  made by running, nobody can tell a good answer from a confident one.
- *Leading with "What can this change break?"* is right for use, wrong for pioneering. Others
  own that field. Its best first step here is a type checker, not our own analysis.

**With the claim I was given:** see section 1. Two of its parts are this group's own earlier
work.

**Proposal.** Keep the basstler question small: one statement on the base class, a type
checker on the merge, existing tools. Put the research into one robot failure:
`release_height`, from the missed hole to the line of code and back.

## 7. Questions to discuss

1. Is the pioneering part the robot that follows its failure into its own code? Then the
   basstler question becomes a small tool, not the lead.
2. What should "proven" be allowed to assume: rigid bodies, no `getattr`, complete scans?
3. Which facts would you accept writing by hand? My list: units, tolerances, where a number
   comes from.
4. Who is the expert for the release, and in what form do they say it: a rule, a range, or a
   distribution?
5. What result would make you drop this? Mine: a coding agent with the log and the code finds
   the planted cause as often.

## Not checked

- No robot or full simulation was run. The cost of one full trial is unknown.
- Whether the arm's real error is near my guess.
- Whether `dataclass_transform` suits the rest of basstler: only one test file was checked.
- The literature search was one short pass. "Not found" is not "does not exist".
- MOI's full text could not be opened.

## Sources

*Read in part* means the abstract and the passages used. *Summary* means a search result's
summary only.

1. PyCG, Salis et al., 2021. <https://arxiv.org/abs/2103.00587>. Read in part.
2. Reflection-aware static test selection, Shi et al., 2019.
   <https://2019.splashcon.org/details/splash-2019-oopsla/68/Reflection-Aware-Static-Regression-Test-Selection>.
   Summary.
3. Predictive Test Selection, Machalica et al., 2018. <https://arxiv.org/abs/1810.05286>.
   Summary.
4. About CodeQL. <https://codeql.github.com/docs/codeql-overview/about-codeql>. Summary.
5. Moving Fast with Software Verification, Calcagno et al., 2015.
   <https://research.facebook.com/file/892640211665108/publication00124_download0001.pdf>.
   Summary.
6. How Often Does Your Program Fail?, Ray and Thakkar, 2026.
   <https://arxiv.org/abs/2609.20037>. Read in part.
7. User-Guided Program Reasoning Using Bayesian Inference (Bingo), 2018.
   <https://www.cis.upenn.edu/~mhnaik/papers/pldi18a.pdf>. Summary.
8. Causal Program Dependence Analysis, Lee et al., 2021. <https://arxiv.org/abs/2104.09107>.
   Read in part.
9. From Programs to Causal Models, Icard, 2017. <https://web.stanford.edu/~icard/ac2017.pdf>.
   Summary.
10. Why Did I Fail?, Diehl and Ramirez-Amaro, 2022. <https://arxiv.org/abs/2204.04483>.
    Summary.
11. Interventional Causal Circuits for Safe Robot Action Testing and Failure Recovery,
    Vasantakumaar, Schierenbeck and Beetz, 2026. <https://arxiv.org/abs/2607.14826>. Read in
    part.
12. The CRAM Cognitive Architecture, 2023. <https://arxiv.org/abs/2304.14119>. Read in part.
13. Towards an Ontology for Robot Introspection and Metacognition (MOI), Nolte et al., 2023.
    <https://ebooks.iospress.nl/doi/10.3233/FAIA231137>. Summary.
14. The High-Assurance ROS Framework (HAROS), 2021. <https://arxiv.org/abs/2103.01603>.
    Summary.
15. Does a Language Server Save Tokens for Coding Agents?, Xu, 2026.
    <https://arxiv.org/abs/2608.13568>. Read in part.
16. How Much Static Structure Do Code Agents Need?, Lin et al., 2026.
    <https://arxiv.org/abs/2606.26979>. Read in part.

## Files

| File | Holds |
|---|---|
| `questions.json`, `keys.json` | The 12 questions and their keys |
| `answers-search.json`, `answers-static.json` | Both sets of answers, with reasons |
| `results-search.json`, `results-static.json` | Their scores |
| `second_draw.py` | The pilot's steps with the new seed |
| `body_facts.py` | Reads the facts, about two minutes per repository |
| `ask.py` | Queries them |
| `release_study.py` | The numbers of section 3 |

`body_facts.py` needs a mypy installed from source (`--no-binary mypy`), because the compiled
one cannot be extended. After the test it was reformatted and one helper rewritten; it gives
the same facts. The scripts belong to no distribution, and like the pilot's they do not
follow every code rule.
