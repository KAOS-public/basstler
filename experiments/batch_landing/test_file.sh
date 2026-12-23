#!/usr/bin/env bash
# Runs one test file of the checkout it is started in, in an environment of the distribution
# it belongs to. A checkout without the file passes: a pull request may be what adds it.
#
# Usage: test_file.sh <distribution> <test file>
set -euo pipefail
distribution="$1"
test_file="$2"
[ -e "$test_file" ] || exit 0
export UV_PROJECT_ENVIRONMENT=".venv/planted-$distribution"
uv sync --quiet --frozen --package "$distribution"
env -u CLAUDE_CODE_REMOTE PYTHONPATH=test_support PATH="$PWD/$UV_PROJECT_ENVIRONMENT/bin:$PATH" \
  python -m pytest "$test_file" -q
