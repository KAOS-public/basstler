#!/bin/bash
set -euo pipefail

# Test stub standing in for git while a session starts in another worktree of the clone:
# after every fetch, origin's notes branch is what the clone fetched last.

status=0
command -p git "$@" || status=$?
if [[ " $* " == *" fetch "* ]]; then
  command -p git fetch --quiet --no-write-fetch-head origin \
    "+refs/heads/${NOTES_BRANCH_OF_ANOTHER_SESSION}:${FETCHED_NOTES_REFERENCE}"
fi
exit "${status}"
