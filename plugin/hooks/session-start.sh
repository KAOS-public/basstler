#!/bin/bash
set -euo pipefail

# SessionStart hook. Writes CLAUDE.local.md at the project root from the
# personal-notes branch (default claude/personal-notes on origin; overridable by
# git config or environment, see ./README.md): basstler's session rules, the
# notes, this branch's PR progress, and this branch's plan item with the plan's
# standing rules. Also
# syncs personal settings and git identity, keeps the package environment
# installed, stamps the plan state SHA for plan-updates-since.sh, fast-forwards
# the default branch to the upstream (see basstler.maintenance.default_branch_sync),
# brings the fork's upstream-reviews Action to this session's release, and
# prints a summary of what it did. Never fails the session on a setup gap.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# A session outside any repository has nothing to set up; the configuration would
# refuse it, which must not fail the session.
git -C "${CLAUDE_PROJECT_DIR:-.}" rev-parse --is-inside-work-tree > /dev/null 2>&1 || exit 0
source "${SCRIPT_DIR}/resolve-personal-notes-config.sh"
source "${SCRIPT_DIR}/session-start-messages.sh"
# Limits what one git network command of the package may take in all, so a slow download
# does not cost the other rows (basstler.git.environment.GitBasstlerVariable.SESSION_WAITS).
export BASSTLER_SESSION_WAITS=true

# Tell later commands where the plugin is (CLAUDE_ENV_FILE is SessionStart-only). Claude
# Code can replace the plugin's directory by a renamed sibling (basstler~g2) while the
# session runs, so every later read of the file looks for the newest sibling if it is gone.
if [ -n "${CLAUDE_ENV_FILE:-}" ]; then
  printf 'export BASSTLER_PLUGIN_ROOT=%q\n' "${PLUGIN_ROOT}" >> "${CLAUDE_ENV_FILE}"
  cat >> "${CLAUDE_ENV_FILE}" <<'RECOVER_PLUGIN_ROOT'
if [ ! -d "${BASSTLER_PLUGIN_ROOT}" ]; then
  _basstler_parent="$(dirname "${BASSTLER_PLUGIN_ROOT}")"
  _basstler_stem="$(basename "${BASSTLER_PLUGIN_ROOT}")"
  _basstler_stem="${_basstler_stem%%~*}"
  _basstler_current="$(for _basstler_candidate in "${_basstler_parent}/${_basstler_stem}"~* "${_basstler_parent}/${_basstler_stem}"; do
    [ -f "${_basstler_candidate}/hooks/session-start.sh" ] && printf '%s\n' "${_basstler_candidate}"
  done | sort -V | tail -n 1)"
  if [ -n "${_basstler_current}" ]; then
    export BASSTLER_PLUGIN_ROOT="${_basstler_current}"
  fi
  unset _basstler_parent _basstler_stem _basstler_current _basstler_candidate
fi
RECOVER_PLUGIN_ROOT
fi

# A remote that says nothing must not hold the session. As long as
# basstler.network_timeout.NETWORK_TIMEOUT, which the package's own fetches take.
NETWORK_LIMIT_SECONDS=10

# fetch_notes_in_package: follows origin's pointer to where the notes live and fetches
# them in one run of the package, which asks origin once where it answers. Sets what
# fetch_notes_in_shell sets, or nothing and returns 1 where the package cannot run it.
fetch_notes_in_package() {
  local rows label value serving="" notes_remote_is_silent=""
  rows="$("${BASSTLER_PYTHON}" -m "${SESSION_NOTES_MODULE}" \
    --retry "${RETRY_COMMAND}" 2>/dev/null)" || return 1
  rows="${rows//$'\r'/}"
  case "${rows}" in
    pointer$'\t'*) ;;
    *) return 1 ;;
  esac
  while IFS=$'\t' read -r label value; do
    case "${label}" in
      pointer) NOTES_REPOSITORY_POINTER_STATE="${value}" ;;
      pointed) SHOWN_NOTES_REPOSITORY_POINTED="${value}" ;;
      credential) POINTER_HOLDS_CREDENTIAL=1 ;;
      remote | upstream) serving="${label}" SHOWN_NOTES_REMOTE="${value}" ;;
      silent-remote) notes_remote_is_silent=1 ;;
      silent) remember_silent_remote "${value}" "${NETWORK_LIMIT_SECONDS}" ;;
      access) NOTES_ACCESS="${NOTES_ACCESS:+${NOTES_ACCESS}${LINE_BREAK}}${value}" ;;
    esac
  done <<< "${rows}"
  # The rows show no credential, so the remote itself is the one resolved here.
  resolve_notes_remote
  case "${serving}" in
    remote) ACTIVE_NOTES_REMOTE="${NOTES_REMOTE}" ;;
    upstream) ACTIVE_NOTES_REMOTE="${SHOWN_NOTES_REMOTE}" ;;
    *) NOTES_FETCHED=0 ;;
  esac
  [ -z "${notes_remote_is_silent}" ] \
    || remember_silent_remote "${NOTES_REMOTE}" "${NETWORK_LIMIT_SECONDS}"
}

