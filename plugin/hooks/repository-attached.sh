#!/bin/bash
set -euo pipefail

# PostToolUse hook on the cloud tool that registers an attached repository's clone: runs
# session-start.sh for that clone, which no session start did, with the package
# environment the session's commands already use.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# tell_session <text>: tells the session that text, which holds nothing JSON escapes.
tell_session() {
  printf '{"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "%s"}}\n' "$1"
}

HOOK_INPUT="$(cat)"
DIRECTORY_FIELD='"directory"[[:space:]]*:[[:space:]]*"([^"\\]+)"'
if ! [[ "${HOOK_INPUT}" =~ ${DIRECTORY_FIELD} ]]; then
  tell_session "basstler did not set up the attached repository, since the call named no directory. Before committing there, run hooks/session-start.sh of the basstler plugin from the top of its clone."
  exit 0
fi
ATTACHED_CLONE="${BASH_REMATCH[1]}"

BASSTLER_ENVIRONMENT_DIRECTORY="$(
  ONLY_ENVIRONMENT_OUTSIDE_REPOSITORY=true
  source "${SCRIPT_DIR}/resolve-personal-notes-config.sh"
  printf '%s' "${BASSTLER_ENVIRONMENT_DIRECTORY}"
)"
export BASSTLER_ENVIRONMENT_DIRECTORY

# Its summary goes to the transcript's error stream, as only the text told is read here.
CLAUDE_PROJECT_DIR="${ATTACHED_CLONE}" "${SCRIPT_DIR}/session-start.sh" < /dev/null >&2
tell_session "basstler set up the attached repository as a session start does. Read CLAUDE.local.md at the top of its clone, where there is one, for the notes and rules that apply."
