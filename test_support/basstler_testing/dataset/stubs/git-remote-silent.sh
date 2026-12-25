#!/bin/bash
set -euo pipefail

# Test stub standing in for the program git asks a remote through, for a remote that git
# itself gave up on: says why, as git does, and counts how often it was asked.

echo asked >> "${SILENT_REMOTE_CALL_LOG}"
echo "fatal: unable to access '$2': ${SILENT_REMOTE_REASON}" >&2
exit 128