# fetch_notes_in_shell: the same where the package is not installed yet, or is of a
# release without that module.
fetch_notes_in_shell() {
  follow_notes_repository_pointer
  if [ "${SHOWN_NOTES_REPOSITORY_POINTED}" != "${NOTES_REPOSITORY_POINTED}" ]; then
    POINTER_HOLDS_CREDENTIAL=1
  fi
  NOTES_ACCESS="$(notes_repository_access "${RETRY_COMMAND}")"
  fetch_personal_notes_branch || NOTES_FETCHED=0
}

LINE_BREAK=$'\n'
RETRY_COMMAND="\"\${BASSTLER_PLUGIN_ROOT}/hooks/session-start.sh\""
SHOWN_NOTES_REPOSITORY_POINTED=""
POINTER_HOLDS_CREDENTIAL=0
ACTIVE_NOTES_REMOTE=""
# In a cloud session, how to attach a notes repository it cannot reach; empty otherwise.
NOTES_ACCESS=""
NOTES_FETCHED=1
fetch_notes_in_package || fetch_notes_in_shell
NOTES_NOT_READ="$(notes_line_not_reached)"

case "${NOTES_REPOSITORY_POINTER_STATE}" in
  followed)
    SUMMARY_NOTES_REPOSITORY="$(notes_repository_line_followed "${SHOWN_NOTES_REPOSITORY_POINTED}")" ;;
  names-origin)
    SUMMARY_NOTES_REPOSITORY="$(notes_repository_line_names_origin "${SHOWN_NOTES_REPOSITORY_POINTED}")" ;;
  unreadable)
    SUMMARY_NOTES_REPOSITORY="$(notes_repository_line_unreadable "${NOTES_REPOSITORY_POINTER_PATH}")" ;;
  *)
    SUMMARY_NOTES_REPOSITORY=""
    ORIGIN_SILENT_SECONDS="$(seconds_without_answer origin)"
    if [ -n "${ORIGIN_SILENT_SECONDS}" ]; then
      SUMMARY_NOTES_REPOSITORY="$(notes_repository_line_not_checked "${ORIGIN_SILENT_SECONDS}")"
    fi ;;
esac
POINTER_CREDENTIAL_WARNING=""
if [ "${POINTER_HOLDS_CREDENTIAL}" = 1 ]; then
  POINTER_CREDENTIAL_WARNING="$(printf '\n    %s' \
    "$(notes_repository_line_credential_in_pointer "${NOTES_REPOSITORY_POINTER_PATH}")")"
fi

if [ -z "${NOTES_ACCESS}" ] && ! named_repository_serves_the_notes; then
  if ! notes_repository_is_reachable; then
    NOTES_ACCESS="$(notes_not_served_line "${RETRY_COMMAND}")"
  elif [ "${NOTES_FETCHED}" = 1 ]; then
    NOTES_ACCESS="$(notes_not_served_line "${RETRY_COMMAND}")"
    NOTES_NOT_READ="not found"
  fi
fi

if [ "${NOTES_FETCHED}" = 0 ]; then
  # Said, so a session never starts without its notes and no word why.
  SUMMARY_NOTES=""
  SILENT_SECONDS="$(seconds_without_answer "${NOTES_REMOTE}")"
  if [ -z "${SILENT_SECONDS}" ] && [ -z "${NOTES_ACCESS}" ]; then
    SILENT_SECONDS="$(seconds_without_answer "$(current_branch_upstream_remote)")"
  fi
  if [ -n "${SILENT_SECONDS}" ]; then
    SUMMARY_NOTES="$(notes_line_no_answer "${SILENT_SECONDS}")"
    if local_instructions_have_section PERSONAL-NOTES; then
      SUMMARY_NOTES="$(notes_line_no_answer_earlier_notes "${SILENT_SECONDS}")"
    fi
    # The line above is about origin then.
    [ "${NOTES_REMOTE}" != origin ] || SUMMARY_NOTES_REPOSITORY=""
  elif [ -n "${NOTES_ACCESS}" ]; then
    SUMMARY_NOTES="${NOTES_NOT_READ}"
  fi
  if [ -n "${SUMMARY_NOTES}" ] || [ -n "${SUMMARY_NOTES_REPOSITORY}" ]; then
    printf 'session-start.sh summary:\n'
    if [ -n "${SUMMARY_NOTES}" ]; then
      printf '  personal notes:  %s\n' "${SUMMARY_NOTES}"
    fi
    if [ -n "${NOTES_ACCESS}" ]; then
      printf '    %s\n' "${NOTES_ACCESS}"
    fi
    if [ -n "${SUMMARY_NOTES_REPOSITORY}" ]; then
      printf '  notes repository: %s\n' \
        "${SUMMARY_NOTES_REPOSITORY}${POINTER_CREDENTIAL_WARNING}"
    fi
  fi
  exit 0
fi

# One hop only: a notes repository pointing on again is reported, never followed.
if [ "${NOTES_REPOSITORY_POINTER_STATE}" = followed ] && named_repository_serves_the_notes \
    && git cat-file -e "${PERSONAL_NOTES_REFERENCE}:${NOTES_REPOSITORY_POINTER_PATH}" 2>/dev/null; then
  SUMMARY_NOTES_REPOSITORY="$(notes_repository_line_second_pointer "${SHOWN_NOTES_REPOSITORY_POINTED}")"
fi

