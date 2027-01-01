# Splitting the mechanical changes out

GitHub shows a renamed or moved file as changed; split, only the rest is left to read.

## Carrying it out

Last of all, with everything pushed, triage the pull request. `<start>` is the head of
its latest review, whoever wrote it; with no review, put `--from-merge-base` in place of
`--since <start>`, here and below:

```bash
source "${BASSTLER_PLUGIN_ROOT}/hooks/resolve-personal-notes-config.sh" && ready_basstler_python && "${BASSTLER_PYTHON}" -m basstler review-triage report <number> --since <start>
```

Split when it lists mechanical files beside files needing review, or when you moved or
renamed code within the latter. Splitting rewrites the commits after `<start>`, so leave
the branch alone, and say why, when any of them is not the user's, a comment is on one,
or another open pull request is based on the branch.

```bash
source "${BASSTLER_PLUGIN_ROOT}/hooks/resolve-personal-notes-config.sh" && ready_basstler_python && "${BASSTLER_PYTHON}" -m basstler review-triage split-mechanical <number> --since <start>
```

It pushes the branch itself, only if the split is proven. If it refuses, leave the
commits as they are. Afterwards run `git fetch origin <branch>` and
`git reset --keep FETCH_HEAD`, keep the description's *Mechanical changes* section, and
report the commit it says to review.
