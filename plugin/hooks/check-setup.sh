#!/bin/bash
set -euo pipefail

# Reports whether this clone has everything the .claude/ agent tooling needs -
# personal notes, PR progress, plans - so a session (or a person) can
# tell in one call what is already set up and what still needs doing.
#
# Usage (from anywhere - always inspects this repo specifically, see
# resolve-personal-notes-config.sh):
#   "${BASSTLER_PLUGIN_ROOT}"/hooks/check-setup.sh [--require-upstream]
#
# --require-upstream makes a project naming no upstream a needs-setup row
# rather than info. Only /upstream-reviews needs one, so only it passes it;
# /stacked-pr-maintenance follows the clone's own remote in a project that is
# not a fork.
#
# --only <check>, repeatable, reports only the named checks, and the exit code
# covers only them: a step gated on one check is never closed by an unrelated
# one. A check that is not requested is not run at all.
#
# Run outside a git work tree it prints no rows and exits 78
# (ShellConfigurationExitCode.NOT_IN_REPOSITORY); an unknown argument exits 2.
#
# Read-only: it fetches (into PERSONAL_NOTES_REFERENCE) and reads git config, but never
# writes config, branches, files, or remotes. Running it can't change the
# answer it gives.
#
# The checks are `basstler setup check`'s, whose rows and exit code this passes
# on. What stays here is what must hold where that command cannot run - the
# package missing, half installed, being installed or older than the command:
# the arguments, the package_dependencies row, the basstler_version row of a
# package of another release than the plugin's, and a row saying why each other
# check has no answer.
#
# Output is one tab-separated "<check>\t<status>\t<detail>" row per check, in
# the order the checks have to be fixed in (a later one can depend on an
# earlier one being satisfied). Six statuses:
#   ok           - nothing to do
#   needs-setup  - something is missing; <detail> says what
#   in-progress  - another process is setting it up right now; wait for it
#                  rather than doing it again
#   unverified   - nothing the check could read decides it yet; <detail> says
#                  why and how to settle it. Never a pass
#   mismatched   - the plugin's hooks and the package they call are not one
#                  release; <detail> says which and how to bring them together
#   info         - context for whoever is reading, never a pass/fail
# Exit code is 0 when no row is needs-setup, in-progress, unverified or
# mismatched, 1 otherwise - so a caller can take the fast path ("everything is already fine")
# on the exit code alone, without parsing anything.
#
# The one thing it deliberately does not check is GitHub API access, which
# the plan skills need for live pull request state: that is reachable only
# through a session's MCP tools, not from a shell. The same goes for the pull
# request labels the plan site reads. skills/setup-personal-notes
# covers both as their own steps.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/resolve-personal-notes-config.sh"

# Every check this script reports, in the order it reports them; equal to
# basstler.setup.report.SetupCheckName.
KNOWN_CHECKS=" tooling_files session_start_hook claude_local_md_ignored notes_remote notes_remote_url notes_branch_name notes_path notes_repository_access notes_branch notes_file stack_upstream upstream_reviews_action plan_site plan_site_builds plan_site_access git_identity package_dependencies basstler_version plugin_updates feature_tips claude_local_md "

# read_requested_checks: sets REQUESTED_CHECKS to the checks its arguments name
# after --only, every one where they name none.
REQUESTED_CHECKS=""
read_requested_checks() {
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --require-upstream) shift ;;
      --only)
        if [ "$#" -lt 2 ] || [[ "${KNOWN_CHECKS}" != *" $2 "* ]]; then
          echo "--only needs one of:${KNOWN_CHECKS% }" >&2
          exit 2
        fi
        REQUESTED_CHECKS="${REQUESTED_CHECKS} $2 "
        shift 2 ;;
      *) echo "Unknown argument: $1" >&2; exit 2 ;;
    esac
  done
  [ -n "${REQUESTED_CHECKS}" ] || REQUESTED_CHECKS="${KNOWN_CHECKS}"
}
read_requested_checks "$@"