# Reads below use PERSONAL_NOTES_REFERENCE, which later fetches leave alone.
record_plan_state_sync_stamp

CURRENT_BRANCH="$(git rev-parse --abbrev-ref HEAD)"
# Safe inside <!-- --> headers; lookups still use CURRENT_BRANCH.
CURRENT_BRANCH_FOR_COMMENT="${CURRENT_BRANCH//-->/}"

# The sections the hook writes itself, which close the local instructions, and all the
# local instructions once this session start has written them.
OUTPUT_FILE="$(mktemp)"
WRITTEN_INSTRUCTIONS="$(mktemp)"
trap 'rm -f "${OUTPUT_FILE}" "${WRITTEN_INSTRUCTIONS}"' EXIT
WROTE_ANYTHING=0

# The remote whose notes this session start reads, whatever a later fetch reads.
NOTES_READ_FROM="${SHOWN_NOTES_REMOTE}"
# SUMMARY_* lines are printed at the end; the rest are set on every path below.
SUMMARY_PROGRESS="not applicable (no current PR on this branch)"

# Installs the package environment only where something is missing; never
# fatal. Runs before the plan section and the setup check, which rely on it.
# Holds the install lock, so a skill started while this runs waits for it.
ensure_basstler_environment() {
  ensure_basstler_package || true
  case "${BASSTLER_PACKAGE_STATE}" in
    current)
      SUMMARY_DEPENDENCIES="$(dependencies_line_already_installed \
        "${BASSTLER_ENVIRONMENT_DIRECTORY}")" ;;
    created)
      SUMMARY_DEPENDENCIES="$(dependencies_line_environment_created \
        "${BASSTLER_ENVIRONMENT_DIRECTORY}" "${BASSTLER_PACKAGE_REQUIREMENTS}")" ;;
    installed)
      SUMMARY_DEPENDENCIES="$(dependencies_line_installed \
        "${BASSTLER_PACKAGE_REQUIREMENTS}" "${BASSTLER_ENVIRONMENT_DIRECTORY}")" ;;
    environment-failed)
      SUMMARY_DEPENDENCIES="$(dependencies_line_environment_not_created \
        "${BASSTLER_ENVIRONMENT_DIRECTORY}" \
        "$(printf '%s' "${BASSTLER_ENVIRONMENT_OUTPUT}" | tail -1)" \
        "${BASSTLER_PYTHON_REQUIREMENT}")" ;;
    install-failed)
      SUMMARY_DEPENDENCIES="$(dependencies_line_install_failed \
        "${BASSTLER_PACKAGE_REQUIREMENTS}" "${BASSTLER_ENVIRONMENT_DIRECTORY}" \
        "$(printf '%s' "${BASSTLER_INSTALL_OUTPUT}" | tail -1)" \
        "${BASSTLER_INSTALL_COMMAND[*]}")" ;;
    locked)
      SUMMARY_DEPENDENCIES="$(dependencies_line_install_running \
        "${BASSTLER_INSTALL_LOCK}")" ;;
    lock-unavailable)
      SUMMARY_DEPENDENCIES="$(basstler_package_failure_line)" ;;
    release-not-named)
      SUMMARY_DEPENDENCIES="$(dependencies_line_release_not_named "${PLUGIN_ROOT}")" ;;
    *)
      SUMMARY_DEPENDENCIES="$(dependencies_line_not_checked)" ;;
  esac
  # An address the package is installed from may hold a credential.
  SUMMARY_DEPENDENCIES="$(printf '%s' "${SUMMARY_DEPENDENCIES}" | text_without_credentials)"
}

# Empty where the package is recorded complete: a session-start step then looks into the
# environment, in the Python that runs the other steps too.
SUMMARY_DEPENDENCIES=""
package_is_recorded_complete || ensure_basstler_environment

# After the install, so it names the environment's interpreter once one exists.
# The environment's directory too, so a command run in another repository the
# session has attached runs this one rather than creating its own.
if [ -n "${CLAUDE_ENV_FILE:-}" ]; then
  {
    printf 'export BASSTLER_PYTHON=%q\n' "${BASSTLER_PYTHON}"
    printf 'export BASSTLER_ENVIRONMENT_DIRECTORY=%q\n' "${BASSTLER_ENVIRONMENT_DIRECTORY}"
  } >> "${CLAUDE_ENV_FILE}"
fi

PROGRESS_PATH="$(pr_progress_path || true)"
if [ -n "${PROGRESS_PATH}" ]; then
  cat <<PROGRESS_HEADER >> "${OUTPUT_FILE}"
<!--
PR progress for branch '${CURRENT_BRANCH_FOR_COMMENT}', from '${NOTES_BRANCH}'
(${PROGRESS_PATH}) on '${SHOWN_NOTES_REMOTE}'. Holds only the plan, what is
done and what is next - history belongs in the commits and on the pull
request; save-pr-progress.sh refuses notes over the limit in
${PLAN_SIZE_LIMITS_MODULE}. Edit between the markers, then run
  "\${BASSTLER_PLUGIN_ROOT}/hooks/save-pr-progress.sh"
