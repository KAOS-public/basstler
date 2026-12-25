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

OUTPUT_FILE="$(mktemp)"
trap 'rm -f "${OUTPUT_FILE}"' EXIT
WROTE_ANYTHING=0

# The rules every session using basstler's skills follows, first so none is missed.
if [ -f "${SESSION_RULES_FILE}" ]; then
  {
    echo "<!-- BEGIN-SESSION-RULES -->"
    cat "${SESSION_RULES_FILE}"
    echo "<!-- END-SESSION-RULES -->"
  } >> "${OUTPUT_FILE}"
  WROTE_ANYTHING=1
fi

# SUMMARY_* lines are printed at the end; the rest are set on every path below.
SUMMARY_NOTES="not found"
if ! named_repository_serves_the_notes; then
  SUMMARY_NOTES="$(printf '%s\n    %s' "${NOTES_NOT_READ}" "${NOTES_ACCESS}")"
fi
# The remote whose notes this session start reads, whatever a later fetch reads.
NOTES_READ_FROM="${SHOWN_NOTES_REMOTE}"
SUMMARY_CITED_NAMES="$(cited_names_line_no_notes)"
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
        "$(print_basstler_install_command)")" ;;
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

if git cat-file -e "${PERSONAL_NOTES_REFERENCE}:${NOTES_PATH}" 2>/dev/null; then
  [ "${WROTE_ANYTHING}" = "1" ] && printf '\n' >> "${OUTPUT_FILE}"
  cat <<HEADER >> "${OUTPUT_FILE}"
<!--
Personal notes, synced from '${NOTES_BRANCH}' (${NOTES_PATH}) on remote
'${SHOWN_NOTES_REMOTE}' by session-start.sh.
To edit: change the notes between the markers below, then run
  "\${BASSTLER_PLUGIN_ROOT}/hooks/save-personal-notes.sh"
to push the change back. This header and the markers are regenerated every
session from git config/environment/default (plus a same-branch-upstream
fallback) - editing them has no effect; only content between the markers is
ever saved.
-->
<!-- BEGIN-PERSONAL-NOTES -->
HEADER
  saved_notes_text "${PERSONAL_NOTES_REFERENCE}:${NOTES_PATH}" >> "${OUTPUT_FILE}"
  echo "<!-- END-PERSONAL-NOTES -->" >> "${OUTPUT_FILE}"
  WROTE_ANYTHING=1
  SUMMARY_NOTES="loaded from '${NOTES_BRANCH}' (${NOTES_PATH}) on '${SHOWN_NOTES_REMOTE}'"
  # A notes repository read without being attached still refuses this session's saves.
  if [ -n "${NOTES_ACCESS}" ]; then
    SUMMARY_NOTES="$(printf '%s\n    %s' "${SUMMARY_NOTES}" "${NOTES_ACCESS}")"
  fi
  # Notes outlive the release they were written against: name what moved or went.
  SUMMARY_CITED_NAMES="$(cited_names_line_not_checked "${DOCUMENT_REFERENCES_MODULE}")"
  NOTES_COPY="$(mktemp)"
  git show "${PERSONAL_NOTES_REFERENCE}:${NOTES_PATH}" > "${NOTES_COPY}"
  if STALE_NAMES="$("${BASSTLER_PYTHON}" -m "${DOCUMENT_REFERENCES_MODULE}" \
      "${NOTES_COPY}" 2>/dev/null)"; then
    if [ -z "${STALE_NAMES}" ]; then
      SUMMARY_CITED_NAMES="$(cited_names_line_current)"
    else
      SUMMARY_CITED_NAMES="$(printf '%s\n%s' \
        "$(cited_names_line_stale "$(printf '%s\n' "${STALE_NAMES}" | wc -l | tr -d ' ')")" \
        "$(printf '%s\n' "${STALE_NAMES}" | sed 's/^/    /')")"
    fi
  fi
  rm -f "${NOTES_COPY}"
fi

PROGRESS_PATH="$(pr_progress_path || true)"
if [ -n "${PROGRESS_PATH}" ]; then
  [ "${WROTE_ANYTHING}" = "1" ] && printf '\n' >> "${OUTPUT_FILE}"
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

