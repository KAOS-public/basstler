#!/bin/bash
set -uo pipefail

# Test stub standing in for the mkdir of uutils coreutils before 0.13, which Ubuntu 26.04
# ships, as it answers where another process makes the directory just after it looked: it
# says it made the directory.

command -p mkdir -p "$@"