-->
<!-- BEGIN-PR-PROGRESS -->
PROGRESS_HEADER
  if git cat-file -e "${PERSONAL_NOTES_REFERENCE}:${PROGRESS_PATH}" 2>/dev/null; then
    saved_notes_text "${PERSONAL_NOTES_REFERENCE}:${PROGRESS_PATH}" >> "${OUTPUT_FILE}"
    SUMMARY_PROGRESS="loaded for branch '${CURRENT_BRANCH}' (${PROGRESS_PATH})"
  else
    cat <<'SCAFFOLD' >> "${OUTPUT_FILE}"
No progress recorded yet for this branch. Initialize it now as three short
lists - Plan, Done, Next - and keep it current as you work.
SCAFFOLD
    SUMMARY_PROGRESS="no saved progress yet for branch '${CURRENT_BRANCH}' - scaffold written"
  fi
  echo "<!-- END-PR-PROGRESS -->" >> "${OUTPUT_FILE}"
  WROTE_ANYTHING=1
fi

# Every plan records its merged items done and drops them before this branch's
# item is read. The clone then holds the notes as pushed.
SUMMARY_MERGED_ITEMS="$(merged_items_line_no_plans)"
if git cat-file -e "${PERSONAL_NOTES_REFERENCE}:${PLANS_DIR}" 2>/dev/null; then
  if RECORDED_MERGED_ITEMS="$("${BASSTLER_PYTHON}" -m "${PLAN_MERGED_ITEMS_MODULE}" \
      "${PLAN_MERGED_ITEMS_EVERY_PLAN_COMMAND}" --project-root "${PROJECT_ROOT}" \
      --has-fetched-notes)"; then
    record_plan_state_sync_stamp
    SUMMARY_MERGED_ITEMS="${RECORDED_MERGED_ITEMS}"
  else
    SUMMARY_MERGED_ITEMS="$(merged_items_line_not_checked)"
  fi
fi

SUMMARY_RECOMMENDED_MODELS="$(recommended_models_line_not_applicable)"
PLAN_ID="$(plan_id_for_branch "${CURRENT_BRANCH}" || true)"

# No plan item: say which case (untrackable branch, no item here, no plans).
if [ -z "${PLAN_ID}" ]; then
  if ! branch_can_hold_plan_item "${CURRENT_BRANCH}"; then
    SUMMARY_PLAN="$(plan_line_not_applicable)"
  elif plan_branch_index_exists; then
    SUMMARY_PLAN="$(plan_line_no_item_tracks_branch "${CURRENT_BRANCH}" "$(tracked_plan_count)")"
  else
    SUMMARY_PLAN="$(plan_line_no_plans_tracked "${NOTES_BRANCH}")"
  fi
else
  PLAN_MANIFEST_PATH="$(plan_manifest_path "${PLAN_ID}")"
  PLAN_ROADMAP_PATH="$(plan_roadmap_path "${PLAN_ID}")"
  # Replaced below unless the indexed manifest is missing.
  SUMMARY_PLAN="$(plan_line_manifest_missing "${PLAN_ID}" "${PLAN_MANIFEST_PATH}" "${NOTES_BRANCH}")"
  if git cat-file -e "${PERSONAL_NOTES_REFERENCE}:${PLAN_MANIFEST_PATH}" 2>/dev/null; then
    [ "${WROTE_ANYTHING}" = "1" ] && printf '\n' >> "${OUTPUT_FILE}"
    # `|| true`: a plan without tracking_issue must not kill the hook.
    TRACKING_ISSUE="$(git show "${PERSONAL_NOTES_REFERENCE}:${PLAN_MANIFEST_PATH}" 2>/dev/null \
      | grep -oE '^tracking_issue:[[:space:]]*[0-9]+' | head -1 \
      | grep -oE '[0-9]+$' || true)"
    if [ -n "${TRACKING_ISSUE}" ]; then
      TRACKING_ISSUE_NOTE="Structural changes (a wave, a deferral, a split, a reprioritization) are
the user's call: ask first, then edit the manifest and comment on tracking
issue #${TRACKING_ISSUE}. While working an item of this plan, read that issue's
comments before each push - an issue cannot be subscribed to."
    else
      TRACKING_ISSUE_NOTE="This plan has no tracking_issue set, so there is no coordination
mailbox for structural changes yet - edit the manifest directly as usual."
    fi
    # Load only this branch's item; the rest costs context every turn.
    MANIFEST_COPY="$(mktemp)"
    git show "${PERSONAL_NOTES_REFERENCE}:${PLAN_MANIFEST_PATH}" > "${MANIFEST_COPY}"
    if ! PLAN_ITEM="$("${BASSTLER_PYTHON}" -m "${PLAN_MANIFEST_TOOLS_MODULE}" item \
        "${MANIFEST_COPY}" --branch "${CURRENT_BRANCH}" 2>&1)"; then
      PLAN_ITEM="(could not read this branch's item: ${PLAN_ITEM})"
    fi
    if UNMODELLED_ITEMS="$("${BASSTLER_PYTHON}" -m "${PLAN_MANIFEST_TOOLS_MODULE}" \
        "${PLAN_UNMODELLED_ITEMS_COMMAND}" "${MANIFEST_COPY}")"; then
      if [ -n "${UNMODELLED_ITEMS}" ]; then
        SUMMARY_RECOMMENDED_MODELS="$(recommended_models_line_unset "${PLAN_ID}" "${UNMODELLED_ITEMS}")"
      else
        SUMMARY_RECOMMENDED_MODELS="$(recommended_models_line_all_set "${PLAN_ID}")"
      fi
    else
      SUMMARY_RECOMMENDED_MODELS="$(recommended_models_line_not_checked)"
    fi
    rm -f "${MANIFEST_COPY}"
    cat <<PLAN_HEADER >> "${OUTPUT_FILE}"
