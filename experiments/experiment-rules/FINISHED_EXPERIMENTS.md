# Two finished experiments, as they are

Both were run before this check existed and have none of its files, so the program refuses both:
**6 of 6 rules are broken**. That alone says little. The table therefore adds what I found by reading
their files and history, and by running their own counting programs. Nothing in them was changed.

- **Second look**: this repository, branch `experiment/second-look` at `5bda58ebee`.
- **Costly tries**: `AbdelrhmanBassiouny/cognitive_robot_abstract_machine`, branch
  `experiment/costly-tries` at `d5f5443b67`.

| Rule | Second look | Costly tries |
|---|---|---|
| Plan complete | A full written plan (`PROTOCOL.md`), but as running text that no program can read. Forecasts are missing. | The same, inside `README.md`. Forecasts are missing. |
| Plan before the runs | **Yes in substance.** Committed 12:37, first run kept 12:45. Later changes were only added, each with a reason. But no run names its code commit, so a program cannot tie the two together. | **Yes in substance.** Frozen 11:22, first counted cases 11:36. After that, `language_model.py` and `score.py` changed; the README says so with reasons. Three lines of an earlier result in the README were replaced, with the old numbers still quoted. No run names its commit. |
| Every run saved everything | **No.** Edits, tool calls, time and answers are there for all 75 runs. Missing: code commit, hashes, the prompt beside each run, and a reason for each step. 8 of the 75 have no cost. | **No.** Cases, seeds, sensor reports, and the model's questions and answers are there. Missing: code commit, hashes, the money spent, and the simulation's states, so no video can be drawn without simulating again. |
| No run hidden | All 75 planned runs are there. **13 run files were changed later** (`b087738e`, to make them valid JSON); the commit message says so, the experiment's own documents do not. | 212 cases are there, as planned. Each file holds many runs, and the files of the language model grew in later commits, so git cannot show for one run that it never changed. |
| Results computed again | **Holds in substance.** `analyse.py` gave the committed `results.json` byte for byte, twice. | The scoring program printed the same twice, and it agrees with the README's main table in every cell. But the results stand only in the README, not in a file a program can compare; its other tables were not compared. |
| Findings linked | **No.** Problem, result and evidence stand in running text without ids. | **No**, the same. |

**What this shows.** Both kept their plan and their numbers in good order. What they lack is what cannot be
added honestly afterwards: the code commit of each run, hashes made when the run ended, and the states.
New experiments have to save these from the first run on.
