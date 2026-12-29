#!/bin/bash
set -uo pipefail

# Stands in for `gh` on PATH: prints the answer kept for a REST path, whatever options and
# query it is asked with, from STUB_GH_ANSWERS/<path>.json. A path without one exits 64.

for argument in "$@"; do
  case "${argument}" in
    repos/*)
      answer="${STUB_GH_ANSWERS}/${argument%%\?*}.json"
      if [ -f "${answer}" ]; then
        cat "${answer}"
        exit 0
      fi
      ;;
  esac
done

echo "stub gh: no answer kept for: $*" >&2
exit 64