<!--
This branch's item in plan '${PLAN_ID}', read from '${NOTES_BRANCH}'
(${PLAN_MANIFEST_PATH}) on remote '${SHOWN_NOTES_REMOTE}' by
session-start.sh, followed by the plan's standing rules (${PLAN_ROADMAP_PATH}).
Read-only: editing it here changes nothing. To read another item, run
  "\${BASSTLER_PYTHON}" -m ${PLAN_MANIFEST_TOOLS_MODULE} item <manifest-file> --id <item-id>
on a copy from 'git show ${PERSONAL_NOTES_REFERENCE}:${PLAN_MANIFEST_PATH}' after fetching
'${NOTES_BRANCH}' - never read the whole manifest when one item will do.
To change the plan, record the item with basstler.plan.item_bootstrap's 'record', or
fetch both files fresh, note the commit read (git rev-parse ${PERSONAL_NOTES_REFERENCE}),
edit them, and run
  "\${BASSTLER_PLUGIN_ROOT}/hooks/save-plan.sh" ${PLAN_ID} --manifest <file> --roadmap <file> --read-at <commit>
which keeps other writers' edits to other items, refuses one to an item you also
changed, drops landed items, removes a plan with none left, and refuses a plan
over the limits in ${PLAN_SIZE_LIMITS_MODULE}. The save's push rebuilds the
plan's page on the plan site.

${TRACKING_ISSUE_NOTE}
-->
<!-- BEGIN-PLAN-ITEM: ${PLAN_ID} -->
${PLAN_ITEM}
<!-- END-PLAN-ITEM -->
PLAN_HEADER
    if git cat-file -e "${PERSONAL_NOTES_REFERENCE}:${PLAN_ROADMAP_PATH}" 2>/dev/null; then
      printf '\n' >> "${OUTPUT_FILE}"
      git show "${PERSONAL_NOTES_REFERENCE}:${PLAN_ROADMAP_PATH}" >> "${OUTPUT_FILE}"
    fi
    WROTE_ANYTHING=1
    SUMMARY_PLAN="$(plan_line_tracked "${PLAN_ID}" "${TRACKING_ISSUE:-none}")"
  fi
fi

# Git identity from the notes branch, only where the clone has no local one: the
# identity of the account this session works as. None is written while the package cannot
# tell whose that is, which leaves GIT_IDENTITY_PATH empty: one of the wrong person would
# stay in the clone.
fill_in_git_identity() {
  local recorded_identity local_identity name email
  if ! GIT_IDENTITY_PATH="$(git_identity_path_from_package)"; then
    SUMMARY_GIT_IDENTITY="$(git_identity_line_not_checked "${GIT_IDENTITY_MODULE}")"
  elif ! recorded_git_identity_exists "${GIT_IDENTITY_PATH}"; then
    SUMMARY_GIT_IDENTITY="$(git_identity_line_not_recorded \
      "${NOTES_BRANCH}" "${GIT_IDENTITY_PATH}")"
  elif ! recorded_identity="$(recorded_git_identity "${GIT_IDENTITY_PATH}")"; then
    SUMMARY_GIT_IDENTITY="$(git_identity_line_incomplete \
      "${GIT_IDENTITY_PATH}" "${NOTES_BRANCH}")"
  elif local_identity="$(repository_local_git_identity)"; then
    IFS=$'\t' read -r name email <<< "${local_identity}"
    SUMMARY_GIT_IDENTITY="$(git_identity_line_already_set \
      "$(format_git_identity "${name}" "${email}")")"
  else
    IFS=$'\t' read -r name email <<< "${recorded_identity}"
    git config --local user.name "${name}"
    git config --local user.email "${email}"
    SUMMARY_GIT_IDENTITY="$(git_identity_line_written "${NOTES_BRANCH}" \
      "${GIT_IDENTITY_PATH}" "$(format_git_identity "${name}" "${email}")")"
  fi
}

fill_in_git_identity

# Personal settings, copied to .claude/settings.local.json unless edited locally.
SUMMARY_SETTINGS="none on '${NOTES_BRANCH}' (${PERSONAL_SETTINGS_PATH})"
if git cat-file -e "${PERSONAL_NOTES_REFERENCE}:${PERSONAL_SETTINGS_PATH}" 2>/dev/null; then
  if personal_settings_are_locally_modified; then
    SUMMARY_SETTINGS="kept local edits to ${LOCAL_SETTINGS_RELATIVE_PATH} - run save-personal-settings.sh to push them"
  else
    mkdir -p "$(dirname "${LOCAL_SETTINGS_JSON}")"
    git show "${PERSONAL_NOTES_REFERENCE}:${PERSONAL_SETTINGS_PATH}" > "${LOCAL_SETTINGS_JSON}"
    record_personal_settings_sync
    SUMMARY_SETTINGS="synced to ${LOCAL_SETTINGS_RELATIVE_PATH}"
  fi
