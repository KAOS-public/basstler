#!/bin/bash
set -euo pipefail

# Test stub standing in for git while another session of the same clone saves: just before
# the first worktree is added, that session's commit is on the notes branch and fetched.

if [[ " $* " == *" worktree add "* ]] \
    && [ "$(command -p git -C "${NOTES_REPOSITORY}" rev-parse "${NOTES_REFERENCE}")" \
      != "${COMMIT_SAVED_MEANWHILE}" ]; then
  command -p git -C "${NOTES_REPOSITORY}" update-ref "${NOTES_REFERENCE}" "${COMMIT_SAVED_MEANWHILE}"
  command -p git fetch --quiet --no-write-fetch-head "${NOTES_REPOSITORY}" \
    "+${NOTES_REFERENCE}:${FETCHED_NOTES_REFERENCE}"
fi
command -p git "$@"
