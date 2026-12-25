# Can a language model that sees only the pull request say what to read first?

**Result: all three fixed numbers are met. Worth a trial in front of real reviews - with one strong doubt.** About half of the
mistakes in this truth were repaired in batches of fixes. On the other half the model is less good, and there it
would not have met the numbers.

## Question

A reviewer has little time. A language model sees a pull request as it was before its merge and puts the changed functions
in an order. Do the functions that had to be repaired later stand early, and does the model say what is wrong?

## How it was counted

- *Truth*: 296 cases in which a later pull request repaired code that was wrong when written (from
  `experiments/read-first`). In 115 of them (39%) the pull request blamed had only rewritten or moved the mistake; these
  were followed back to the one that wrote it. 32 are older than the sample and were left out. That leaves 210 functions from 93 pull requests.
  The rule is right in 53 of 54 cases read by hand (40 of them by the judge of the earlier experiment), and in 15 of 19 more.
- Five pull requests served to try the wording and do not count. **88 pull requests with 191 repaired functions count.**
- *The model* (opus, a fresh run for each question, no tools) saw title, commit messages and the change outside tests. It was asked
  twice, the second time with files and functions shuffled. Its number is the average of both runs.
- *The number*: a reader stops after 30% of the changed lines of each pull request. How many repaired functions were read by then?
- *95% interval*: how far the number moves when other pull requests are drawn from the same ones.

| Order of reading | Found in 30% of the lines | Better than chance by |
|---|---|---|
| By chance | 29.8% (29.4 to 30.0) | |
| Most complex first (most branches and conditions) | 33.6% (27.0 to 40.8) | 3.9 points (2.8 worse to 11.1 better) |
| **The model** | **50.2% (44.3 to 56.7)** | 20.5 points (14.4 to 27.0) |
| The model, first run / second run | 53.1% / 47.4% | |

Somebody who knew every mistake would reach 98%.

## The three fixed numbers

| Number | Measured | |
|---|---|---|
| 1. At least 45%, interval above 30% | 50.2% (44.3 to 56.7) | **met** |
| 2. At least 8 points more than most complex first, interval above 0 | 16.6 points (8.4 to 25.5) | **met** |
| 3. For at least 25% of the repaired functions the sentence names the mistake | 33.2% (127 of 382 sentences) | **met** |

- *Sentences about functions never repaired*: of 60 drawn at random, a fresh reader with the code calls 23 a real mistake, 35 not, 2
  unclear. It says that 18 of the 23 are still on main. So more than half of such sentences would cost the reviewer time for nothing.
- *Empty sentences*: the model saw nothing wrong in 74% of all functions (5,496 of 7,442 lines in `results/answers`), but only in 26%
  of the repaired ones (100 of 382).
- *Steady*: the two orders are much alike (0.93, where 1 is the same and 0 nothing in common). The place in the list plays
  almost no part (-0.11 and -0.04).
- *Controls*: in a made-up pull request the model put the one obvious mistake first, though it stood last. With the repaired
  functions drawn at random, every order gives 29% to 30%.

## The doubt: who found the mistakes?

99 of the 191 functions were first repaired by a pull request that lands several fixes at once ("Land eleven judged fixes ..."). If
such faults were found by letting a model read the code, a model finds here what a model found before. I
could not check that. This split was not planned, and it was made after the measurement:

| First repaired by | The model | Most complex first | Difference | Sentence names the mistake |
|---|---|---|---|---|
| a batch of fixes (99) | 58.0% (49.8 to 66.2) | 32.0% | 26.1 points (12.6 to 38.7) | 43% |
| another pull request (92) | 41.8% (33.2 to 50.6) | 35.4% | 6.4 points (4.9 worse to 16.5 better) | 22% |

In the second row the model still beats chance, but not clearly the simple order. 36 of these 92 are one kind of mistake, text
encoding on Windows (#220).

## Two examples

- **It works: #343** (issues and comments built from a template). About `GitHubPost.from_markdown` the model wrote: "A section whose text
  contains a line equal to another section's heading ... is cut off there". #597 repaired exactly this.
- **It fails: #15** (tuning, not counted). `CurrentCheckout.run` stood at place 48 of 80, with no sentence. It read git's output in the
  computer's own text encoding, which breaks on Windows (#220).

## Still wrong on main (`d7421c455`), not repaired here

Shown by running the code of main (`test_still_on_main.py`):

1. `plugin/skills/stacked-pr-maintenance/SKILL.md`, line 3: the description holds `stack: reparent` without quotes, so the head is not valid YAML.
2. `code_rules/bash_by_name.py`, `BashRun.matcher`: misses `subprocess.run(cwd=a, args=["bash", "x"])`.
3. `code_rules/tree_removal.py`, `unfixable_places`: for `shutil.rmtree(a, True)` it says falsely that the call passes more than the directory and `ignore_errors`.
4. `code_rules/posix_path_text.py`, `PATH_METHODS`: lacks `joinpath` and others, so `str(Path("a").joinpath("b"))` is missed.
5. `plan/model.py`, `PlanItem.identifier`: items with `id: null` are all called "None"; when one has landed, all are marked done.
6. `plan/handover.py`, `from_directory`: a file that is no text, such as `.DS_Store`, stops the reading.
7. `upstream_reviews/report.py`, `_render_failure_logs`: a log line of three backticks ends the quote early.
8. `personal_notes/branch.py`, `ScratchWorktree.__enter__`: when git fails, the temporary folder stays behind.

Seen by reading only: `plan_site/local_commands.py`, `install_service` (the command it recommends leaves out another `--port`);
`plan/handover_pull_request.py`, `handover_branch` (the name changes when dependencies do, so a second pull request opens);
`upstream_reviews/mirror/refresh.py`, `installed_commit` (an unreachable remote is reported as "not installed");
`plan_site/publication.py`, `complete` (true though a step was refused). Four more claims I could not settle: sentences 4,
10, 21 and 57 in `results/drawn.jsonl`. One claim is wrong: sentence 47 (git 2.43.0 keeps the dot of a name).

## What was not checked

- No person read anything. Model, readers and the reader of the code are the same language model and can share a mistake;
  that the two readers agree in 99% says little.
- The model may have seen this public repository in its training. The project's name was masked, not its code.
- Mistakes nobody repaired count as none. No reviewer took part, so nobody knows whether the list saves time.

## Recommendation

Try it: show the order and the sentences before some real reviews, and count what reviewers find with and without it.
Do not yet use it to leave functions unread: half of the repaired ones stand after the first 30%, and more than half of the other
sentences are wrong. What would settle the doubt is the same measurement on mistakes that people met in use.

*Every number comes from `results/*.json` (`follow.py`, `ask.py`, `score.py`); rules and deviations are in `PROTOCOL.md`.*
