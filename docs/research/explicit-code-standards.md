---
orphan: true
---

# What the literature on good code can give explicit code

Research of 2026-12-21, measured on basstler `11038acd`. The question: which standards from books and papers
make Python code easier to *ask questions of*, so that a change is explained, checked and planned by tools
instead of read line by line? It extends the design-review research on the personal-notes branch, which covers
design metrics, refactoring and code query tools, and does not repeat it.

Nothing was built. The scripts behind the numbers were thrown away; each number says how it was counted.

## 1. The short answer

- **Words find the functions; signatures hide the traps.** I tried three merged pull requests and one example by
  hand. Wherever functions for the work existed, searching names and docstrings led to them. Each goal also had
  a trap that names, types and docstrings did not settle.
- **The missing facts are few and of the same kinds**: what a function touches outside the program, what it does
  when that fails, and which cases its result leaves in or out.
- **Two of these a tool can read from the code.** The author would write nothing new.
- **Contracts on every function are not worth it here.** The tools that check them prove little of ordinary
  Python, by their own documentation.
- **The books mostly agree with `AGENTS.md`, and mostly rest on opinion.** Little in them is both new and
  checkable.

## 2. How the evidence is marked

- **[read]**: I opened the source and read the part I rely on; section 9 says which part.
- **[abstract]**: I read only its abstract.
- **[memory]**: I did not open it. This holds for all the books. Nothing marked this way is used as evidence.
- **[measured here]**: counted on this repository for this research.

## 3. Recommendations

Ranked by how much reading or risk they take off the user against what they cost to build and to follow.
Items are named `plan/item`. **Decision** marks what only the user can settle.

| # | Recommendation | Plan item | Decision |
|---|---|---|---|
| 1 | Test "state a goal, get the functions" on 20 merged pull requests | new, before `explicit-code/question-planner` | |
| 2 | Record what each function touches outside, and what it does when that fails | `explicit-code/determinism-facts`, split and brought forward | |
| 3 | List the functions that ask the outside world the same question | `design-review/duplication-detectors` | |
| 4 | Check that the annotations are true | new, with `invariants/ratchet-invariants` | new development dependency |
| 5 | Make "answer or refusal" two types instead of two optional fields | `knowledge-actions/value-recipes` | a rule in `AGENTS.md`, if wanted |
| 6 | Find a text or number named like a class that exists | `design-review/type-precision-detectors` | |
| 7 | Show which edge cases tests pin, and which nothing pins | `explicit-code/standard-entity-questions` | |
| 8 | Answer "why does this exist?" from the pull request that added it | `explicit-code/standard-entity-questions` | |
| 9 | State a pull request's goal in four lines a tool can read | `explicit-code/pull-request-questions` | a format people maintain |
| 10 | One property test for each pair that undoes itself | new, beside `change-evidence` | new test dependency |

### 3.1 Test "state a goal, get the functions" on 20 merged pull requests

**What.** The smallest experiment that shows the idea on real code. For each of 20 merged pull requests, take the
title as the goal and the commit before it as the code. Ask for the existing functions that achieve the goal.
Compare with the functions the merged change calls.

