#!/bin/bash
set -euo pipefail

# Persists edits made to CLAUDE.local.md's PR-progress section back onto the
# personal-notes branch, at a path keyed to the branch currently checked out
# (see pr_progress_path in ./resolve-personal-notes-config.sh) - so the
# plan/progress/next-steps for *this* PR survives session restarts, without
# ever being committed to the PR branch itself. This is the write half of the
# loop session-start.sh's own PR-progress header points Claude at when asked
# to update the plan: edit CLAUDE.local.md between the BEGIN-PR-PROGRESS /
# END-PR-PROGRESS markers, then run this script.
#
# Usage (from anywhere, after editing CLAUDE.local.md):
#   "${BASSTLER_PLUGIN_ROOT}/hooks/save-pr-progress.sh" [--branch <branch>] [--source <file>]
#
# --branch saves the progress of <branch> rather than of the branch checked out
# in the project root - for a session working a branch in a worktree of its
# own. --source takes the progress from <file> rather than from CLAUDE.local.md,
# whose section holds the checked-out branch's progress.
#
# Always reads the project root's CLAUDE.local.md specifically (see
# CLAUDE_LOCAL_MD in ./resolve-personal-notes-config.sh), regardless of the
# invoking cwd - not whatever CLAUDE.local.md a bare relative path might
# happen to resolve to from wherever this is run.
#
# Resolves the remote/branch exactly like session-start.sh and
# save-personal-notes.sh (git config > environment variable > the zero-config
# default, plus the same-branch-upstream fallback - see
# fetch_notes_to_save in ./resolve-personal-notes-config.sh). The path
# is never configured directly - it's always derived from the branch named
# with --branch, else the one checked out, by the same pr_progress_path
# session-start.sh reads it through.
#
# Refuses to run on a branch with no sensible "current PR" (the default
# branch, a detached HEAD, or the personal-notes branch itself), or if
# CLAUDE.local.md has no PR-progress section to extract - run
# session-start.sh first in that case.
#
# Merges what another session saved since this one read the progress, also into
# CLAUDE.local.md or <file>, and saves nothing where both changed the same lines:
# that text then holds both versions to join.
#
# Safe to re-run: a no-op if the extracted content already matches what's on
# the branch. Does its work in a scratch worktree, so it never touches your
# current branch or working tree - and never touches the PR branch itself, or
# anything that could be merged: the progress file lives only on the
# personal-notes branch. Fails with a clear message if that branch doesn't
# exist yet on any resolved remote - run ./create-personal-notes-branch.sh
# first in that case.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/resolve-personal-notes-config.sh"

BRANCH=""
SOURCE_FILE=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --branch) BRANCH="${2:?--branch needs a branch}"; shift 2 ;;
    --source) SOURCE_FILE="${2:?--source needs a file}"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

require_basstler_python

SESSION_START_BEFORE_SAVE="$(last_session_start)"
[ -z "${SOURCE_FILE}" ] || SAVES_LOCAL_INSTRUCTIONS=0
PROGRESS_PATH="$(pr_progress_path "${BRANCH}" || true)"
if [ -z "${PROGRESS_PATH}" ]; then
  echo "Not a PR branch (the default branch, a detached HEAD, or the personal-notes branch itself) - nothing to save." >&2
  echo "Name the branch whose progress you want to save with --branch, then re-run this script." >&2
  exit 1
fi
[ -n "${BRANCH}" ] || BRANCH="$(git rev-parse --abbrev-ref HEAD)"

if [ -n "${SOURCE_FILE}" ] && [ ! -f "${SOURCE_FILE}" ]; then
  echo "No progress file at ${SOURCE_FILE} - nothing to save." >&2
  exit 1
fi

if [ -z "${SOURCE_FILE}" ] && [ ! -f "${CLAUDE_LOCAL_MD}" ]; then
  echo "No CLAUDE.local.md at the project root (${CLAUDE_LOCAL_MD}) - nothing to save." >&2
  exit 1
fi

if [ -z "${SOURCE_FILE}" ] && ! local_instructions_have_section PR-PROGRESS; then
  echo "CLAUDE.local.md has no PR-progress section to extract." >&2
  echo "Run session-start.sh first, then edit the section it writes." >&2
  exit 1
fi

fetch_notes_to_save || exit 1

SAVED_TEXTS="$(mktemp -d)"
CONTENT_FILE="${SAVED_TEXTS}/to-save"
SCRATCH_DIR="$(mktemp -d)"
cleanup() {
  git worktree remove --force "${SCRATCH_DIR}" 2>/dev/null || rm -rf "${SCRATCH_DIR}"
  rm -rf "${SAVED_TEXTS}"
}
trap cleanup EXIT

# Prints the progress from where the session edits it.
edited_progress() {
  if [ -n "${SOURCE_FILE}" ]; then
    notes_lines < "${SOURCE_FILE}"
  else
    local_instructions_section PR-PROGRESS
  fi
}

# Puts the progress in the file $1 where the session edits it.
show_merged_progress() {
  if [ -n "${SOURCE_FILE}" ]; then
    cp "$1" "${SOURCE_FILE}"
  else
    replace_local_instructions_section PR-PROGRESS "$1"
  fi
}

take_session_text "${PROGRESS_PATH}" edited_progress
STARTED_FROM="${NOTES_COMMIT}"
while :; do
  merge_saved_notes "${PROGRESS_PATH}" edited_progress show_merged_progress

  "${BASSTLER_PYTHON}" -m "${PLAN_SIZE_LIMITS_MODULE}" check-progress "${CONTENT_FILE}" || exit 1

  restart_notes_worktree "${SCRATCH_DIR}"

  mkdir -p "${SCRATCH_DIR}/$(dirname "${PROGRESS_PATH}")"
  cp "${CONTENT_FILE}" "${SCRATCH_DIR}/${PROGRESS_PATH}"

  # Progress notes no session will read again - those of a branch whose pull
  # requests have all merged or closed - are deleted in the same commit. Never fatal: the save goes ahead unpruned if this fails.
  "${BASSTLER_PYTHON}" -m "${PROGRESS_NOTES_MODULE}" prune \
    --directory "${SCRATCH_DIR}/${PR_PROGRESS_DIRECTORY}" \
    --remote "$(git config "branch.${BRANCH}.remote" || echo origin)" \
    --keep "${BRANCH}" \
    || echo "Pruning finished branches' progress notes failed (above); saving without it." >&2
  git -C "${SCRATCH_DIR}" add --force --all -- "${PR_PROGRESS_DIRECTORY}"

  if git -C "${SCRATCH_DIR}" diff --cached --quiet -- "${PR_PROGRESS_DIRECTORY}"; then
    record_saved_notes "${PROGRESS_PATH}"
    echo "No changes to save - '${PROGRESS_PATH}' on '${NOTES_BRANCH}' (remote '${SHOWN_NOTES_REMOTE}') is already up to date."
    exit 0
  fi

  commit_personal_notes "${SCRATCH_DIR}" "Update PR progress for ${BRANCH}"
  push_save "${SCRATCH_DIR}" && break
done
record_saved_notes "${PROGRESS_PATH}"
say_what_was_put_back "${STARTED_FROM}" "${PROGRESS_PATH}"

echo "Saved '${PROGRESS_PATH}' back to '${NOTES_BRANCH}' on '${SHOWN_NOTES_REMOTE}'."
