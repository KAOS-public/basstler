#!/bin/bash
set -uo pipefail

# Test stub standing in for mv in a script that is killed as it moves a file.

kill -KILL "${PPID}"