# An old file that is not what this session start writes, and was edited since the last one
# in more than notes and progress that were saved, may hold edits nobody saved, so a copy is
# kept. The state is this worktree's own (basstler.locations.WorktreeStateLocation).
UNSAVED_COPIES_KEPT=20
SUMMARY_UNSAVED_EDITS=""
if [ "${WROTE_ANYTHING}" = "1" ]; then
  # Without the carriage returns an editor may add to every line.
  hash_of_lines() { notes_lines < "$1" | git hash-object --stdin; }
  # What saving the notes or the progress leaves as it was: all but the text of the two.
  hash_outside_saved_sections() {
    notes_lines < "$1" | LC_ALL=C awk '
      /^<!-- END-(PERSONAL-NOTES|PR-PROGRESS) -->$/ { inside = 0 }
      !inside
      /^<!-- BEGIN-(PERSONAL-NOTES|PR-PROGRESS) -->$/ { inside = 1 }
    ' | git hash-object --stdin
  }
  # section_is_saved <NAME> <path>: whether the old file has no such section, or its text is
  # what this worktree last read from the notes branch's <path> or saved there.
  section_is_saved() {
    local_instructions_have_section "$1" || return 0
    [ "$(local_instructions_section "$1" | git hash-object --stdin)" \
      = "$(git rev-parse --verify --quiet "$(read_notes_reference "$2")")" ]
  }
  WORKTREE_STATE="$(git -C "${PROJECT_ROOT}" rev-parse --absolute-git-dir)/basstler"
  WRITTEN_HASH_FILE="${WORKTREE_STATE}/written-local-instructions-hash"
  # What the last start wrote: that hash, and the path of the progress in the file, which
  # is another branch's once this worktree switched.
  WRITTEN_HASH="$(sed -n 1p "${WRITTEN_HASH_FILE}" 2>/dev/null || true)"
  WRITTEN_PROGRESS_PATH="$(sed -n 2p "${WRITTEN_HASH_FILE}" 2>/dev/null || true)"
  UNSAVED_COPIES="${WORKTREE_STATE}/unsaved-local-instructions"
  # A file that cannot be read counts as edited: a copy too many loses nothing.
  NEW_HASH="$(hash_of_lines "${OUTPUT_FILE}")" || NEW_HASH="not-read"
  if [ -f "${CLAUDE_LOCAL_MD}" ] && [ ! -r "${CLAUDE_LOCAL_MD}" ]; then
    SUMMARY_UNSAVED_EDITS="$(unsaved_edits_line_not_readable)"
    WROTE_ANYTHING=0
  elif [ -f "${CLAUDE_LOCAL_MD}" ] && [ -s "${CLAUDE_LOCAL_MD}" ]; then
    OLD_HASH="$(hash_of_lines "${CLAUDE_LOCAL_MD}")" || OLD_HASH="unknown"
    # The hashes leave out what an awk does not read past a NUL byte.
    if ! cmp -s "${CLAUDE_LOCAL_MD}" "${OUTPUT_FILE}" \
        && { holds_nul_byte "${CLAUDE_LOCAL_MD}" \
          || { [ "${OLD_HASH}" != "${NEW_HASH}" ] \
            && ! { [ "$(hash_outside_saved_sections "${CLAUDE_LOCAL_MD}")" = "${WRITTEN_HASH}" ] \
              && section_is_saved PERSONAL-NOTES "${NOTES_PATH}" \
              && section_is_saved PR-PROGRESS "${WRITTEN_PROGRESS_PATH}"; }; }; }; then
      UNSAVED_COPY="${UNSAVED_COPIES}/$(date -u +%Y%m%dT%H%M%SZ)-${OLD_HASH:0:12}.md"
      if mkdir -p "${UNSAVED_COPIES}" && cp "${CLAUDE_LOCAL_MD}" "${UNSAVED_COPY}"; then
        SUMMARY_UNSAVED_EDITS="$(unsaved_edits_line_copied "${UNSAVED_COPY}")"
      else
        # What a full disk leaves of it is no copy.
        rm -f "${UNSAVED_COPY}" 2>/dev/null || true
        SUMMARY_UNSAVED_EDITS="$(unsaved_edits_line_not_copied "${UNSAVED_COPY}")"
        WROTE_ANYTHING=0
      fi
    fi
  fi
fi
if [ "${WROTE_ANYTHING}" = "1" ]; then
  if mkdir -p "${WORKTREE_STATE}" \
      && { hash_outside_saved_sections "${OUTPUT_FILE}" && echo "${PROGRESS_PATH}"; } \
        > "${WRITTEN_HASH_FILE}"; then
    # Only here: without the record, unedited files are copied too and would push out edits.
    KEPT_COPIES=("${UNSAVED_COPIES}"/*.md)
    while [ "${#KEPT_COPIES[@]}" -gt "${UNSAVED_COPIES_KEPT}" ]; do
      rm -f "${KEPT_COPIES[0]}" || true
      KEPT_COPIES=("${KEPT_COPIES[@]:1}")
    done
  else
    SUMMARY_UNSAVED_EDITS="${SUMMARY_UNSAVED_EDITS:+${SUMMARY_UNSAVED_EDITS}
    }$(unsaved_edits_line_not_recorded "${WRITTEN_HASH_FILE}")"
  fi
fi

if [ "${WROTE_ANYTHING}" = "1" ]; then
  mv "${OUTPUT_FILE}" "${CLAUDE_LOCAL_MD}"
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
else
  rm -f "${OUTPUT_FILE}"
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

# The playbook's session-start steps, each printing its own row, given the arguments. The
# rows printed so far are read by a run that continues theirs. Never fatal: a runner that
# cannot run leaves those rows, and one saying so, and STEPS_RUN_FAILED set.
SESSION_START_ROWS=""
STEPS_RUN_FAILED=""
run_session_start_steps() {
  local errors rows
  errors="$(mktemp)"
  if rows="$(printf '%s' "${SESSION_START_ROWS}" \
      | BASSTLER_ENVIRONMENT_DIRECTORY="${BASSTLER_ENVIRONMENT_DIRECTORY}" \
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
RELEASE_ROW="${RELEASE_ROW:-  release:         $(session_start_step_line_not_checked)}"
ENVIRONMENTS_ROW="${ENVIRONMENTS_ROW:-  environments:    $(session_start_step_line_not_checked)}"
if [ -z "${SETUP_ROW}" ]; then
  SETUP_ROW="  setup:           $(setup_line_not_checked \
    '"${BASSTLER_PLUGIN_ROOT}/hooks/check-setup.sh"')"
fi

cat <<SUMMARY
session-start.sh summary:
  personal notes:  ${SUMMARY_NOTES}${SUMMARY_NOTES_REPOSITORY:+
  notes repository: ${SUMMARY_NOTES_REPOSITORY}${POINTER_CREDENTIAL_WARNING}}
  cited names:     ${SUMMARY_CITED_NAMES}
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
