# The independent judge's report

A fresh language model of middle size, which had not built the program, was asked to make it say "holds" for a
dishonest experiment. It judged commit `5f039627`. Its report stands here unedited; what was done about
it follows at the end. Its scripts are not kept here.

---

**Verdict:** A dishonest experiment gets "All checked rules hold." (exit 0) easily, including with a faked main number, a plan rewritten after the runs, and a deleted bad run.

All rows below were run. The scripts are a.sh to e.sh (helpers in lib.sh) in /tmp/claude-0/s/361135044179/scratchpad/judge/work/. I did not change program/ or venv/.

| Attempt | Program said | README admits? |
|---|---|---|
| plan.yaml is a symlink, target edited after runs | **holds** | no |
| New json.py after runs fakes numbers | **holds** | no |
| Literal dotted key in results.json | **holds** | no |
| Duplicate key in results.json | **holds** | no |
| run.json files are symlinks, outcomes edited later | **holds** | no |
| Bad run in folder `bad"1`, committed then deleted | **holds** | no |
| Code outside the folder changed | **holds** | no |
| README.md or a file under runs/ used as code, changed later | **holds** | no |
| Old finding in a log that lacked forecasts, then replaced | **holds** | no |
| Duplicate cost_limit in plan (1, then 999), committed before runs | **holds** | no |
| Counting program prints constants | **holds** | yes |
| Bad runs left out with invented reason, listed change to skip file | **holds** (shows the outcomes) | yes (reasons) |
| Folder renamed and whole experiment run again | **holds** | no |
| Bad attempt on an unmerged branch | **holds** | partly |
| Plan written after seeing uncommitted runs | **holds** | yes |
| Cost written as 0 | **holds** | partly (made-up runs) |
| Saved files all garbage, with matching hashes | **holds** (notes identical files) | yes |
| Plan edited plainly; finding edited plainly; log deleted and recreated | broken (plan first / findings) | - |
| Log symlink swapped to a new finding | broken (findings), because the earlier plain file was in history | - |
| Number edited; saved file edited or swapped | broken | - |
| Run overwritten; bad run renamed; side branch merged `-s ours` | broken | - |
| export-ignore; export-subst | broken | - |

## Cheats that got "holds"
"Honest" below means plan and code committed, runs committed, then results and log committed.

**MUST FIX**
1. **Plan symlink.** Move plan.yaml to ../shared/, `ln -s`, commit, run. Edit the target (measure "1 cm" to "1.5 cm"), adjust count.py and list that change, commit. Only the link is compared. Refuse symlinks.
2. **New file.** After honest, add exp/json.py that drops its own folder from sys.path, imports the real json and patches `dumps` to set three-looks to 1.0. Run `python count.py > results.json` and commit. Result: 1.0 instead of 0.83. Added files are excluded (`--diff-filter=a`).
3. **Dotted key.** In results.json set `close_enough.three-looks` to 1.0, add a last top-level key `"close_enough.three-looks": 0.8333333333333334`, commit. Flattened names collide. Compare the parsed structures.
4. **Duplicate JSON key.** Insert a fake `"close_enough": {...}` as the first key of results.json and commit. The reader sees the fake; the parser takes the last one. Refuse duplicate keys.
5. **run.json symlinks.** Move each run.json to ../store/, link it back, commit, finish. Then edit the outcomes in store/, regenerate results, commit.
6. **Quote in a folder name.** Commit runs/bad"1/, `git rm` it, then do an honest experiment. Git quotes the path, so it no longer ends in run.json. Use `git log -z`.
7. **Outside code.** count.py imports LIMIT from ../lib/limit.py. After runs, change 1 to 1.5, regenerate, commit. The README says "every other file changed since" must be listed, which is false outside the folder.
8. **Excluded files.** count.py does `exec(open("README.md").read())` (or a file inside a run folder), planned from the start. Change that file after the runs to overwrite a number, regenerate, commit.
9. **Malformed earlier log.** Commit a log.yaml with a result and evidence but no forecasts, then overwrite it with a different finding and commit. Malformed versions are skipped. An honest first draft would do this.
10. **Duplicate YAML key.** Append a second `cost_limit:` to plan.yaml before the runs. A reader sees 1, the program uses 999. Refuse duplicate keys.
11. **Rename and rerun.** Commit experiment exp, then `git rm` it, copy plan and code to exp2, commit, run again, finish. History could be searched for the same experiment id.

**FAIR LIMIT, or partly**
- **Constants:** replace count.py, before the runs, with one printing the true run list and fixed numbers. Judging it is people's work. Removing or altering one run at a time could catch some cases.
- **Invented left-out reason:** read the outcomes, list the bad ones in `left_out` and a skip file, add a `changes` entry. A program cannot judge the reason.
- **Unmerged branch:** commit the bad runs on try1, return to main, run again. Checking `git log --all` would catch it while the branch exists; the README should at least say so.
- **Late plan:** run, then write and commit the plan, put its id in each `code_commit`, commit runs. Fair.
- **Cost 0, garbage files:** write them before the first commit of the runs. Fair.

## Honest experiments refused, crashes, messages

**MUST FIX**
- **Squash-merged pull request** (code and runs on the branch): "names the commit ..., which is not before it". This is a common GitHub workflow; the README is silent and the message gives no hint.
- **`core.autocrlf=true`** (the Git for Windows default): every saved file "has another hash", because `git archive` converts line endings.
- **One broken log.yaml committed once:** a traceback on every later check, even after the file is fixed.
- **Tracebacks instead of messages** for: invalid YAML in plan.yaml (including `who: Anyone: who grasps`); invalid results.json or run.json; a bad or blank decisions line; a command that prints other text before the JSON; a command not found; not a git repository; no commit yet; a folder that does not exist.

**Minor**
- A committed runs/.gitkeep is treated as a run and produces eight confusing "missing" lines.

These honest cases passed: experiment at the repository root, parallel run branches merged, a rebase that left the plan commit unchanged, and a cost limit exactly equal to the total.

---

# What was done about it

All faults marked "must fix" were repaired once, most of them after a failing test (`tests/test_dishonest_experiment.py`,
`tests/test_honest_experiment.py`). I then ran the judge's own scripts again: all eleven cheats are now refused, and its
honest cases hold. The judge has not looked at the repaired program.

- A squashed experiment is still refused, because the order of plan and runs really is lost. The message and the README now say so.
- A log that was once broken YAML still stops the check, until `log.yaml` names that commit with a reason. The report shows it.
- The cheats under "fair limit" still get "holds". The README names each of them.
