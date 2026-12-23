#!/bin/bash
set -euo pipefail

# Persists edits made to CLAUDE.local.md back onto the personal-notes branch
# on its remote (default: `origin`), so the next session's session-start.sh
# reads the updated notes. This is the write half of the loop
# session-start.sh's own header (see ./session-start.sh) points Claude at when
# asked to edit your notes: edit CLAUDE.local.md below its header, then run
# this script.
#
# Usage (from anywhere, after editing CLAUDE.local.md):
#   "${BASSTLER_PLUGIN_ROOT}/hooks/save-personal-notes.sh"
#
# Always reads/writes the project root's CLAUDE.local.md specifically (see
# CLAUDE_LOCAL_MD in ./resolve-personal-notes-config.sh), regardless of the
# invoking cwd - not whatever CLAUDE.local.md a bare relative path might
# happen to resolve to from wherever this is run.
#
# Resolves the remote/branch/path exactly like session-start.sh (git config >
# environment variable > the zero-config default, plus the same
# same-branch-upstream fallback - see fetch_personal_notes_branch in
# ./resolve-personal-notes-config.sh), so it always writes back to wherever
# the notes were actually read from, even when that was the fallback remote
# rather than the resolved one. The remote may be a configured remote's name
# or a raw git URL - see ./README.md.
#
# Extracts only the content between the BEGIN-PERSONAL-NOTES/END-PERSONAL-NOTES
# markers before pushing - never the header above them, and never the separate
# PR-progress section session-start.sh may have appended below them (see
# ./save-pr-progress.sh for that one) - so only your actual notes content ever
# ends up committed to the notes branch.
#
# Safe to re-run: a no-op if CLAUDE.local.md's content (after stripping the
# header) already matches what's on the branch. Does its work in a scratch
# worktree, so it never touches your current branch or working tree. Fails
# with a clear message if the target branch doesn't exist yet on any resolved
# remote - run ./create-personal-notes-branch.sh first in that case. Refuses to
# replace notes on the branch that CLAUDE.local.md shows no section of, since the
# session never read them. Merges what another session saved since this one read the
# notes, also into CLAUDE.local.md, and saves nothing where both changed the same
# lines: CLAUDE.local.md then holds both versions to join.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/resolve-personal-notes-config.sh"

if [ ! -f "${CLAUDE_LOCAL_MD}" ]; then
  echo "No CLAUDE.local.md at the project root (${CLAUDE_LOCAL_MD}) - nothing to save." >&2
  exit 1
fi
check_text_can_be_saved "${CLAUDE_LOCAL_MD}"

if ! fetch_personal_notes_branch; then
  echo "Branch '${NOTES_BRANCH}' doesn't exist yet (tried: ${ATTEMPTED_NOTES_REMOTES})." >&2
  echo "Run ./create-personal-notes-branch.sh first, then re-run this script." >&2
  exit 1
fi

# The commit this checkout last saved notes from without a notes section, so they can
# be saved again before a session start writes the section. One per worktree.
SAVED_NOTES_REFERENCE="refs/worktree/basstler/saved-personal-notes"

HAS_NOTES_SECTION=0
if local_instructions_have_section PERSONAL-NOTES; then
  HAS_NOTES_SECTION=1
fi
if [ "${HAS_NOTES_SECTION}" = "0" ] \
    && [ -n "$(git show "${PERSONAL_NOTES_REFERENCE}:${NOTES_PATH}" 2>/dev/null)" ] \
    && [ "$(git rev-parse "${PERSONAL_NOTES_REFERENCE}:${NOTES_PATH}")" \
      != "$(git rev-parse --verify --quiet "${SAVED_NOTES_REFERENCE}:${NOTES_PATH}")" ]; then
  echo "Nothing was saved: '${NOTES_PATH}' on '${NOTES_BRANCH}' (remote '${SHOWN_NOTES_REMOTE}') holds notes" >&2
  echo "that CLAUDE.local.md has no section of, so saving would replace notes this session never read." >&2
  echo "Keep a copy of what you wrote, run session-start.sh to read them, edit the section it writes and save again." >&2
  exit 1
fi

CONTENT_FILE="$(mktemp)"
SCRATCH_DIR="$(mktemp -d)"
cleanup() {
  git worktree remove --force "${SCRATCH_DIR}" 2>/dev/null || rm -rf "${SCRATCH_DIR}"
  rm -f "${CONTENT_FILE}"
}
trap cleanup EXIT

if [ "${HAS_NOTES_SECTION}" = "1" ]; then
  local_instructions_section PERSONAL-NOTES > "${CONTENT_FILE}"
  merge_saved_notes "${NOTES_PATH}" "${CONTENT_FILE}" replace_local_instructions_section PERSONAL-NOTES
else
  # No notes section yet: keep what a person wrote, without the sections and
  # headers session-start.sh generated, or the blank lines left after them.
  notes_lines < "${CLAUDE_LOCAL_MD}" | LC_ALL=C awk '
    /^<!-- BEGIN-[A-Z-]+(: .*)? -->$/ { generated = 1; next }
    /^<!-- END-[A-Z-]+ -->$/ { generated = 0; next }
    /^<!--$/ { header = 1 }
    header { if ($0 ~ /-->$/) header = 0; next }
    !generated
  ' | sed -e :a -e '/^\n*$/{$d;N;ba' -e '}' > "${CONTENT_FILE}"
fi

# PERSONAL_NOTES_REFERENCE is shared across worktrees (unlike HEAD/index), so
# this scratch worktree sees the fetch above.
git worktree add --detach "${SCRATCH_DIR}" "${PERSONAL_NOTES_REFERENCE}" --quiet

mkdir -p "${SCRATCH_DIR}/$(dirname "${NOTES_PATH}")"
cp "${CONTENT_FILE}" "${SCRATCH_DIR}/${NOTES_PATH}"
git -C "${SCRATCH_DIR}" add "${NOTES_PATH}"

if git -C "${SCRATCH_DIR}" diff --cached --quiet -- "${NOTES_PATH}"; then
  record_saved_notes "${NOTES_PATH}" < "${CONTENT_FILE}"
  echo "No changes to save - '${NOTES_PATH}' on '${NOTES_BRANCH}' (remote '${SHOWN_NOTES_REMOTE}') is already up to date."
  exit 0
fi

commit_personal_notes "${SCRATCH_DIR}" "Update personal notes"
# Push back to ACTIVE_NOTES_REMOTE (wherever the branch was actually read
# from above), not unconditionally to NOTES_REMOTE, so a save always lands on
# the same remote the notes came from - see fetch_personal_notes_branch.
push_notes_branch "${SCRATCH_DIR}" "${ACTIVE_NOTES_REMOTE}" "HEAD:${NOTES_BRANCH}"
[ "${HAS_NOTES_SECTION}" = "1" ] \
  || git update-ref "${SAVED_NOTES_REFERENCE}" "$(git -C "${SCRATCH_DIR}" rev-parse HEAD)" \
  || say_save_was_not_recorded
record_saved_notes "${NOTES_PATH}" < "${CONTENT_FILE}"

echo "Saved '${NOTES_PATH}' back to '${NOTES_BRANCH}' on '${SHOWN_NOTES_REMOTE}'."
