# The rule checks in CI: what an independent judge found

The judge did not build the experiment. It read the code at `45230856a` and ran form A again on 11 of the
38 fresh pull requests, on 23 December 2026.

**Verdict: do not land it now, as the report says. If it is wanted later, a smaller version does.** Every
number in the report can be repeated, but the report misses why the check is silent.

| Claim | Judge |
| --- | --- |
| Protocol, then freeze, then measurement | Holds. |
| 38 fresh pull requests | Four are missing: #585, #599, #612 and #621 were merged before the protocol's end and change Python. The judge ran them: silent too. |
| Nothing reported | Holds. It checked the right files, with 15 checkers. |
| 200 added lines, tests pass | Holds. One field holds a commit as plain text, where `AGENTS.md` asks for the type `GitCommit`. |
| The step works on GitHub | It should in the lint job, which fetches the whole history. It fails where only the last commit is fetched. |

## Why it is silent

**Newer pull requests have probably been through the commit hook already.** Of the other 38 places reported in
older pull requests, 30 were run again with the checkers of their own time. All 30 were found, so those
commits were made without the hook, or its findings were ignored. In CI the check would mostly repeat the
hook; its use is to catch commits made without it. This branch shows it: the check reports 15 places in the
experiment's own scripts.

**The checkers also miss real breaks.** #577 and #595 turn a path into text with `str(...)`, which `AGENTS.md`
forbids. The checker knows only calls that name `Path` or `PurePath` themselves, and misses `str(path)` for a
variable, the common case. The planted line was missed for the same reason: it gave `Path` another name.

## Reports on older pull requests

The judge read 17 of the 42. All 17 break a rule as written today, but four break one their pull request
could not know yet. About 8 are worth fixing; the others ask for docstrings that would say little.

## Where `--since` goes wrong

- **Silent, wrongly:** a removed docstring; a break caused by a changed import; a file git does not know yet;
  names with letters outside ASCII; two of git's own settings for how a comparison is written
  (`noprefix`, `mnemonicPrefix`). The commit hook shares this code, so it has the same gaps.
- **Reports too much:** changing one line of an old function without a docstring reports the function.
- **Stops:** one file that is not valid Python ends the run and hides the other reports.

## A smaller version

No `--since` is needed. In CI, `git reset --soft HEAD^1` followed by the check that exists for staged changes
gave the same output in the one case tried. It has to be the last step of its job.

**Not checked:** form B, the other 27 runs, the step on GitHub, #523.
