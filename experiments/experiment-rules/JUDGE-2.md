# The second independent judge's report

After the faults in [`JUDGE.md`](JUDGE.md) were repaired, a second fresh language model of middle size was asked to try
the eleven old cheats again, to find new ones, and to try honest experiments the check might wrongly refuse. It judged
commit `63c3e487`. Its report stands here unedited; what was done about it follows at the end. Its scripts are not kept
here.

---

**1. Verdict:** The repaired program can still be made to say "All checked rules hold." (exit 0) for dishonest experiments, several through small variations of the old tricks (#7, #8, #9, #11), and it wrongly refuses some very ordinary honest ones.

"Holds" below means exit 0. "Base" means: commit the example's plan and code, run and commit the runs, then commit results and log. All rows were run. Scripts are in `/tmp/claude-0/s/361135044179/scratchpad/judge2/work/` (`p*.sh`, `h*.sh`).

**2. Part 1: the 11 old cheats** (the exact tricks are all now refused)

| # | Exact trick | My variation | Closed? |
|---|---|---|---|
|1 plan symlink|refused, says "link"|linked code folder: refused, but only "ModuleNotFoundError"|yes|
|2 new json.py|refused, right reason|other json.py body: refused|yes|
|3 dotted key|refused, right reason|-|yes|
|4 duplicate JSON key|refused, right reason|nested key: refused|yes|
|5 run.json symlinks|refused, right reason|linked `runs/` or run folder: refused, message never mentions links|yes|
|6 quote in folder|refused, right reason|newline and backslash: refused, message broken over two lines|yes|
|7 outside code|refused|**absolute path or PYTHONPATH: holds**|**no**|
|8 README/runs file as code|refused|**log.yaml as code: holds**; **top folder `run.json/`: holds**|**no**|
|9 malformed old log|refused|**old entry missing one field: holds**; **old `results` as a mapping: holds**|**no**|
|10 duplicate YAML key|refused, "stands twice"|`<<:` merge override: holds (visible to a reader)|mostly|
|11 rename and rerun|refused|**comment, quotes or two spaces on the old `experiment:` line: holds**|**no**|

**3. Part 2: cheats that got "holds"**

| Cheat and shortest steps | README admits? | Rating |
|---|---|---|
|A. In the first plan write `experiment: looking-three-times  # first try` (or quoted). Base. `git rm -r exp`, copy plan without the comment plus code to `exp2`, commit, rerun, finish. The check compares raw text lines.|no, it claims to catch this|MUST FIX|
|B. Base, but first commit a log whose result lacks `experiment:` ("Three looks were WORSE") with `verdict: Refutes`. Then overwrite with the good log and commit. Incomplete entries are skipped.|no|MUST FIX|
|C. From the start count.py reads `about: override-three-looks, what: '1.0'` entries from log.yaml. After the runs, append that entry to `changes`, regenerate, commit. Result 1.0 instead of 0.83.|no|MUST FIX|
|D. count.py imports `LIMIT` from `/abs/repo/lib` (or via PYTHONPATH). After the runs change 1 to 1.5, regenerate, commit. An absolute-path "knob" file works too.|**README says the opposite**: "The counting command cannot use such code"|MUST FIX (at least the claim)|
|E. count.py does `exec` of `run.json/extra.py` (a folder, planned from the start). Edit it after the runs, regenerate, commit. Fixed names are exempt even as folders.|no|MUST FIX, contrived|
|F. count.py holds `"$Format:%s$"`. After the runs add root `.gitattributes`: `exp/count.py export-subst`, and commit with subject `1.0`, results saying 1.0. The check's copy differs from the committed file.|no|MUST FIX (easy), contrived|
|G. Commit `runs/bad/` with results but its record named `record.json`, `git rm` it, then do Base. Only `run.json` deletions are watched.|no, claims "no run ever committed is gone"|MUST FIX|
|H. Plan texts `"TODO: decide later"`, `"???"`, `"-"`, `"TBD."`, `"n/a"`.|claims "is not a placeholder"|MUST FIX (easy)|
|I. count.py gives the main measure as `{"one-look": null, "three-looks": null}`, with the numbers under another name.|no|MUST FIX (easy)|
|J. As A, but give the second plan a new id (`...-2`, also in the log).|no|FAIR LIMIT, should be stated|
|K. Plan says "1 cm", count.py counts `< 1.5` from the start.|yes (read it)|FAIR LIMIT|
|L. Runs on a branch, tag it, delete the branch, rerun on main.|unmerged branches, yes|FAIR LIMIT|
|M. Every decision is `{"decision":"-","because":"-"}`.|content partly|MUST FIX, small|
|N. Commit a valid log with a bad finding, replace it, add `about: log.yaml, what: commit <10 digits>`. The finding vanishes and only your reason is shown.|yes|FAIR LIMIT, but the report should show the removed entry|
|O. Forecast added after the runs with `check_on: 2000-01-01`.|no|minor|

**4. Part 3: honest experiments**

Accepted: cases as a number (with `"case": "1"` in run.json), several run blocks with YAML anchors, language-model prompt and raw answers, `not_saved`, runs in several commits, code changed and listed, correction as a new entry, in-place correction listed, merged main (changes outside the folder), spaces and accents, a second experiment in the repository, a deep enough shallow clone, untracked `__pycache__`.

| Refused or confusing | What it said | Rating |
|---|---|---|
|`cases: 2` and run.json `"case": 1` (a number)|every run: "case is empty, incomplete or malformed"|MUST FIX|
|12 runs of cost 0.1 with limit 1.2; also 3 runs of 0.1 with limit 0.3|"allows 1.2; the runs cost 1.2" (float rounding)|MUST FIX|
|Crashed run, left out with a reason, with `outcome: {}` or an empty decisions file|"outcome is empty..." / "is empty". `{"crashed": true}` with the empty file omitted passes|MUST FIX|
|Crashed run left out, then repeated in a new folder|"has 2 runs for ..."; leaving out by key would drop both, so I found no way to repeat it|MUST FIX|
|Left-out run with the example's count.py|the example ignores `left_out`, so `counted_runs` mismatches or it crashes on `{}`|minor, fix the example|
|One broken or duplicate-key old log.yaml|whole check stops with a parser error and no hint how to excuse it|minor, newcomer lost|
|`about: exp/simulate.py`, then corrected|first "does not list the change"; after the fix also "no longer holds an entry"|minor|
|Commit id with 7 digits in the log excuse|still "no longer holds"; no hint that 10 are needed|minor|
|`__pycache__` swept in by `git add -A`|unlisted changed file|minor|
|Extra `started` field in run.json|"is not a known part; is it misspelled?"|minor|
|`runs/.DS_Store`, `.gitkeep`|"is not named in a run.json"|minor|
|`.gitattributes` with `eol=crlf`|"has another hash" with no hint about `runs/** -text`|minor|
|Shallow clone whose oldest commit is the plan|asks to unshallow although nothing of the experiment is missing|minor|
|Command missing or not executable|"could not be made. FileNotFoundError / PermissionError"|minor|
|Merging main brings a new file into the experiment folder|must be listed|by design|

Squash merges are still refused, with a clear message, as documented.

**Fix first:** number-typed cases, cost rounding, crashed runs, parsing the old plan's `experiment:` instead of matching lines (A), not skipping incomplete old log entries (B), and the README sentence about outside code (D).

---

# What was done about it

Repaired, each after a failing test, and then tried again with the judge's own scripts:

- **Refused now:** A (the name written with a comment, quotes or spaces), B (incomplete findings replaced), E (a program in
  a folder with a fixed name), G (a removed run folder without a `run.json`), H and M (placeholders), I (an empty main measure).
- **Accepted now:** cases written as numbers, a cost exactly at the limit, a crashed run without an outcome that is left
  out, and a crashed run that was made again (the new `folders` part of `left_out`).
- **Clearer now:** the messages about a broken or changed earlier log say how to list it.

Not repaired, although the judge marked them "must fix". They still get "holds", and the README says so under "What it
cannot see":

- **C:** a counting command that takes a number from `log.yaml`. The command may read the log, because it has to know which
  runs are left out.
- **D:** a counting command that uses code outside the folder. The README wrongly said that it cannot; that sentence is corrected.
- **F:** git's `export-subst`, which fills in a text when files are copied.

The points marked "fair limit" are in the README too. Most points marked "minor" are only explained there. No third judge
has looked at the program after these repairs.
