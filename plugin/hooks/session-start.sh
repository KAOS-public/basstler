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
  local rows label value
  rows="$("${BASSTLER_PYTHON}" -m "${SESSION_NOTES_MODULE}" \
    --retry "${SESSION_START_COMMAND}" 2>/dev/null)" || return 1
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
      remote) SHOWN_NOTES_REMOTE="${value}" ;;
      silent) SILENT_NOTES_REMOTE="${value}" ;;
      access) NOTES_ACCESS="${NOTES_ACCESS:+${NOTES_ACCESS}${LINE_BREAK}}${value}" ;;
    esac
  done <<< "${rows}"
  resolve_notes_remote
}

# fetch_notes_in_shell: the same where the package is not installed yet, or is of a
# release without that module. Leaves SHOWN_NOTES_REMOTE empty where no remote has them.
fetch_notes_in_shell() {
  follow_notes_repository_pointer
  if [ "${SHOWN_NOTES_REPOSITORY_POINTED}" != "${NOTES_REPOSITORY_POINTED}" ]; then
    POINTER_HOLDS_CREDENTIAL=1
  fi
  NOTES_ACCESS="$("${BASSTLER_PYTHON}" -m "${NOTES_ACCESS_MODULE}" \
    --retry "${SESSION_START_COMMAND}" 2>/dev/null || true)"
  fetch_personal_notes_branch || return 0
  # One hop only: a notes repository pointing on again is reported, never followed.
  if [ "${NOTES_REPOSITORY_POINTER_STATE}" = followed ] \
      && git cat-file -e "${PERSONAL_NOTES_REFERENCE}:${NOTES_REPOSITORY_POINTER_PATH}" 2>/dev/null; then
    NOTES_REPOSITORY_POINTER_STATE="points-on"
  fi
}

LINE_BREAK=$'\n'
SESSION_START_COMMAND="\"\${BASSTLER_PLUGIN_ROOT}/hooks/session-start.sh\""
SHOWN_NOTES_REPOSITORY_POINTED=""
POINTER_HOLDS_CREDENTIAL=0
SHOWN_NOTES_REMOTE=""
# In a cloud session, how to attach a notes repository it cannot reach; empty otherwise.
NOTES_ACCESS=""
fetch_notes_in_package || fetch_notes_in_shell

case "${NOTES_REPOSITORY_POINTER_STATE}" in
  followed)
    SUMMARY_NOTES_REPOSITORY="$(notes_repository_line_followed "${SHOWN_NOTES_REPOSITORY_POINTED}")" ;;
  points-on)
    SUMMARY_NOTES_REPOSITORY="$(notes_repository_line_second_pointer "${SHOWN_NOTES_REPOSITORY_POINTED}")" ;;
  names-origin)
    SUMMARY_NOTES_REPOSITORY="$(notes_repository_line_names_origin "${SHOWN_NOTES_REPOSITORY_POINTED}")" ;;
  unreadable)
    SUMMARY_NOTES_REPOSITORY="$(notes_repository_line_unreadable "${NOTES_REPOSITORY_POINTER_PATH}")" ;;
  *)
    SUMMARY_NOTES_REPOSITORY="" ;;
esac
POINTER_CREDENTIAL_WARNING=""
if [ "${POINTER_HOLDS_CREDENTIAL}" = 1 ]; then
  POINTER_CREDENTIAL_WARNING="$(printf '\n    %s' \
    "$(notes_repository_line_credential_in_pointer "${NOTES_REPOSITORY_POINTER_PATH}")")"
fi

if [ -z "${SHOWN_NOTES_REMOTE}" ]; then
  mark_sections_unread
  # Said, so a session never starts without its notes and no word why.
  SUMMARY_NOTES=""
  if [ -n "${SILENT_NOTES_REMOTE}" ]; then
    SUMMARY_NOTES="$(notes_line_no_answer "${NETWORK_LIMIT_SECONDS}")"
    if grep -qx "<!-- BEGIN-PERSONAL-NOTES -->" "${CLAUDE_LOCAL_MD}" 2>/dev/null; then
      SUMMARY_NOTES="$(notes_line_no_answer_earlier_notes "${NETWORK_LIMIT_SECONDS}")"
    fi
  elif [ -n "${NOTES_ACCESS}" ]; then
    SUMMARY_NOTES="$(notes_line_not_reached)"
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

# Reads below use PERSONAL_NOTES_REFERENCE, which later fetches leave alone.
record_plan_state_sync_stamp

CURRENT_BRANCH="$(git rev-parse --abbrev-ref HEAD)"
# Safe inside <!-- --> headers; lookups still use CURRENT_BRANCH.
CURRENT_BRANCH_FOR_COMMENT="${CURRENT_BRANCH//-->/}"

