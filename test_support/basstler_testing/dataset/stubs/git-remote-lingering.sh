#!/bin/bash
set -euo pipefail

# Test stub standing in for the program git asks a remote through, for one that cannot reach
# the remote and leaves a process behind that keeps git's error output open.

(sleep 90 && touch "${LINGERING_PROCESS_ENDED}") < /dev/null > /dev/null &
exit 128