fi

# An old file that is neither what the last session start wrote nor what this one writes
# may hold edits nobody saved, so a copy is kept, and the newest of them stay. The state is
# this worktree's own (basstler.locations.WorktreeStateLocation), as the file is.
UNSAVED_COPIES_KEPT=20
SUMMARY_UNSAVED_EDITS=""
WORKTREE_STATE="$(git -C "${PROJECT_ROOT}" rev-parse --absolute-git-dir)/basstler"
WRITTEN_HASH_FILE="${WORKTREE_STATE}/written-local-instructions-hash"
UNSAVED_COPIES="${WORKTREE_STATE}/unsaved-local-instructions"
UNSAVED_COPY=""
# CLOSING_INSTRUCTIONS: the end of the local instructions, empty where nothing may replace
# them.
CLOSING_INSTRUCTIONS="${OUTPUT_FILE}"

# Without carriage returns, which an editor may add to every line; read as bytes, since
# macOS's tr stops at one that is no UTF-8.
hash_of_lines() { LC_ALL=C tr -d '\r' < "$1" | git hash-object --stdin; }

# keep_unsaved_edits: copies the old file before a step replaces it, and has none replace
# it where it could not be copied. One that cannot be read counts as edited: a copy too
# many loses nothing.
keep_unsaved_edits() {
  OLD_HASH="$(hash_of_lines "${CLAUDE_LOCAL_MD}")" || OLD_HASH="unknown"
  [ "${OLD_HASH}" != "$(cat "${WRITTEN_HASH_FILE}" 2>/dev/null)" ] || return 0
  UNSAVED_COPY="${UNSAVED_COPIES}/$(date -u +%Y%m%dT%H%M%SZ)-${OLD_HASH:0:12}.md"
  if ! { mkdir -p "${UNSAVED_COPIES}" && cp "${CLAUDE_LOCAL_MD}" "${UNSAVED_COPY}"; }; then
    SUMMARY_UNSAVED_EDITS="$(unsaved_edits_line_not_copied "${UNSAVED_COPY}")"
    UNSAVED_COPY=""
    CLOSING_INSTRUCTIONS=""
  fi
}

