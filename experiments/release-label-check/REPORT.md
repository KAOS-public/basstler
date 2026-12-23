# Release label check: report

## The problem

The release workflow reads a pull request's label to decide which part of the version grows:
`release:minor`, `release:major`, or no label for a patch. Authors also write the release in the
description. Eight merged pull requests named a minor or major release there but never got the
label, so each counted as a patch.

The check compares the two. When they differ it fails and quotes the line it read. It never sets a
label.

There were two rounds. An independent [judge](JUDGE.md) read the first and asked for a smaller check
that no longer fails correct pull requests. This is the second.

## Try it

From this branch, after `uv sync --all-packages`, with a GitHub token or a `gh` login:

```bash
# one pull request, as the workflow does
.venv/bin/python -m basstler.github.release_label_check 223 --repository KAOS-public/basstler
# every merged one, for this experiment only
.venv/bin/python experiments/release-label-check/measure.py --repository KAOS-public/basstler
```

## Result

| | first round | second round |
| --- | --- | --- |
| merged pull requests, on 2026-12-23 | 371 (10:19 UTC) | 372 (10:49 UTC) |
| known cases found | 8 of 8 | 8 of 8 |
| other mismatches reported | 0 | 0 |
| read as declaring nothing | 22 | 175 |
| lines of the module | 520 | 247 |
| lines added outside this folder | 834 | 650 |

1. **The same eight and nothing else: met.** #10, #120, #199, #211, #288, #399 and #411 declare a
   minor release, #223 a major one.
2. **None of the judge's false failures left: met.** Each has a test that failed before the change.
   The judge's own 49 descriptions are not in this folder, so they were not run again.
3. **250 lines or fewer: met**, 247.

**This is no held-out measure.** Every merged pull request had been seen before the second round, so
it shows only that nothing got worse. The first round did hold back the odd-numbered half, and
found 5 of 5 known cases there with no false alarm.

## What changed

- **"No label" is no longer read.** 151 pull requests declared a patch only that way, and now count
  as declaring nothing, which passes. All were rightly without a release label.
- **Code blocks are ignored**, fenced or indented.
- **One rule for several declarations: the highest one counts.** A landing with a line per part
  needs the label of its highest part, and "Release: patch. Edit: release: minor" needs minor.
- **The workflow's job has no condition**, so it is never skipped.
- **The command over all merged pull requests moved here**, out of the product.

**Correction.** The first report said none of the 22 that declared nothing gave a reason to think its
label was wrong. That was wrong: #128 has a section "Breaking changes and migration", and #127
carries the label `new-feature`. Neither has a release label. The check does not see such hints.

## One thing to decide

**Changing a label does not start the check.** The repository's Actions budget has a test that
requires a condition on every job a label starts, and the judge asked for no condition. Both hold
only if labels start nothing. So after a failure the author adds the label and re-runs the check, or
edits the description. A label changed after the check passed is not seen until the next push or
edit. The alternative is to change the budget's rule, which was not done here.

## What it still misses

- A wrong `release:` label on a pull request that says only "No label".
- Wordings such as "Release: minor for the new command", "so `release:minor`" and "This PR releases
  as a patch" (#32, the only declaration besides "no label" that the second round lost).
- A declaration in a line indented by four spaces or more, such as a nested list item.
- A description corrected downwards, "Release: minor. Edit: release: patch", is read as minor and
  fails until the first statement is removed.
- A list that sorts remarks by weight, such as "- Major: the parser", is read as a declaration and
  would fail a correct pull request. No merged pull request has one.
- Whether the declared release is right.
- The parts of a landing whose description does not name their releases, as in #597 and #614.

The workflow has never run: it starts only once it is on the default branch. Descriptions and labels
can be edited after a merge, so the numbers describe them as they read today.

## What the pull request would contain

Everything on this branch but this folder: the module with its tests, the workflow, a base class
`LabelledPullRequest` so that the release code and the check read labels one way, and the `edited`
event in `workflows`. It adds a capability, so it would be `release:minor`.
