#!/bin/bash
set -uo pipefail

# Test stub standing in for cp on a full disk: it creates the file it copies to, and
# fails before writing anything into it.

: > "${!#}"
echo "cp: error writing '${!#}': No space left on device" >&2
exit 1