# error_in <file>: what a failed command says went wrong, the last line with any words of
# its error output in <file>, without the sides of a box drawn around it, before the
# suggestion and whatever that shows. Windows draws the box with ASCII characters.
error_in() {
  tr -d '\r' < "$1" | tr '\t' ' ' | sed -e '/^Suggestion: /,$d' -e 's/^ *│ *//;s/^ *| *//' -e 's/ *│ *$//;s/ *| *$//' | grep '[[:alpha:]]' | tail -n 1
}

# %% the checks

CHECK_ERRORS="$(mktemp)"
CHECK_STATUS=0
ROWS="$("${BASSTLER_PYTHON}" -m basstler setup check "$@" 2> "${CHECK_ERRORS}")" || CHECK_STATUS=$?
# Python fails with status 1 too where it cannot import the package, so only a known
# check's row says the checks ran.
if [[ "${CHECK_STATUS}" -le 1 && "${KNOWN_CHECKS}" == *" ${ROWS%%$'\t'*} "* ]]; then
  cat "${CHECK_ERRORS}" >&2
  rm -f "${CHECK_ERRORS}"
  printf '%s\n' "${ROWS//$'\r'/}"
  exit "${CHECK_STATUS}"
fi

# %% where they cannot run

DEPENDENCIES_ROW="$(package_dependencies_report)"
compare_plugin_and_package_releases

# The playbook a project may declare, which every command reads; equal to
# basstler.locations.ProjectLocation.PLAYBOOK.
PLAYBOOK_FILE=basstler_playbook.py

# blames_playbook <file>: whether the error output in <file> comes from the
# project's playbook: it names it, or it is a plain refusal, as of a command the
# playbook leaves out, rather than Python's own report of an error.
blames_playbook() {
  [ -f "${PLAYBOOK_FILE}" ] || return 1
  grep -qF "${PLAYBOOK_FILE}" "$1" || ! grep -q '^Traceback' "$1"
}

# Why the plugin and the package are not one release, which is what a package
# older than the command has to be told; empty where they are, or it is not known.
RELEASE_PROBLEM=""
case "${BASSTLER_RELEASE_STATE}" in
  mismatched)
    RELEASE_PROBLEM="the plugin at ${PLUGIN_ROOT} is ${BASSTLER_PLUGIN_RELEASE} but the package is basstler ${BASSTLER_INSTALLED_VERSION} - start a new session, or run: $(print_basstler_install_command)" ;;
  not-named)
    RELEASE_PROBLEM="the plugin at ${PLUGIN_ROOT} names no release, so nothing pins basstler ${BASSTLER_INSTALLED_VERSION} to it - reinstall the plugin from the marketplace" ;;
esac

# What to set right first, where it is known: never a row that says all is well.
POINTER=""
if [ -n "${RELEASE_PROBLEM}" ]; then
  POINTER=" - see basstler_version"
elif [[ "${DEPENDENCIES_ROW}" != ok$'\t'* ]]; then
  POINTER=" - see package_dependencies"
elif blames_playbook "${CHECK_ERRORS}"; then
  POINTER=" - see the project's ${PLAYBOOK_FILE}"
fi

REASON="$(error_in "${CHECK_ERRORS}" || true)"
rm -f "${CHECK_ERRORS}"
UNANSWERED_ROW="unverified"$'\t'"not checked - basstler setup check could not run: ${REASON:-it ended with status ${CHECK_STATUS}}${POINTER}"
EXIT_CODE=0
for CHECK in ${KNOWN_CHECKS}; do
  [[ "${REQUESTED_CHECKS}" == *" ${CHECK} "* ]] || continue
  ROW="${UNANSWERED_ROW}"
  if [ "${CHECK}" = package_dependencies ]; then
    ROW="${DEPENDENCIES_ROW}"
  elif [ "${CHECK}" = basstler_version ] && [ -n "${RELEASE_PROBLEM}" ]; then
    ROW="mismatched"$'\t'"${RELEASE_PROBLEM}"
  fi
  [[ "${ROW}" == ok$'\t'* ]] || EXIT_CODE=1
  printf '%s\t%s\n' "${CHECK}" "${ROW}"
done
exit "${EXIT_CODE}"
