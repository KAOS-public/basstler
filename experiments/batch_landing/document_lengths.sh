#!/usr/bin/env bash
# Runs the tests of the skill documents' lengths of the checkout it is started in, in an
# environment of their own.
set -euo pipefail
export UV_PROJECT_ENVIRONMENT=.venv/planted
uv sync --quiet --frozen --package basstler
PYTHONPATH=test_support PATH="$PWD/.venv/planted/bin:$PATH" \
  python -m pytest packages/basstler/tests/skills/test_skill_document_sizes.py -q