**Principle and source.** Component-based synthesis: from a goal's types, search a graph of functions for a chain
([SyPet](https://www.cs.utexas.edu/~isil/sypet-popl17.pdf) [read]). SyPet needs a test per goal to reject wrong
chains that type-check, so types alone are not expected to be enough.

**Why it could pay.** Coding agents often write again what exists. In a benchmark of 75 chains of tasks, listing each
earlier function's module, name, signature, result and behaviour raised reuse of the agent's own code from 30.0% to
67.8%. Giving the full source did not: 29.2%
([RepoReuse](https://arxiv.org/abs/2609.35357) [read]). The authors warn that the list also told the agent to
reuse, so the two causes are mixed. The list also *lowered* recall of repository code it did not cover, from 55.5% to
35.1%: a partial catalogue can make an agent stop looking.

**Four ways of answering, compared on the same goals:**

| Way | What it sees |
|---|---|
| A. Text search | names and docstrings, ranked by a fixed formula, no agent |
| B. Agent with `grep` | the repository, as today |
| C. Agent with the catalogue | names, signatures, types and docstrings only |
| D. As C, plus recommendation 2's facts, filled in by hand for the candidates | what a function touches and how it fails |

**Before and after.**

```python
# Before: the goal is a sentence, the answer is a search through files.
"Check the staged files when the rules check is given no paths"

# After: the answer is a list of functions, and what is still unknown.
StagedLines.lines_by_file   # dict[Path, set[int]]; unknown: does it hold deleted files?
CodeRulesCheck.violations   # takes the paths
```

**How to measure.**

- Truth: the functions that exist before the change and that its source newly calls, read from the diff by a script.
  A person adds functions that answer the same question and were passed over.
- Score: the share of them among the first ten answers; the number of harmful picks; whether "no function does this"
  is said when it is true; how much was read.
- Go on if C finds more than B, or as much with less reading, and D removes harmful picks. If A does as well as C, a
  search box is enough and no planner is needed.
- Draw the 20 at random, before looking, and write each answer down before opening the diff.

**Main reason it could fail.** Titles are written after the work and may name the function. Leave out goals whose title
does.

### 3.2 Record what each function touches outside, and what it does when that fails

**What.** For each function, two facts read from its body: what it reads or changes outside the program, and what a
caller gets when that fails (an exception, `None`, an empty result, `False`). *Where* it acts is part of the fact:
this clone, the remote, GitHub, the disk.

**Principle and source.** Effect systems [memory];
[command-query separation](https://martinfowler.com/bliki/CommandQuerySeparation.html) [read]: a method either
answers or changes something. For choosing a service by machine,
[OWL-S](https://www.w3.org/submissions/OWL-S/) [read] asks for inputs, outputs, preconditions and effects; a Python
signature gives only the first two. Python's `deal` already uses such markers (`network`, `read`, `write`, `time`,
`random`) and asks each caller to repeat those of what it calls
([deal, side effects](https://github.com/life4/deal/blob/master/docs/basic/side-effects.md) [read]).

**What a tool would answer.** "Which functions change the remote?", "Which return an empty answer when the network is
down?"

**Before and after.** Three functions of the commit before #413 answer "does the remote have this branch?":

```python
# Before: three signatures that look interchangeable.
RemoteBranch.exists(self) -> bool
ProjectCheckout.branch_is_published(self, branch: str, remote: str) -> bool
CurrentCheckout.published_branches(cls, *, git, remote: str, branches: list[str]) -> list[str]

# After: what the catalogue adds. Nobody writes it.
# exists               reads the remote; unreachable -> False
# branch_is_published  reads the remote; unreachable -> raises CalledProcessError
# published_branches   reads the remote; unreachable -> raises GitCommandFailed
# RemoteBranch.delete  changes the remote
```

**Plan item.** `explicit-code/determinism-facts`. It waits for `influence-facts`, a harder analysis. A function's own
calls to `subprocess`, git, GitHub, the clock and the disk do not need it; split those off and do them first.

**How to measure.** On 50 functions drawn at random, compare the facts with a reading of the body: how many are right,
wrong and unknown. A wrong fact is worse than an unknown one.

**Main reason it could fail.** Most calls go through an object whose class must be inferred, such as `self.git.run`.
Where that fails, "unknown" spreads to every caller. The catalogue records no calls yet, so this needs that first.

### 3.3 List the functions that ask the outside world the same question

**What.** Group functions by the git command and options, the REST path or the GraphQL document they send. A group of
two or more is a list to read once, and a new member of a group is a finding on the pull request that adds it.

**Principle and source.** "Don't repeat yourself" (*The Pragmatic Programmer* [memory]), already in `AGENTS.md`. The
design-review research found no reliable detector for the same computation written differently. Two functions that send
the same question outside are a part of that problem which a script can decide.

**Before and after.** #413 asked git once more, by hand:

```python
# Before: a fourth way of asking, in the same distribution as published_branches.
listed = self.git.attempt("ls-remote", "--exit-code", "--heads", remote, f"refs/heads/{branch}")

# After: the finding on that pull request.
# "ls-remote --heads" is already asked by RemoteBranch.exists,
# ProjectCheckout.branch_is_published and CurrentCheckout.published_branches.
```

A fourth may have been right: #413 keeps the ref when the remote cannot be reached, and none of the three says "I could
not ask" without raising. The finding is that nobody could see the choice.

**Size.** [measured here] 89 functions run a git command a script can read. They make 75 different combinations of
command and options, and 21 of those are asked by two or more functions. I read the list, not the functions, except
for the group above. Matching options exactly missed #413's own call, which adds `--exit-code`: group by command
first.

**How to measure.** Read the 21 groups once and label each: merge, keep, or unrelated. Ship it if at least half lead
to a merge or a clearer name.

**Main reason it could fail.** The same command can serve different purposes. `git show` reads any file, so its seven
functions are not one question.

### 3.4 Check that the annotations are true

**What.** Run a type checker, record the number of errors, and let it only fall. `ruff` requires an annotation on every
parameter and result, but nothing checks that it is right. The catalogue and every planner take it as fact.

**Principle and source.** Types as checked documentation. Of the past defects one study replayed in 210 Python
projects, mypy would have caught 15%
([Khan et al.](https://rebels.cs.uwaterloo.ca/papers/tse2021_khan.pdf) [abstract]).

**What it shows today.** [measured here] Pyright 1.1.414 with its defaults on six packages (`git`, `stack`, `plan`,
`rules`, `review-triage`, `github`; 238 files):

| Step | Errors |
|---|---|
| As it is | 463 |
| After one changed annotation in `classproperty` | 213 |
| After also declaring `ValidatedJSONModel` with `typing.dataclass_transform` | 118 |

Of the 118, 69 mention `None`: a value that may be missing where the code says it cannot be. I read a sample, not all;
some are false.

**Before and after.**

```python
# Before: Pyright cannot see that the decorated function receives the class itself.
def __init__(self, accessor: Callable[[type], Any]) -> None: ...

# After: 250 errors fewer.
def __init__(self, accessor: Callable[[Any], Any]) -> None: ...
```

**Decision.** A development dependency. `review-triage-stack/pyrefly-receivers` already plans Pyrefly; using that one
adds none. These counts are Pyright's, and Pyrefly's will differ.

**How to measure.** Read the first 40 remaining errors: real defect, wrong annotation, or false alarm. Keep it if under
one in ten is a false alarm after the two declarations.

**Main reason it could fail.** The remaining errors get silenced instead of fixed. Count the silencing comments too.

### 3.5 Make "answer or refusal" two types instead of two optional fields

**What.** Where one field is `None` exactly when another is filled, split the class in two. Then a reader, a type
checker and a planner all see that there are two cases.

**Principle and source.** "Make illegal states unrepresentable"
([Minsky](https://blog.janestreet.com/effective-ml-revisited/) [read]); "parse, don't validate"
([King](https://lexi-lambda.github.io/blog/2019/11/05/parse-don-t-validate/) [read]): keep what a check learned in the
type. Both are expert opinion. `AGENTS.md` already asks for parsing at the boundary; it does not name this case.

**Before and after.** From basstler, shortened:

```python
# Before: nothing stops both being set, or neither, and `result` can be anything.
@dataclass(frozen=True)
class AttemptedGraphQLRequest:
    result: Any = None               # "None when it was refused"
    refusals: tuple[str, ...] = ()   # "empty when it answered"

# After
@dataclass(frozen=True)
class GraphQLAnswer[Result]:
    result: Result

@dataclass(frozen=True)
class GraphQLRefusal:
    messages: tuple[str, ...]
```

**What a tool would check.** A class with a field documented "`None` when ..." beside one documented "empty when ..." or
"`None` when ...". [measured here] 51 classes have two or more optional fields. Of the 276 functions that may
return `None`, 206 say when in words that a pattern finds, so the knowledge is there but only as prose.

**How to measure.** Label the 51 classes by hand. Convert one, and count the type checker's `None` errors and the
`is None` checks before and after.

**Main reason it could fail.** Every caller must handle two types, which can read heavier than one `if`. Convert only
where several callers forget the check.

### 3.6 Find a text or number named like a class that exists

**What.** Report a parameter or field typed `str` or `int` whose name is exactly the name of a project class, such as
`branch: str` beside `Branch`. `AGENTS.md` already forbids it; nothing checks it.

**Principle and source.** Value objects and one shared language (*Domain-Driven Design* [memory]). The strongest
evidence is for tools, not people. A synthesizer for web APIs solved 4 of 32 tasks when every text had the same type and
29 of 32 when texts had types by meaning
([APIphany](https://arxiv.org/abs/2203.16697) [read]). Too fine a split did as badly: 5 of 32, because no function
could use another's result.

**Before and after.**

```python
# Before: a planner may pass any text: a path, a branch, a remote.
def file_at(self, commit: str, path: str | PurePath) -> str | None: ...

# After
def file_at(self, commit: GitCommit, path: str | PurePath) -> str | None: ...
```

**Size.** [measured here] 211 hits on basstler: `branch` 58, `remote` 29, `commit` 25, `pull_request_number` 18,
`repository` 14. I judged 30, drawn at random, from their signatures alone, and looked at the body of none: 19 break
the rule as written, 4 are arguments of what look like command lines, which arrive as text, and 7 are false alarms
(`pull_request_number: int` is what the rule asks for). That a hit breaks the rule does not make it worth changing.
The earlier experiment on six rules found most of its hits were not.

**How to measure.** Drop classes that only wrap one primitive for a payload, then label 30 fresh hits *useful*, *not
worth it* or *false alarm*, as that experiment did. Ship only above half useful.

**Main reason it could fail.** The fix reaches every caller. Apply it to new code, and to git's functions first.

### 3.7 Show which edge cases tests pin, and which nothing pins

**What.** For a function that returns a collection or may return nothing, answer: which tests call it, and which cases do
they fix - empty, missing, deleted, unreachable? Where none does, say so.

**Principle and source.** Postconditions (Meyer's design by contract [memory]), stated by example. In a study with
less common Python libraries, example code helped generation more than descriptions or parameter lists did
([study of API documentation](https://arxiv.org/abs/2503.15231) [abstract]). In 100 collected misuses of APIs, a
missing condition was the most common fault (48), ahead of a missing call (30) and missing exception handling (10)
([Amann et al.](https://arxiv.org/abs/1712.00242) [read]).

**Before and after.** `StagedLines.lines_by_file` promises "the lines the staged change adds or changes, by the staged file
they are in". It also holds deleted files, so checking its files would open one that is gone. #478 had to add a filter.

```python
# Before: the docstring reads as if deleted files were left out.
# After: the answer beside the function.
# pinned:  a moved file keeps its committed lines (test_code_a_staged_move_carries_over_...)
# nothing pins: a deleted file
```

**How to measure.** Take the functions the 20 goals of recommendation 1 use. Count how often the missing edge caused a
wrong plan, and how often a test already held the answer.

**Main reason it could fail.** Which edges matter is a judgement. A tool that lists every untested case is noise, so
start with one: a collection that may hold things that no longer exist.

### 3.8 Answer "why does this exist?" from the pull request that added it

**What.** Link each definition to the pull request that added it, that pull request's title, and the plan item behind it.
The catalogue already compares two commits, so running it over the merges gives the link. Nobody writes anything.
Searching those titles also finds functions by the goal they were built for, not only by their own words.

**Principle and source.** Traceability from requirement to code. In a controlled experiment with 71 people, those with
links from requirement to code were 24% faster on average and gave 50% more correct solutions
([Mäder and Egyed](https://dl.gi.de/items/690677a5-bbad-45af-8843-2380ea5ee92f/full) [abstract]). Those links were
prepared by hand; links read from history may be worse.

**Before and after.**

```python
# Before: the docstring says what it does.
def drop_stale_tracking_reference(self, branch: str, previous_tip: str, base_tip: str) -> str: ...

# After: the answer to "why does this exist?"
# added by #413 "Drop a session branch's stale tracking ref when fast-forwarding it"
```

**How to measure.** Ask why 20 functions exist. Count how often the title alone answers.

**Main reason it could fail.** Large pull requests and moved files: a title such as "Split the package" explains nothing.
Follow a move to the change before it.

### 3.9 State a pull request's goal in four lines a tool can read

**What.** Four lines in the pull request's description: what is at hand, what is wanted, what may change, and what must
stay as it is.

**Principle and source.** Specifications as preconditions and effects, as OWL-S and krrood's knowledge actions have them.
In two of the four goals tried by hand, a part of the doubt was in the *goal*, not the code.

**Before and after.**

```text
Before: Drop a session branch's stale tracking ref when fast-forwarding it

After:  At hand:      the branch, its tip before the move, the base's tip
        Wanted:       no tracking ref left for a branch the remote does not have
        May change:   refs/remotes/<fork>/<branch> in this clone
        Must stay:    any ref holding a commit the base lacks; everything on the remote
```

**Decision.** A format people maintain. Try it inside recommendation 1 first: write the four lines for half of the 20
goals and see whether the answers improve. Drop it if they do not.

**Main reason it could fail.** Written after the code, the lines describe the code. They help only if written first.

### 3.10 One property test for each pair that undoes itself

**What.** Basstler has operations that must restore exactly what they started from: a fix and the action that reverses it,
a templated post written and read back, a payload parsed and written. State each as one property and let a tool
generate the inputs.

**Principle and source.** Property-based testing. In interviews with 30 experienced users at one company, 18 said the
properties help code review, as a short statement of what the code does; one dreaded "10,000 lines of tests".
16 said writing the properties slowed them down
([Goldstein et al.](https://andrewhead.info/assets/pdf/pbt-in-practice.pdf) [read]). These were chosen users of the
method, so this is experience, not proof.

**Before and after.**

```python
# Before: one example each.
def test_the_reversing_action_restores_the_module(example): ...

# After: one sentence for every module.
@given(python_modules())
def test_reversing_a_fix_restores_the_module(module):
    applied = fixer.fix_module(module)
    assert applied.reverse() == module.code
```

(The names are illustrative.)

**Decision.** `hypothesis` as a test dependency.

**How to measure.** Write three. Keep them if they find a defect the examples missed, or replace enough examples to shorten
the review.

**Main reason it could fail.** Generating valid Python modules is hard. Start from the files of this repository as inputs.

## 4. The goals tried by hand

### How

The goals are three merged pull requests and the example the research brief gave. For each merged one I read the catalogue of the commit
*before* it, and only names, signatures, types and docstrings. I wrote the answer down, closed it, then opened the
code. I had read the titles and the size of the changes, not their files. A title often says where the change goes,
which makes this easier than real work. One reader, four goals: this shows which facts are missing, not how often.

### The example: "list the files a pull request changed that a reviewer has not viewed"

- **Answer from the catalogue:** no function does this. `ViewedMarking.listed_paths` lists the files. Every other hit for
  "viewed" *sets* the mark or names it. `ListedFile` has only a `path`.
- **Real code:** agrees. The GraphQL document asks for `path` alone; nothing reads whether a file was viewed.
- **Enough:** the fields of `ListedFile`.
- **Misled:** many functions have "viewed" in their name. `listed_paths` returns an object whose result is `Any`; only the
  docstring says it is a set of paths. It asks for a triaged pull request, though it uses only the pull request.
- **Missing fact:** what the program reads from GitHub. The document is in a file the catalogue does not hold, so "no function
  does this" was a belief until I opened it.

### #411: "name the items that depend on a deferred item on save"

- **Answer:** `DependencyResolver.dependencies_of` and `PlanDirectory.items_naming`, keeping items whose status is
  `ItemStatus.DEFERRED`, after `PlanSave.stage`.
- **Real code:** the same two, in the same place. I missed three small conversions (`DependencyReference.from_text` and
  `.text`, `Plan.from_mapping`).
- **Enough:** docstrings. "Every item of a plan in the directory whose `depends_on` holds it" is the goal in other words.
- **Misled:** `items_naming` looks sufficient alone. It compares text, so it misses an item that names another item of its
  own plan by its short name. It would have given a shorter list and no error.
- **Missing facts:** that the text must be the long form and matches only itself. And from the goal: direct dependents only, or
  all that follow?

### #413: "drop a session branch's stale tracking ref when fast-forwarding it"

- **Answer:** in `DefaultBranchSync.catch_up_checked_out_branch`: `commit_or_none` for the ref, `published_branches` to ask
  whether the remote still has the branch, `contains` as another reading of "stale", then git's own command to delete.
- **Real code:** the same place, `commit_or_none` and `contains`. It did not use `published_branches`; it asked the remote with a
  new command of its own.
- **Enough:** the docstrings of `GitCommandRunner`.
- **Misled:** `RemoteBranch.delete` is the only function of the git package that deletes a branch, and it does so *on the remote*. The first line of
  its docstring says so. By name and type alone it is the obvious pick, and the destructive one.
- **Missed:** I found two of the three functions that ask whether the remote has a branch. My search words did not match the third,
  `RemoteBranch.exists`. It answers `False` when the remote cannot be reached, which here would read as "the branch is
  gone".
- **Missing facts:** where a function acts, what it does when it fails, and from the goal, what "stale" means. The real code also
  keeps the ref when it holds work the base lacks. I had not planned that check.

### #478: "check the staged files when the rules check is given no paths"

- **Answer:** the files of `StagedLines.lines_by_file`, given to `CodeRulesCheck.violations`.
- **Real code:** the same, plus a filter: only files that still exist.
- **Enough:** the result's type, `dict[Path, set[int]]`, and its docstring.
- **Misled:** the docstring led me to believe deleted files are left out. They are not. I had written the doubt down and resolved
  it the wrong way.
- **Missing fact:** what the result holds for a deleted file. No test pinned it either.

### What this says about each kind of explicitness

| Goal | Functions that do the work, found | The trap | What would have settled it | Recommendation |
|---|---|---|---|---|
| the example | none exist, and I said so | `Any`; the question sent to GitHub is out of sight | the fields each request reads | 3, 5 |
| #411 | 2 of 2 | text in the wrong form gives a shorter answer | a type for the long form | 6 |
| #413 | 2 of 2 | acts on the remote; `False` when unreachable | where it acts, how it fails | 2, 3 |
| #478 | 2 of 2 | holds deleted files | the edge, by example | 7 |

**Types were weak at finding and useful at refusing.** [measured here] Of 3,510 functions outside tests, 1,000 return `str`,
239 `None` and 227 `bool`. A function shares its result type with 51 others at the median. When the result mentions a
class of this project, which is so for 40% of the functions, it shares it with 2. Starting from the typed objects at
hand and matching types exactly, 487 to 546 functions could be called at each goal, about one in six, most of them
unrelated. For #478 the function wanted was among them. For #411 and #413 it was not: `items_naming`, `commit_or_none` and
`contains` take a plain `str`, and `dependencies_of` needs an object that must be built first.

This is an old finding: nearly two thirds of the C maths library (31 of 47 functions) share one signature
([Zaremski and Wing](https://www.cs.cmu.edu/~wing/publications/ZaremskiWing97.pdf) [read]).

## 5. The books and standards

| Principle | Source | In `AGENTS.md`? | Can a script check it? | Evidence that it helps |
|---|---|---|---|---|
| Full words in names | *Clean Code*, *Code Complete* [memory] | yes | partly, by a word list | 72 developers found defects 19% faster with words than with letters or abbreviations ([Hofmeister et al.](https://www.se.cs.uni-saarland.de/publications/docs/HoSeHo17.pdf) [read]) |
| Very small functions | *Clean Code*, quoted in [the debate](https://github.com/johnousterhout/aposd-vs-clean-code) [read] | no, on purpose: extract only when the name is worth more than the code | length yes, worth no | Java methods under 24 lines needed less maintenance, in 785,000 methods; this shows a link, not a cause ([Chowdhury et al.](https://arxiv.org/abs/2205.01842) [abstract]) |
| Deep modules: much behind a small interface | *A Philosophy of Software Design* [memory; the debate read] | partly, the same rule | no | opinion |
| Comments only as a last resort, or as part of the design | *Clean Code* against *A Philosophy of Software Design* | sides with the second: every definition has a docstring | presence yes, worth no | opinion on both sides |
| Single responsibility | SOLID [memory] | yes | no | 100 data scientists found restructured machine-learning code easier to understand; that is what they reported, not how fast they changed it ([Cabral et al.](https://arxiv.org/abs/2402.05337) [read]) |
| The other four of SOLID | [memory] | yes | substitution partly: a type checker reports overrides that do not fit, 8 in the run above | the same experiment only |
| Ask or change, never both | Meyer; [Fowler](https://martinfowler.com/bliki/CommandQuerySeparation.html) [read] | no | yes, once effects are known | opinion |
| Contracts | Meyer; *The Pragmatic Programmer* [memory] | partly: an illegal state raises | see section 6 | projects that use them keep them up: over a third of elements in most of 21 projects; the study does not measure faults ([Estler et al.](https://arxiv.org/abs/1211.4775) [read]) |
| Illegal states cannot be written | Minsky, King [read] | partly | partly (3.5) | opinion |
| One language shared by code and domain | *Domain-Driven Design* [memory] | yes | partly (3.6) | for tools: 4 to 29 of 32 tasks, APIphany [read] |
| Don't repeat yourself | *The Pragmatic Programmer* [memory] | yes | copies yes, meaning no; 3.3 adds a part | agents leave more redundancy than people ([Huang et al.](https://arxiv.org/abs/2601.21276) [abstract]) |
| Test first | Beck [memory] | yes | order yes | in 82 observations of 39 professionals the order had no important influence; small, even steps did ([Fucci et al.](https://arxiv.org/abs/1611.05994) [abstract]) |
| Properties over examples | QuickCheck [memory] | no | the tests are the check | interviews (3.10) |
| Trace code to requirement | [Mäder and Egyed](https://dl.gi.de/items/690677a5-bbad-45af-8843-2380ea5ee92f/full) | no | yes, from history (3.8) | one controlled experiment [abstract] |
| Talk only to neighbours | Law of Demeter [memory] | no | yes, and it is noise: 5 of 30 useful on basstler in the six-rule experiment | that experiment |
| Behaviour-preserving steps | *Refactoring* [memory] | yes, as code fixes | covered by `knowledge-actions` | see the design-review research |

### Where the sources disagree

- **Small functions against deep modules.** Ousterhout and Martin debated it in writing. They agree that code can be split too
  far, and that *Clean Code* gives little guidance on noticing it. They disagree on how far to go. `AGENTS.md` already holds
  the better rule, that every method hides code from the reader and must earn it. The 24-line study supports neither: it
  counts lines, not whether the parts can be understood alone.
- **Comments.** Martin sees them as a failure to express oneself in code; Ousterhout says interfaces cannot be defined without
  them. For a planner Ousterhout is right: in the trial, docstrings found the functions. But most docstrings that only
  repeat the name add nothing (58 of 60 read in the six-rule experiment did restate). What helped was a sentence about
  the *result*.
- **Descriptions, specifications or examples.** For calls to cloud APIs, adding only a description did little against invented calls, while the
  exact arguments raised valid calls from 41.8% to 86.8% ([Jain et al.](https://arxiv.org/abs/2407.09726) [read]). Another study found
  examples helped most and descriptions less ([2503.15231](https://arxiv.org/abs/2503.15231) [abstract]). They agree that
  prose is the weakest form.
- **How fine types should be.** The domain-type advice has no upper limit in the books as I remember them. APIphany shows one:
  a type per place is as useless for search as one type for everything.

## 6. Reliable, deterministic, provable

What each would let us show about ordinary Python, and what the author pays.

| Approach | What it shows | What it cannot | Author's cost |
|---|---|---|---|
| Type checker (Pyright, mypy, Pyrefly) | each call fits the annotations; a missing value is handled | anything the types do not say; `Any` ends it | low: annotations exist already |
| [`NewType`](https://typing.python.org/en/latest/spec/aliases.html#newtype) [read] | a branch is not passed as a commit; almost free at run time | that the text is a valid branch | low, and a conversion at each boundary |
| Contracts checked while running ([icontract](https://github.com/Parquery/icontract), [deal](https://github.com/life4/deal)) [read] | the condition held for the calls that ran | other calls | medium: a condition per function, and a dependency |
| Effect markers (`deal.has`) [read] | no listed effect without a marker, as far as its static linter sees | the authors: "Don't expect it to find much" | medium: a marker on every caller up the chain |
| [CrossHair](https://crosshair.readthedocs.io/en/latest/limitations.html) [read] | a counterexample when it finds one | "the absence of a counterexample does not guarantee that the property holds"; only deterministic code; it runs the code | medium |
| `deal prove` [read] | a proof for a few functions | the authors: it "will work for only 1% of your code"; no methods, only built-in types | high for its reach |
| Property tests [read] | the property held for many generated inputs | other inputs | medium: finding the property is the hard part |
| Refinement types, Dafny [memory] | the most | no maintained tool for ordinary Python that I know of; not searched | very high |

**For this repository.** Much of basstler's work is git, GitHub and files, where proof tools stop. What can be *proven* there is what the
existing plans already use: a replayed action that gives the same tree. What can be *known* without the author writing
anything is what a function touches and how it fails. So: facts from the code first, contracts only where a planner acts.

**Contracts written by language models.** They are generally sound in one evaluation, and stating preconditions as well as
postconditions lowers a verifier's false alarms ([Richter and Wehrheim](https://arxiv.org/abs/2510.12702) [abstract]).
That makes them usable as *proposals*. Stored as facts they would break the catalogue's rule that nothing is guessed.

## 7. Intent a program can use

| Way of stating purpose | What a program gets | Verdict |
|---|---|---|
| Name and docstring | words to search | found the functions in every goal; keep |
| Types by meaning | which calls fit | needed to refuse wrong calls (3.6) |
| Preconditions and effects | what must hold before, what changes | what a planner needs; derive the effects (3.2) |
| Examples and tests | the edges | exist already, unlinked (3.7) |
| History | the goal it was built for | exists already, unlinked (3.8) |
| Ontologies of code | a shared vocabulary and queries, such as [CodeOntology](https://iswc2017.ai.wu.ac.at/wp-content/uploads/papers/MainProceedings/271.pdf) for Java [abstract] | the catalogue with EQL is this already |
| Literate programming | an explanation in the order of thought ([Knuth](http://www.literateprogramming.com/knuthweb.pdf) [read]) | for people; nothing a program can query |
| Search by type | functions of a given shape ([Hoogle](https://github.com/ndmitchell/hoogle) [read]) | also searches by name, for good reason |
| Synthesis from types | a chain that type-checks. [H+](https://arxiv.org/abs/1911.04091) [read] had a useful answer in its first five for 32 of 44 queries, over 291 Haskell functions | Haskell's types say far more than ours; use after 3.6 |

**What a function must state for a planner to choose it**, in the order the trial needed them:

1. what its result is, in a sentence about the result and not about the work;
2. where it acts: nothing, this clone, the disk, the remote, GitHub;
3. what the caller gets when it cannot do its work;
4. which cases the result holds or leaves out;
5. what form its text arguments must have;
6. what must be true before the call.

A docstring is needed only for 1 and part of 4. A script can read 2 and 3 from the code; types carry 5; an exception raised in
the first lines often shows 6.

**What krrood already offers.** `krrood-planning` 26.12 has actions with a precondition and effects, a state, the actions applicable
in a state, and the state after one. I read its actions and the outline of its other modules. I found no search from a
state to a goal, so `explicit-code/question-planner` would have to add that.

## 8. Looked at, and not recommended

| What | Why not |
|---|---|
| `icontract` or `deal` on ordinary functions | every function gets conditions to write and review, and the trial's traps were effects and edges, not conditions on arguments |
| `deal prove` or CrossHair as a gate | they say themselves how little they cover, and they stop at git and the network. CrossHair's comparison of two versions of a pure function is in the design-review research already |
| A `@pure` marker by hand | one more thing to keep true; derive it (3.2) |
| A limit on function length | the evidence shows a link only, and `AGENTS.md` has the better rule |
| A SOLID score | not checkable; four of the five letters rest on one experiment about machine-learning code |
| Rules on attribute chains or methods that ignore `self` | already measured as mostly noise |
| More words in docstrings | the hook is there, and restating docstrings are common; ask for the edge case instead |
| Search by type alone | about 500 candidates per goal (section 4) |
| RDF, OWL or OWL-S as a format | a second model beside the catalogue; only the list of what to state is useful |
| Contracts from a language model stored as facts | a guess written as a fact |
| Literate programming | order for readers, nothing to query |

## 9. Sources

Opened, with the part read:

- Amann et al., *A Systematic Evaluation of Static API-Misuse Detectors*, [arXiv 1712.00242](https://arxiv.org/abs/1712.00242): abstract, classification and Table 2
- Cabral et al., *Investigating the Impact of SOLID Design Principles on Machine Learning Code Understanding*, [arXiv 2402.05337](https://arxiv.org/abs/2402.05337): abstract, the discussion of single responsibility
- [CrossHair, limitations](https://crosshair.readthedocs.io/en/latest/limitations.html): whole page
- [deal](https://github.com/life4/deal): README and the pages on side effects, verification and part of the linter
- Estler et al., *Contracts in Practice*, [arXiv 1211.4775](https://arxiv.org/abs/1211.4775): abstract, introduction
- Feng et al., [*Component-Based Synthesis for Complex APIs*](https://www.cs.utexas.edu/~isil/sypet-popl17.pdf): abstract, introduction, parts of the evaluation
- Fowler, [*Command Query Separation*](https://martinfowler.com/bliki/CommandQuerySeparation.html): the definition
- Goldstein et al., [*Property-Based Testing in Practice*](https://andrewhead.info/assets/pdf/pbt-in-practice.pdf): abstract, parts of section 4
- Guo et al., *Program Synthesis by Type-Guided Abstraction Refinement*, [arXiv 1911.04091](https://arxiv.org/abs/1911.04091): abstract, introduction
- Guo et al., *Type-Directed Program Synthesis for RESTful APIs*, [arXiv 2203.16697](https://arxiv.org/abs/2203.16697): abstract, the comparison without semantic types
- Hofmeister et al., [*Shorter Identifier Names Take Longer to Comprehend*](https://www.se.cs.uni-saarland.de/publications/docs/HoSeHo17.pdf): abstract, introduction. A search summary names an experiment by Scanniello et al. that found no difference for fixing faults; I did not open it
- [Hoogle](https://github.com/ndmitchell/hoogle): the README's part on searching
- [icontract](https://github.com/Parquery/icontract): part of the README
- Jain et al., *On Mitigating Code LLM Hallucinations with API Documentation*, [arXiv 2407.09726](https://arxiv.org/abs/2407.09726): the comparison of what to add
- King, [*Parse, don't validate*](https://lexi-lambda.github.io/blog/2019/11/05/parse-don-t-validate/): the passage comparing the two
- Knuth, [*Literate Programming*](http://www.literateprogramming.com/knuthweb.pdf): introduction
- krrood-planning 26.12.0, [PyPI](https://pypi.org/project/krrood-planning/): the actions module, the outline of the others
- Ma et al., *Do Coding Agents Reuse Existing Code or Reinvent the Wheel?*, [arXiv 2609.35357](https://arxiv.org/abs/2609.35357): abstract, the part on what the agent is told, conclusion
- Martin et al., [*OWL-S*](https://www.w3.org/submissions/OWL-S/): the parts on inputs, outputs, preconditions and effects
- Minsky, [*Effective ML Revisited*](https://blog.janestreet.com/effective-ml-revisited/): the passage on illegal states
- Ousterhout and Martin, [*A Philosophy of Software Design vs Clean Code*](https://github.com/johnousterhout/aposd-vs-clean-code): the summaries on method length and comments
- [Python typing specification, `NewType`](https://typing.python.org/en/latest/spec/aliases.html#newtype): the section, from its source file
- Zaremski and Wing, [*Specification Matching of Software Components*](https://www.cs.cmu.edu/~wing/publications/ZaremskiWing97.pdf): introduction

Abstract only:

- Atzeni and Atzori, [*CodeOntology*](https://iswc2017.ai.wu.ac.at/wp-content/uploads/papers/MainProceedings/271.pdf)
- Chowdhury et al., *An Empirical Study on Maintainable Method Size in Java*, [arXiv 2205.01842](https://arxiv.org/abs/2205.01842)
- Fucci et al., *A Dissection of the Test-Driven Development Process*, [arXiv 1611.05994](https://arxiv.org/abs/1611.05994)
- Huang et al., *More Code, Less Reuse*, [arXiv 2601.21276](https://arxiv.org/abs/2601.21276)
- Khan et al., [*An Empirical Study of Type-Related Defects in Python Projects*](https://rebels.cs.uwaterloo.ca/papers/tse2021_khan.pdf)
- Mäder and Egyed, [*Do developers benefit from requirements traceability when evolving and maintaining a software system?*](https://dl.gi.de/items/690677a5-bbad-45af-8843-2380ea5ee92f/full)
- Richter and Wehrheim, *Beyond Postconditions*, [arXiv 2510.12702](https://arxiv.org/abs/2510.12702)
- [arXiv 2503.15231](https://arxiv.org/abs/2503.15231), on documentation of less common Python libraries

Not opened, known from memory: *Clean Code* (Martin), *A Philosophy of Software Design* (Ousterhout), *Refactoring* (Fowler),
*Code Complete* (McConnell), *The Pragmatic Programmer* (Hunt and Thomas), *Domain-Driven Design* (Evans), *Object-Oriented
Software Construction* (Meyer), Beck on test-driven development, effect systems, refinement types and Dafny.

Tried and refused by the site, so not used: Kudrjavets et al. on assertions and faults; Gao et al., *To Type or Not to Type*;
Parnas, *On the Criteria To Be Used in Decomposing Systems into Modules*; Evans's *DDD Reference*.

From the design-review and explicit-code-rules work: the numbers on attribute chains, methods that ignore `self` and
restating docstrings, in `experiments/explicit-code-rules/README.md` on the branch `experiment/explicit-code-rules`.

## 10. What I could not check

- Whether the four goals are typical. They are few, one reader judged them, and that reader is a language model that has seen a lot of
  code; a person might search differently.
- Whether each of the 21 groups in 3.3, the 51 classes in 3.5 and the 211 hits in 3.6 is worth a change.
- How many of Pyright's 118 remaining errors are real, and what Pyrefly would report.
- How often a function's effects can be read from the code without guessing. That is the main risk of 3.2.
- What the books say in their own words, beyond the passages quoted in the debate.
