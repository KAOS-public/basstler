#!/bin/bash
set -uo pipefail

# Test stub standing in for macOS's tr, which reads its input in the locale's encoding and
# stops at a byte that is no UTF-8, unless the locale is C.

input="$(mktemp)"
trap 'rm -f "${input}"' EXIT
cat > "${input}"
if [ "${LC_ALL:-}" != "C" ] && ! iconv -f UTF-8 -t UTF-8 "${input}" > /dev/null 2>&1; then
  echo "tr: Illegal byte sequence" >&2
  exit 1
fi
command -p tr "$@" < "${input}"
