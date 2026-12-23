#!/bin/bash
set -uo pipefail

# Test stub standing in for macOS's tr, awk or grep, whichever name it is copied under. It
# reads its standard input and the files it is given in the locale's encoding and stops at a byte that is no UTF-8,
# unless the locale is C.

name="$(basename "$0")"
for argument in "$@"; do
  if [ "${LC_ALL:-}" != "C" ] && [ -f "${argument}" ] \
      && ! iconv -f UTF-8 -t UTF-8 "${argument}" > /dev/null 2>&1; then
    echo "${name}: ${argument}: Illegal byte sequence" >&2
    exit 1
  fi
done
input="$(mktemp)"
trap 'rm -f "${input}"' EXIT
cat > "${input}"
if [ "${LC_ALL:-}" != "C" ] && ! iconv -f UTF-8 -t UTF-8 "${input}" > /dev/null 2>&1; then
  echo "${name}: Illegal byte sequence" >&2
  exit 1
fi
command -p "${name}" "$@" < "${input}"
