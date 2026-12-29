#!/bin/bash
# A pre-push hook standing in for another session of the same clone: while a save is
# pushing, it runs that save's script once more from the project root, and fails when
# that second save does.
#
# SECOND_SAVE_SCRIPT names the script to run.
set -euo pipefail

[ -z "${SECOND_SAVE_STARTED:-}" ] || exit 0
export SECOND_SAVE_STARTED=1

unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_OBJECT_DIRECTORY
cd "$(git rev-parse --git-common-dir)/.."
"${SECOND_SAVE_SCRIPT:?}"