# The sections the hook writes itself, which close the local instructions.
OUTPUT_FILE="$(mktemp)"
trap 'rm -f "${OUTPUT_FILE}"' EXIT
WROTE_ANYTHING=0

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
    release-not-named)
      SUMMARY_DEPENDENCIES="$(dependencies_line_release_not_named "${PLUGIN_ROOT}")" ;;
    *)
      SUMMARY_DEPENDENCIES="$(dependencies_line_not_checked)" ;;
  esac
}

ensure_basstler_environment

# Whether the hooks and the package they call are one release: an install that
# failed leaves another release's package in place, which must not go unsaid.
compare_plugin_and_package_releases
case "${BASSTLER_RELEASE_STATE}" in
  checkout)
    SUMMARY_RELEASE="$(release_line_checkout "${BASSTLER_CHECKOUT}")" ;;
  matching)
    SUMMARY_RELEASE="$(release_line_matching "${BASSTLER_PLUGIN_RELEASE}")" ;;
  mismatched)
    SUMMARY_RELEASE="$(release_line_mismatched "${BASSTLER_PLUGIN_RELEASE}" \
      "${BASSTLER_INSTALLED_VERSION}" "$(basstler_package_source)")" ;;
  not-named)
    SUMMARY_RELEASE="$(release_line_not_named "${BASSTLER_INSTALLED_VERSION}")" ;;
  *)
    SUMMARY_RELEASE="$(release_line_package_not_read)" ;;
esac

# After the install, so it names the environment's interpreter once one exists.
# The environment's directory too, so a command run in another repository the
# session has attached runs this one rather than creating its own.
if [ -n "${CLAUDE_ENV_FILE:-}" ]; then
  {
    printf 'export BASSTLER_PYTHON=%q\n' "${BASSTLER_PYTHON}"
    printf 'export BASSTLER_ENVIRONMENT_DIRECTORY=%q\n' "${BASSTLER_ENVIRONMENT_DIRECTORY}"
  } >> "${CLAUDE_ENV_FILE}"
fi

# Environments whose project is gone are never used again.
REMOVED_ENVIRONMENTS="$(remove_abandoned_basstler_environments)"
if [ -z "${REMOVED_ENVIRONMENTS}" ]; then
  SUMMARY_ENVIRONMENTS="$(environments_line_none_removed)"
else
  SUMMARY_ENVIRONMENTS="$(environments_line_removed \
    "$(printf '%s' "${REMOVED_ENVIRONMENTS}" | paste -s -d ' ' -)")"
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
    saved_notes_text "${PROGRESS_PATH}" >> "${OUTPUT_FILE}"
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
# identity of the account this session works as (git_identity_path).
GIT_IDENTITY_PATH="$(git_identity_path)"
if ! recorded_git_identity_exists "${GIT_IDENTITY_PATH}"; then
  SUMMARY_GIT_IDENTITY="$(git_identity_line_not_recorded \
    "${NOTES_BRANCH}" "${GIT_IDENTITY_PATH}")"
elif ! RECORDED_GIT_IDENTITY="$(recorded_git_identity "${GIT_IDENTITY_PATH}")"; then
  SUMMARY_GIT_IDENTITY="$(git_identity_line_incomplete \
    "${GIT_IDENTITY_PATH}" "${NOTES_BRANCH}")"
elif LOCAL_GIT_IDENTITY="$(repository_local_git_identity)"; then
  IFS=$'\t' read -r LOCAL_NAME LOCAL_EMAIL <<< "${LOCAL_GIT_IDENTITY}"
  SUMMARY_GIT_IDENTITY="$(git_identity_line_already_set \
    "$(format_git_identity "${LOCAL_NAME}" "${LOCAL_EMAIL}")")"
else
  IFS=$'\t' read -r RECORDED_NAME RECORDED_EMAIL <<< "${RECORDED_GIT_IDENTITY}"
  git config --local user.name "${RECORDED_NAME}"
  git config --local user.email "${RECORDED_EMAIL}"
  SUMMARY_GIT_IDENTITY="$(git_identity_line_written "${NOTES_BRANCH}" \
    "${GIT_IDENTITY_PATH}" \
    "$(format_git_identity "${RECORDED_NAME}" "${RECORDED_EMAIL}")")"
fi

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
  if [ -f "${SESSION_RULES_FILE}" ]; then
    print_marked_section SESSION-RULES < "${SESSION_RULES_FILE}"
    printf '\n'
  fi
  if personal_notes_exist; then
    saved_notes_text "${NOTES_PATH}" | print_marked_section PERSONAL-NOTES
    printf '\n'
  fi
  cat "${OUTPUT_FILE}"
}

# notes_rows_in_shell: the rows on the notes where the package wrote none.
notes_rows_in_shell() {
  if personal_notes_exist; then
    printf "  personal notes:  loaded from '%s' (%s) on '%s'\n" \
      "${NOTES_BRANCH}" "${NOTES_PATH}" "${SHOWN_NOTES_REMOTE}"
  else
    printf '  personal notes:  not found\n'
  fi
  printf '  cited names:     %s\n' "$(cited_names_line_not_checked "${DOCUMENT_REFERENCES_MODULE}")"
}

