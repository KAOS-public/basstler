#!/bin/bash
set -uo pipefail

# Test stub standing in for cp or cat on a full disk, whichever name it is copied under: cp
# leaves an empty file where it copies to, and cat writes nothing.

name="$(basename "$0")"
[ "${name}" = "cat" ] || : > "${!#}"
echo "${name}: write error: No space left on device" >&2
exit 1
