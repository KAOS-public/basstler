#!/usr/bin/env bash
# Runs the notes distribution's tests of the checkout it is started in, in an environment
# of their own, with two workers. One of the tests expects to run outside a cloud session, as CI does.
set -euo pipefail
export UV_PROJECT_ENVIRONMENT=.venv/planted
uv sync --quiet --frozen --package basstler-notes
env -u CLAUDE_CODE_REMOTE PYTHONPATH=test_support PATH="$PWD/.venv/planted/bin:$PATH" \
  python -m pytest packages/notes/tests -q -n 2
