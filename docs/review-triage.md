# Review triage

`basstler review-triage` sorts a pull request's files into those a reviewer has to
read and those whose change is mechanical, as far as its checks look: imports, renames,
formatting or a move. It reads the pull request from GitHub's REST API and its files
from a git checkout holding both ends; a checkout lacking them fetches them first.

For imports it compares, before and after, which imports of a name stand above each
place that reads the name, the order of the imports and other code binding one name, the
block of statements each import stands in, and the imports in a `with`, or in a `try`
with handlers, as written. Every word of a string other than a docstring counts as
reading that name, so adding or removing an import that only such a string mentions goes
to the reviewer.

A Python file that needs review otherwise is compared once more, with the fixes of
basstler's own code rules made in its base version: those `basstler code-rules fix`
makes, for each rule that only the base version breaks. If that gives the head version,
imports, renames, formatting and moves aside, the change is mechanical, and the report
names each rule fixed. Some of these fixes change what the code does, as reading text as
UTF-8 does on Windows.

A class attribute moved into another class under its own name, such as an enumeration
member, counts as a move where its value reads the same things and the new class gives
it the same methods, decorators and base classes. Files that then read it from the new
class are mechanical; the modules defining the two classes still go to the reviewer.

It runs nothing and opens no other file, so a mechanical import can still break
something. Examples it does not see: an imported module that registers something, or
needs `sys.path` or `os.environ` set first; a name read by another file, a doctest, only
through `locals()` or `globals()`, or as an attribute of a class or package; an import
moved past `return`, `break`, `continue` or `raise`.

## In another repository's CI

Copy [`examples/review-triage.yml`](examples/review-triage.yml) to
`.github/workflows/review-triage.yml`. Every pull request's run then carries the
report in its summary. The job needs only `contents: read` and
`pull-requests: read`.

## On your own machine

```bash
uvx basstler@latest review-triage mark-viewed <pull request> --repository <owner>/<name>
```

This runs the latest release from PyPI without installing it; use `report` in place of
`mark-viewed` to only print the triage. Without `uv`, `pip install basstler` and drop
the `uvx` and `@latest`.

To run an unreleased basstler, or triage every open pull request of a repository at
once, use the script that installs it from its source:

```bash
curl -fsSL https://raw.githubusercontent.com/KAOS-public/basstler/main/scripts/review-triage.sh | bash -s -- <owner>/<name> <pull request number> --mark-viewed
```

The first run installs basstler into an environment of its own; it needs only git,
bash and either `uv` or Python 3.12+, and on Windows runs in Git Bash. Leave out
`--mark-viewed` to only print the triage, and the number to triage every open pull
request. To run an unmerged basstler branch, put its name in place of `main` in the
URL and set `BASSTLER_REF` to it.

`mark-viewed` marks the mechanical files viewed for the account whose GitHub
credential is configured (`GH_TOKEN`, or `gh auth login`). It uses GitHub's GraphQL
API, which Claude Code cloud sessions cannot reach, so run it on your own machine.
Both commands default `--repository` to the checkout's `origin`.

By default both triage each file from where you last viewed it, by the viewed state
GitHub keeps for your account:

- a file you viewed as it is now is left out, neither judged nor marked again;
- a file changed since you viewed it is judged from the head commit you viewed it at,
  when an earlier run saw it viewed there or marked it, else from the merge base;
- any other file is judged from the merge base.

Each run records those head commits, for each account, in the clone's git directory and
on your personal-notes branch, so every other clone and session resumes from them. They
stay in the clone alone, and the run says why, when no personal notes are set up
(`/setup-personal-notes` does that) or they cannot be reached, and when people who cannot
read the pull request's repository may be able to read the notes. A run in GitHub Actions
leaves the notes alone.

Where GitHub's GraphQL API refuses the listing, as in a cloud session, both triage what
changed since your last submitted review instead, or the whole change without one. The
report's first line says where the triage started. `--since <commit>`, `--last <count>`
and `--from-merge-base` choose another start.

A pre-commit hook is no place for it: a triage needs a pull request on GitHub.

## Classes only a type checker finds

An argument now passed by keyword is mechanical once the method called is known, and so
the class of the object it is called on. Where basstler cannot tell that class, such as
for what an unannotated function returns, the triage asks [Pyrefly](https://pyrefly.org),
which reads the base commit's files without running them. Its answer counts only when it
is exactly one class, defined in the commit itself. `--no-type-checker` leaves such calls
for review.

## Samples left for review

A rename is proven to be applied consistently, not proven to be a good name. So for
each rename no file needing review already shows, `report` and `mark-viewed` leave one
mechanical file unviewed: the file defining the new name when it is mechanical,
otherwise the file using it most, reusing one file for several renames where they meet.
Moves get no sample. The report lists each sample with its rename. `--no-samples` leaves
none.

## Splitting the mechanical changes out

GitHub shows a file whose change is mostly mechanical, such as a definition moved into
a new file and edited there or a module of renames with one real change, as wholly
changed. To review only the rest:

```bash
basstler review-triage split-mechanical <pull request> --repository <owner>/<name>
```

It replaces the pull request's commits since your last review (the whole change if you
have not reviewed it; `--since`, `--last` and `--from-merge-base` as for `report`) with
two:

1. one making only the changes the triage proves mechanical: every mechanical file in
   its head version, definitions moved unchanged, and in every other file each
   statement whose change is mechanical, the rest keeping its earlier version with the
   pull request's renames applied;
2. one making every other change, whose tree is the former head's tree.

Before pushing, the triage must prove every file of the first commit mechanical, with
the pull request's own renames and moves; otherwise nothing is pushed. The second
commit's tree is the head's, so the pull request's files are the same as before. Both
commits are dated as the former head, so splitting the same pull request again gives
the same commits and pushes nothing new. The push is refused if the branch moved since
it was read, and the split is refused if the base branch was merged in after the commit
it starts from.

It then writes a *Mechanical changes* section into the description: the renames and
moves to check once, the files changed only mechanically, and a link to the second
commit, where the remaining changes are reviewed and commented on. Splitting again
replaces the section.

In Claude Code, `/plan-item-kickoff`, `/plan-item-resolve` and `/pull-request-resolve` end
by running it on the user's own pull request where that helps the reviewer, and
`/pull-request-review <number>` reviews a pull request by reading only the files the
report lists for review.

It rewrites the branch: run it as the author, or with permission to push to the
author's branch. The first commit is proven to change only mechanically, not to pass
the tests on its own.

## Declaring renames

The triage detects a rename from the diff. To declare one it missed, or reject one it
found, put a declaration comment in the pull request's description. The `declare`
command writes one:

```bash
basstler review-triage declare --rename old_name=new_name --rejected-rename other_name
```

`report` and `mark-viewed` take the same `--rename` and `--rejected-rename` options,
which outrank the description.

## Extending it

`PullRequestTriager` takes the rename sources and file judgments it applies:

- a `FileJudgment` decides the files it applies to; a `ContentComparison` is one for
  a set of file name suffixes;
- an enumeration mixing in `ChangeKind` adds kinds of mechanical change;
- a `RenameSource` contributes renames or rejects ones an earlier source found;
- a `TriageOutput` publishes the outcome somewhere.