# name_unsaved_edits <hash>: names the copy, unless the file with that hash, which this
# session start wrote, holds the same.
name_unsaved_edits() {
  local kept_copies
  [ -n "${UNSAVED_COPY}" ] || return 0
  if [ "${OLD_HASH}" = "$1" ]; then
    rm -f "${UNSAVED_COPY}"
    return 0
  fi
  SUMMARY_UNSAVED_EDITS="$(unsaved_edits_line_copied "${UNSAVED_COPY}")"
  kept_copies=("${UNSAVED_COPIES}"/*.md)
  while [ "${#kept_copies[@]}" -gt "${UNSAVED_COPIES_KEPT}" ]; do
    rm -f "${kept_copies[0]}" || true
    kept_copies=("${kept_copies[@]:1}")
  done
}

if [ -d "${CLAUDE_LOCAL_MD}" ]; then
  CLOSING_INSTRUCTIONS=""
elif [ -s "${CLAUDE_LOCAL_MD}" ]; then
  keep_unsaved_edits
fi

# personal_notes_exist: whether the fetched notes branch holds the notes file.
personal_notes_exist() {
  git cat-file -e "${PERSONAL_NOTES_REFERENCE}:${NOTES_PATH}" 2>/dev/null
}

# print_marked_section: standard input between the markers of the section $1.
print_marked_section() {
  printf '<!-- BEGIN-%s -->\n' "$1"
  cat
  printf '<!-- END-%s -->\n' "$1"
}

# print_local_instructions_in_shell: the session rules, the notes and the closing
# sections, for a session whose package could not write them.
print_local_instructions_in_shell() {
  local separator=""
  if [ -f "${SESSION_RULES_FILE}" ]; then
    print_marked_section SESSION-RULES < "${SESSION_RULES_FILE}"
    separator="${LINE_BREAK}"
  fi
  if personal_notes_exist; then
    printf '%s' "${separator}"
    saved_notes_text "${PERSONAL_NOTES_REFERENCE}:${NOTES_PATH}" \
      | print_marked_section PERSONAL-NOTES
    separator="${LINE_BREAK}"
  fi
  if [ -s "${OUTPUT_FILE}" ]; then
    printf '%s' "${separator}"
    cat "${OUTPUT_FILE}"
  fi
}

# notes_row_in_shell: the row on the notes where the package wrote none.
notes_row_in_shell() {
  if personal_notes_exist; then
    printf "  personal notes:  loaded from '%s' (%s) on '%s'" \
      "${NOTES_BRANCH}" "${NOTES_PATH}" "${NOTES_READ_FROM}"
  else
    printf '  personal notes:  not found'
  fi
}

# The playbook's session-start steps, each printing its own row and some writing a section
# of the local instructions, given the arguments. A run that continues another reads the
# rows printed so far. Never fatal: a runner that cannot run leaves those rows, and one
# saying so, and STEPS_RUN_FAILED set.
SESSION_START_ROWS=""
STEPS_RUN_FAILED=""
run_session_start_steps() {
  local errors rows
  errors="$(mktemp)"
  if rows="$(printf '%s' "${SESSION_START_ROWS}" \
      | BASSTLER_ENVIRONMENT_DIRECTORY="${BASSTLER_ENVIRONMENT_DIRECTORY}" \
        BASSTLER_CLOSING_INSTRUCTIONS="${CLOSING_INSTRUCTIONS}" \
        BASSTLER_LOCAL_INSTRUCTIONS_COPY="${WRITTEN_INSTRUCTIONS}" \
        "${BASSTLER_PYTHON}" -m "${SESSION_START_MODULE}" "$@" 2> "${errors}")"; then
    SESSION_START_ROWS="${rows}"
    STEPS_RUN_FAILED=""
  else
    STEPS_RUN_FAILED=1
    rows="$(session_start_rows_not_labelled "steps" "${SESSION_START_ROWS}")"
    SESSION_START_ROWS="${rows}${rows:+
}  steps:           $(session_start_steps_line_not_run \
      "$(tail -n 1 "${errors}")" \
      "\"\${BASSTLER_PYTHON}\" -m ${SESSION_START_MODULE}")"
  fi
  rm -f "${errors}"
}

run_session_start_steps
DEPENDENCIES_ROW="$(session_start_rows_labelled "dependencies" "${SESSION_START_ROWS}")"
# The record was wrong, or no step looked: ready the package as if there were none, then
# do what could not be done without it. The run of the steps is continued where something
# was installed, and where it failed: another session may have installed what it lacked.
READIED_PACKAGE=""
if [ -z "${SUMMARY_DEPENDENCIES}${DEPENDENCIES_ROW}" ]; then
  ensure_basstler_environment
  READIED_PACKAGE="${BASSTLER_PACKAGE_STATE}${STEPS_RUN_FAILED:+ after a failed run}"
fi
# Also where nothing was installed here: another session may have completed the package.
[ -n "${GIT_IDENTITY_PATH}" ] || fill_in_git_identity
case "${READIED_PACKAGE}" in
  installed* | created* | "current after a failed run")
    run_session_start_steps --continues-earlier-run ;;
esac

# Where no step could write them, or not the rules or the notes, the shell does.
NOTES_ROWS="$(session_start_rows_labelled "personal notes" "${SESSION_START_ROWS}")"
RULES_ROW="$(session_start_rows_labelled "session rules" "${SESSION_START_ROWS}")"
SESSION_START_ROWS="$(session_start_rows_not_labelled "personal notes" "${SESSION_START_ROWS}")"
SHELL_WRITES_INSTRUCTIONS=""
case "${NOTES_ROWS}${RULES_ROW}" in
  *"not checked - "*) SHELL_WRITES_INSTRUCTIONS=1 ;;
esac
# A package older than the steps, which an install that failed left in place, has no row.
if [ -z "${NOTES_ROWS}" ]; then
  SHELL_WRITES_INSTRUCTIONS=1
fi
if [ -n "${SHELL_WRITES_INSTRUCTIONS}" ]; then
  NOTES_ROWS="$(notes_row_in_shell)"
  SESSION_START_ROWS="$(session_start_rows_not_labelled "session rules" "${SESSION_START_ROWS}")"
fi
if [ -n "${SHELL_WRITES_INSTRUCTIONS}" ] && [ -n "${CLOSING_INSTRUCTIONS}" ]; then
  print_local_instructions_in_shell > "${WRITTEN_INSTRUCTIONS}"
  [ ! -s "${WRITTEN_INSTRUCTIONS}" ] \
    || cp -f "${WRITTEN_INSTRUCTIONS}" "${CLAUDE_LOCAL_MD}"
fi
if [ -s "${WRITTEN_INSTRUCTIONS}" ]; then
  NEW_HASH="$(hash_of_lines "${WRITTEN_INSTRUCTIONS}")" || NEW_HASH="not-read"
  name_unsaved_edits "${NEW_HASH}"
  if ! { mkdir -p "${WORKTREE_STATE}" \
      && printf '%s\n' "${NEW_HASH}" > "${WRITTEN_HASH_FILE}"; }; then
    SUMMARY_UNSAVED_EDITS="${SUMMARY_UNSAVED_EDITS:+${SUMMARY_UNSAVED_EDITS}
    }$(unsaved_edits_line_not_recorded "${WRITTEN_HASH_FILE}")"
  fi
  # What this session read, which a save compares with what another session saved since.
  SHOWN_NOTES_REMOTE="${NOTES_READ_FROM}"
  if local_instructions_have_section PERSONAL-NOTES; then
    local_instructions_section PERSONAL-NOTES | record_read_notes "${NOTES_PATH}" || true
  else
    git update-ref -d "$(read_notes_reference "${NOTES_PATH}")" || true
  fi
  if [ -n "${PROGRESS_PATH}" ]; then
    local_instructions_section PR-PROGRESS | record_read_notes "${PROGRESS_PATH}" || true
  fi
elif [ -n "${UNSAVED_COPY}" ]; then
  # Nothing replaced the old file.
  rm -f "${UNSAVED_COPY}"
fi

if [ -n "${SUMMARY_DEPENDENCIES}" ]; then
  DEPENDENCIES_ROW="  dependencies:    ${SUMMARY_DEPENDENCIES}"
fi
SESSION_START_ROWS="$(session_start_rows_not_labelled "dependencies" "${SESSION_START_ROWS}")"
# The rows with a place of their own in the summary; the others stay together. The site
# repository's and the local service's are listed below the plan site's, where it has one.
PLAN_SITE_ROWS="$(session_start_rows_labelled "plan site" "${SESSION_START_ROWS}")"
SESSION_START_ROWS="$(session_start_rows_not_labelled "plan site" "${SESSION_START_ROWS}")"
if [ -n "${PLAN_SITE_ROWS}" ]; then
  for LISTED_LABEL in "site access" "site workflow" "merge workflow" "local service"; do
    LISTED_LINES="$(session_start_row_as_listed "${LISTED_LABEL}" "${SESSION_START_ROWS}")"
    PLAN_SITE_ROWS="${PLAN_SITE_ROWS}${LISTED_LINES:+
${LISTED_LINES}}"
    SESSION_START_ROWS="$(session_start_rows_not_labelled "${LISTED_LABEL}" "${SESSION_START_ROWS}")"
  done
fi
if personal_notes_exist; then
  # A notes repository read without being attached still refuses this session's saves.
  NOTES_ROWS="${NOTES_ROWS}${NOTES_ACCESS:+
    ${NOTES_ACCESS}}"
elif ! named_repository_serves_the_notes; then
  NOTES_ROWS="$(printf '  personal notes:  %s\n    %s' "${NOTES_NOT_READ}" "${NOTES_ACCESS}")"
fi
if [ -n "${SUMMARY_NOTES_REPOSITORY}" ]; then
  NOTES_ROWS="${NOTES_ROWS:+${NOTES_ROWS}
}  notes repository: ${SUMMARY_NOTES_REPOSITORY}${POINTER_CREDENTIAL_WARNING}"
fi
CITED_NAMES_ROW="$(session_start_rows_labelled "cited names" "${SESSION_START_ROWS}")"
SESSION_START_ROWS="$(session_start_rows_not_labelled "cited names" "${SESSION_START_ROWS}")"
DEFAULT_BRANCH_ROW="$(session_start_rows_labelled "default branch" "${SESSION_START_ROWS}")"
PLUGIN_UPDATES_ROW="$(session_start_rows_labelled "plugin updates" "${SESSION_START_ROWS}")"
RELEASE_ROW="$(session_start_rows_labelled "release" "${SESSION_START_ROWS}")"
ENVIRONMENTS_ROW="$(session_start_rows_labelled "environments" "${SESSION_START_ROWS}")"
SETUP_ROW="$(session_start_rows_labelled "setup" "${SESSION_START_ROWS}")"
SESSION_START_ROWS="$(session_start_rows_not_labelled "default branch" "${SESSION_START_ROWS}")"
SESSION_START_ROWS="$(session_start_rows_not_labelled "plugin updates" "${SESSION_START_ROWS}")"
SESSION_START_ROWS="$(session_start_rows_not_labelled "release" "${SESSION_START_ROWS}")"
SESSION_START_ROWS="$(session_start_rows_not_labelled "environments" "${SESSION_START_ROWS}")"
SESSION_START_ROWS="$(session_start_rows_not_labelled "setup" "${SESSION_START_ROWS}")"
# Never left out: a runner that failed, or one of an older package an install that failed
# left in place, has no such rows.
CITED_NAMES_ROW="${CITED_NAMES_ROW:-  cited names:     $(cited_names_line_not_checked \
  "${DOCUMENT_REFERENCES_MODULE}")}"
RELEASE_ROW="${RELEASE_ROW:-  release:         $(session_start_step_line_not_checked)}"
ENVIRONMENTS_ROW="${ENVIRONMENTS_ROW:-  environments:    $(session_start_step_line_not_checked)}"
if [ -z "${SETUP_ROW}" ]; then
  SETUP_ROW="  setup:           $(setup_line_not_checked \
    '"${BASSTLER_PLUGIN_ROOT}/hooks/check-setup.sh"')"
fi

cat <<SUMMARY
session-start.sh summary:${NOTES_ROWS:+
${NOTES_ROWS}}
${CITED_NAMES_ROW}
  local settings:  ${SUMMARY_SETTINGS}${SUMMARY_UNSAVED_EDITS:+
  unsaved edits:   ${SUMMARY_UNSAVED_EDITS}}
  PR progress:     ${SUMMARY_PROGRESS}
  plan:            ${SUMMARY_PLAN}
  merged items:    ${SUMMARY_MERGED_ITEMS}
  recommended models: ${SUMMARY_RECOMMENDED_MODELS}${PLAN_SITE_ROWS:+
${PLAN_SITE_ROWS}}${DEFAULT_BRANCH_ROW:+
${DEFAULT_BRANCH_ROW}}
  git identity:    ${SUMMARY_GIT_IDENTITY}
${DEPENDENCIES_ROW}
${RELEASE_ROW}${PLUGIN_UPDATES_ROW:+
${PLUGIN_UPDATES_ROW}}
${ENVIRONMENTS_ROW}${SESSION_START_ROWS:+
${SESSION_START_ROWS}}
${SETUP_ROW}
  plan state SHA:  $(last_recorded_plan_state_sha) (run plan-updates-since.sh <plan-id> to recheck from here later)
SUMMARY
