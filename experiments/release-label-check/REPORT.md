# Release label check: report

An independent judge checked this report: see [JUDGE.md](JUDGE.md).

## The problem

The release workflow reads a pull request's label to decide which part of the version grows:
`release:minor`, `release:major`, or no label for a patch. Authors also write the release in the
description. Eight merged pull requests named a minor or major release there but never got the
label, so each counted as a patch.

The check reads the release the description declares and compares it with the label. When they
differ it fails, quotes the line it read, and says which label to add or remove. It never sets a
label.

## Try it

From this branch, after `uv sync --all-packages`, with a GitHub token or a `gh` login:

```bash
# one pull request
.venv/bin/python -m basstler.github.release_label_check pull-request 223 --repository KAOS-public/basstler
# every merged one
.venv/bin/python -m basstler.github.release_label_check merged --repository KAOS-public/basstler
```

Both exit with 1 when they report a pull request, else 0.

## Result

Measured on all 371 merged pull requests, downloaded on 2026-12-23 at 10:19 UTC (SHA-256 of the
reduced list: `a1521cca8d92b6b8d5c3d6dbcabcf2e46dad0df88acc40ffa0a49649dc935415`). The wording was
tuned on even numbers only and committed (`6d2c13c28`) before the odd half was measured, once.

| | even, tuned on | odd, held back | all |
| --- | --- | --- | --- |
| merged pull requests | 184 | 187 | 371 |
| known cases found | 3 of 3 (#10, #120, #288) | 5 of 5 (#199, #211, #223, #399, #411) | 8 of 8 |
| other mismatches reported | 0 | 0 | 0 |
| read as declaring nothing | 10 | 12 | 22 |

1. **Finds the eight: met**, 8 of 8, each with the part it declares.
2. **At most 2 false alarms: met**, 0. It reports nothing besides the eight.
3. **No plain declaration missed: met, on 22 instead of 40.** Only 22 are read as declaring
   nothing, so all were read by hand, not a sample. None says which release it is. The closest is
   #5, from before the labels existed: it says merging makes `v0.1.1`, from which a reader can work
   out a patch. It was released as one.

The same reader wrote the check and did the reading; nobody else checked it.

**One misreading that did no harm.** In #61 a list item beginning "No label, comment or description
write ever names ..." is read as "no label", so a patch. #61 also declares a patch, so nothing was
reported. In a minor pull request such a sentence would be a false alarm. It is in the odd half, so
the wording was left as measured.

**A description that declares nothing passes silently.** 22 of 371 (6%) do. All 22 have no release
label and none gives a reason to think the label is wrong, so failing them would add 22 failures and
find no known mistake. The check therefore does not enforce the rule that every description names
its release.

**A description that declares two different parts fails**, naming both. None of the 371 does.

## What it does not do

- It does not judge whether the declared release is right, only whether the label agrees.
- It does not look inside a pull request that lands others. #597 and #614 each land many, and
  the release workflow asks only about the landing merge, so a `release:minor` label on a landed
  part would probably be lost. No pull request from #555 to #609 had such a label.
- It misses wordings nobody has used here, such as "Release: minor for the new command".
- The past is measured as it reads today. Descriptions and labels can be edited after a merge, so
  this does not show what the check would have said on the day.
- The workflow has never run: it starts only once it is on the default branch.

## What the pull request would contain

- `basstler.github.release_label_check`: the reader, the comparison and the two commands, with tests.
- In `release_version`, a base class `LabelledPullRequest`, so both modules read labels one way; in
  `workflows`, the two pull request events it lacked.
- `.github/workflows/release-label.yml`: one job of at most 5 minutes when a pull request is opened,
  reopened, edited, pushed to, or gains or loses a `release:` label. It keeps to the Actions budget:
  a new run cancels the one before, and other labels start no job. It installs basstler from the
  default branch, runs none of the pull request's code, and its token can only read.
- Not this folder.

Before making the check required, try one thing on a real pull request: a skipped job counts as
passed, so the job takes another name when an unrelated label skips it. GitHub's handling of that
name has not been seen here.

It adds a capability, so the pull request would be `release:minor`.
