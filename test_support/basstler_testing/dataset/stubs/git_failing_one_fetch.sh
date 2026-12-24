#!/bin/bash
set -euo pipefail

# Test stub standing in for git where one fetch from origin gets no answer.

if [[ " $* " == *" fetch "*" origin "* ]]; then
  echo >> "${FETCH_COUNT_FILE}"
  if [ "$(grep -c '' "${FETCH_COUNT_FILE}")" = "${FAILING_FETCH}" ]; then
    echo "fatal: unable to access origin: could not resolve host" >&2
    exit 128
  fi
fi
command -p git "$@"
