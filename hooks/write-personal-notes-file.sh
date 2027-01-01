#!/bin/bash
set -euo pipefail

# Generic "commit and push one file to the personal-notes branch" primitive.
# Every write in this system that isn't already served by a purpose-built
# script (save-personal-notes.sh for CLAUDE.local.md, save-plan.sh for a
# plan's manifest/roadmap/branch-index trio) is exactly this shape: copy one
# already-prepared local file to one destination path, commit, push, done.
# Extracted so callers with that shape don't each re-embed the worktree dance
# as a bash snippet of their own.
#
# Usage:
#   "${BASSTLER_PLUGIN_ROOT}/hooks/write-personal-notes-file.sh" \
#     --source <local-file> \
#     --destination <repo-relative-path> \
#     --message <commit-message>
#
# Resolves the remote/branch exactly like every other hook script here (git
# config > environment variable > the zero-config default, plus the
# same-branch-upstream fallback - see fetch_notes_to_save in
# ./resolve-personal-notes-config.sh).
#
# Safe to re-run: a no-op (exit 0, nothing pushed) if --destination's content
# on the branch already matches --source. Does its work in a scratch
# worktree, so it never touches the caller's current branch or working tree.
# Saves nothing where another session saves or removes --destination during the save.
# Fails with a clear message if the target branch doesn't exist yet on any
# resolved remote - run ./create-personal-notes-branch.sh first in that case.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/resolve-personal-notes-config.sh"

SOURCE_FILE=""
DESTINATION_PATH=""
COMMIT_MESSAGE=""
while [ $# -gt 0 ]; do
  case "$1" in
    --source)
      SOURCE_FILE="$2"
      shift 2
      ;;
    --destination)
      DESTINATION_PATH="$2"
      shift 2
      ;;
    --message)
      COMMIT_MESSAGE="$2"
      shift 2
      ;;
    *)
      echo "Unrecognized argument: $1" >&2
      exit 1
      ;;
  esac
done

if [ -z "${SOURCE_FILE}" ] || [ -z "${DESTINATION_PATH}" ] || [ -z "${COMMIT_MESSAGE}" ]; then
  echo "Usage: ${BASH_SOURCE[0]} --source <local-file> --destination <repo-relative-path> --message <commit-message>" >&2
  exit 1
fi
if [ ! -f "${SOURCE_FILE}" ]; then
  echo "--source file not found: ${SOURCE_FILE}" >&2
  exit 1
fi
case "${DESTINATION_PATH}" in
  /*|*/../*|../*|*/..|..)
    echo "--destination must be a relative path with no '..' component and no" >&2
    echo "leading '/': ${DESTINATION_PATH}" >&2
    exit 1
    ;;
esac

fetch_notes_to_save || exit 1

SCRATCH_DIR="$(mktemp -d)"
cleanup() {
  git worktree remove --force "${SCRATCH_DIR}" 2>/dev/null || rm -rf "${SCRATCH_DIR}"
}
trap cleanup EXIT

COPIED_ONTO="${NOTES_COMMIT}"
while :; do
  restart_notes_worktree "${SCRATCH_DIR}"

  mkdir -p "${SCRATCH_DIR}/$(dirname "${DESTINATION_PATH}")"
  cp "${SOURCE_FILE}" "${SCRATCH_DIR}/${DESTINATION_PATH}"
  git -C "${SCRATCH_DIR}" add --force "${DESTINATION_PATH}"

  if git -C "${SCRATCH_DIR}" diff --cached --quiet; then
    echo "No changes to '${DESTINATION_PATH}' - already up to date on '${NOTES_BRANCH}' (remote '${SHOWN_NOTES_REMOTE}')."
    exit 0
  fi

  if ! git -C "${SCRATCH_DIR}" diff-tree -r --quiet "${COPIED_ONTO}" "${NOTES_COMMIT}" -- "${DESTINATION_PATH}"; then
    say_nothing_was_saved
    if git cat-file -e "${NOTES_COMMIT}:${DESTINATION_PATH}" 2>/dev/null; then
      echo "Another session saved '${DESTINATION_PATH}' on '${NOTES_BRANCH}' meanwhile, and its version stays there. To see it: git show '${NOTES_COMMIT}:${DESTINATION_PATH}'" >&2
    else
      echo "Another session removed '${DESTINATION_PATH}' from '${NOTES_BRANCH}' meanwhile, and it stays removed." >&2
    fi
    echo "To save yours instead, run the same command again. If you edit this file yourself, first add to it what you want to keep of the other version." >&2
    exit 1
  fi

  commit_personal_notes "${SCRATCH_DIR}" "${COMMIT_MESSAGE}"
  push_save "${SCRATCH_DIR}" && break
done

echo "Wrote '${DESTINATION_PATH}' back to '${NOTES_BRANCH}' on '${SHOWN_NOTES_REMOTE}'."
