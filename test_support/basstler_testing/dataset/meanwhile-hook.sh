#!/bin/bash
# A git hook standing in for somebody who works in a worktree while git rebases or pushes
# in another: the first time git runs it, it runs one git command there.
#
# MEANWHILE_WORKTREE names the worktree, and MEANWHILE_COMMAND the command's words.
set -euo pipefail

[ ! -e "$0.has-run" ] || exit 0
touch "$0.has-run"

# What git tells a hook about its own repository, which is not the worktree's.
unset $(git rev-parse --local-env-vars) GIT_QUARANTINE_PATH
git -C "${MEANWHILE_WORKTREE:?}" ${MEANWHILE_COMMAND:?}