# The playbook's session-start steps, each printing its own row and some writing a
# section of the local instructions. Never fatal: a runner that cannot run leaves one
# row saying so, and the shell writes the sections.
SESSION_START_ERRORS="$(mktemp)"
if ! SESSION_START_ROWS="$("${BASSTLER_PYTHON}" -m "${SESSION_START_MODULE}" \
    --closing-instructions "${OUTPUT_FILE}" < /dev/null 2> "${SESSION_START_ERRORS}")"; then
  LOCAL_INSTRUCTIONS_IN_SHELL="$(print_local_instructions_in_shell)"
  if [ -n "${LOCAL_INSTRUCTIONS_IN_SHELL}" ]; then
    printf '%s\n' "${LOCAL_INSTRUCTIONS_IN_SHELL}" > "${CLAUDE_LOCAL_MD}"
  fi
  SESSION_START_ROWS="$(notes_rows_in_shell)
  steps:           $(session_start_steps_line_not_run \
    "$(tail -n 1 "${SESSION_START_ERRORS}")" \
    "\"\${BASSTLER_PYTHON}\" -m ${SESSION_START_MODULE}")"
fi
rm -f "${SESSION_START_ERRORS}"
mark_sections_read PERSONAL-NOTES PR-PROGRESS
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
NOTES_ROWS="$(session_start_rows_labelled "personal notes" "${SESSION_START_ROWS}")"
# A notes repository read without being attached still refuses this session's saves.
if [ -n "${NOTES_ROWS}" ] && [ -n "${NOTES_ACCESS}" ] && personal_notes_exist; then
  NOTES_ROWS="$(printf '%s\n    %s' "${NOTES_ROWS}" "${NOTES_ACCESS}")"
fi
if [ -n "${SUMMARY_NOTES_REPOSITORY}" ]; then
  NOTES_ROWS="${NOTES_ROWS:+${NOTES_ROWS}
}  notes repository: ${SUMMARY_NOTES_REPOSITORY}${POINTER_CREDENTIAL_WARNING}"
fi
CITED_NAMES_ROW="$(session_start_rows_labelled "cited names" "${SESSION_START_ROWS}")"
SESSION_START_ROWS="$(session_start_rows_not_labelled "personal notes" "${SESSION_START_ROWS}")"
SESSION_START_ROWS="$(session_start_rows_not_labelled "cited names" "${SESSION_START_ROWS}")"
DEFAULT_BRANCH_ROW="$(session_start_rows_labelled "default branch" "${SESSION_START_ROWS}")"
PLUGIN_UPDATES_ROW="$(session_start_rows_labelled "plugin updates" "${SESSION_START_ROWS}")"
SETUP_ROW="$(session_start_rows_labelled "setup" "${SESSION_START_ROWS}")"
SESSION_START_ROWS="$(session_start_rows_not_labelled "default branch" "${SESSION_START_ROWS}")"
SESSION_START_ROWS="$(session_start_rows_not_labelled "plugin updates" "${SESSION_START_ROWS}")"
SESSION_START_ROWS="$(session_start_rows_not_labelled "setup" "${SESSION_START_ROWS}")"
if [ -z "${SETUP_ROW}" ]; then
  SETUP_ROW="  setup:           $(setup_line_not_checked \
    '"${BASSTLER_PLUGIN_ROOT}/hooks/check-setup.sh"')"
fi

cat <<SUMMARY
session-start.sh summary:${NOTES_ROWS:+
${NOTES_ROWS}}${CITED_NAMES_ROW:+
${CITED_NAMES_ROW}}
  local settings:  ${SUMMARY_SETTINGS}
  PR progress:     ${SUMMARY_PROGRESS}
  plan:            ${SUMMARY_PLAN}
  merged items:    ${SUMMARY_MERGED_ITEMS}
  recommended models: ${SUMMARY_RECOMMENDED_MODELS}${PLAN_SITE_ROWS:+
${PLAN_SITE_ROWS}}${DEFAULT_BRANCH_ROW:+
${DEFAULT_BRANCH_ROW}}
  git identity:    ${SUMMARY_GIT_IDENTITY}
  dependencies:    ${SUMMARY_DEPENDENCIES}
  release:         ${SUMMARY_RELEASE}${PLUGIN_UPDATES_ROW:+
${PLUGIN_UPDATES_ROW}}
  environments:    ${SUMMARY_ENVIRONMENTS}${SESSION_START_ROWS:+
${SESSION_START_ROWS}}
${SETUP_ROW}
  plan state SHA:  $(last_recorded_plan_state_sha) (run plan-updates-since.sh <plan-id> to recheck from here later)
SUMMARY
