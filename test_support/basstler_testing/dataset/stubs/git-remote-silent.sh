#!/bin/bash
set -euo pipefail

# Test stub standing in for the program git asks a remote through, for a remote that git
# itself gave up on: says why, as git does, and records how long git was to wait.

echo "${GIT_HTTP_LOW_SPEED_TIME:-without a limit}" >> "${SILENT_REMOTE_CALL_LOG}"
echo "fatal: unable to access '$2': ${SILENT_REMOTE_REASON}" >&2
exit 128
