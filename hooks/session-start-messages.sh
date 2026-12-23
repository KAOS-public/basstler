#!/bin/bash
# The wording of session-start.sh's summary lines, defined once.
#
# Sourced by ./session-start.sh, which prints these, and called directly by the
# tests that assert on them - so a reworded message changes both sides at once
# instead of drifting apart from a second copy typed into an assertion.
#
# One function per outcome rather than one template string per outcome: the
# arguments are then named and positional in the same place the sentence is
# written, and a caller that passes the wrong number fails loudly here rather
# than rendering a half-substituted line.
#
# Deliberately holds no logic. Deciding *which* message applies is
# session-start.sh's business; this file only says how each one reads.

# %% the personal notes line

# notes_line_not_reached: the notes branch could not be fetched, and its
# repository is one this session cannot reach; the next lines say how to attach it.
notes_line_not_reached() {
  printf 'not loaded - this session cannot reach the notes repository yet'
}

# notes_line_no_answer: a remote sent nothing for that many seconds, and CLAUDE.local.md
# holds no notes.
notes_line_no_answer() {
  local seconds="$1"
  printf 'not checked - no answer within %s s; this session starts without them' "${seconds}"
}

# notes_line_no_answer_earlier_notes: the same, where CLAUDE.local.md holds the notes an
# earlier session start read.
notes_line_no_answer_earlier_notes() {
  local seconds="$1"
  printf 'not checked - no answer within %s s; CLAUDE.local.md holds the notes of an earlier session start, which may have changed since' "${seconds}"
}

# %% the notes repository line, printed only when origin's notes branch holds a pointer

# notes_repository_line_followed: the notes are read from the repository the pointer
# on origin's notes branch names.
notes_repository_line_followed() {
  local repository="$1"
  printf "'%s', named by the pointer on origin's notes branch" "${repository}"
}

# notes_repository_line_names_origin: the pointer names origin itself, a cycle.
notes_repository_line_names_origin() {
  local repository="$1"
  printf "origin's pointer names origin itself ('%s') - refused, so the notes stay on origin; point it at the notes repository or remove it" "${repository}"
}

# notes_repository_line_unreadable: the pointer names no repository.
notes_repository_line_unreadable() {
  local pointer_path="$1"
  printf "origin's pointer (%s) names no repository - refused, so the notes stay on origin; fix or remove it" "${pointer_path}"
}

# notes_repository_line_second_pointer: the notes repository points on again, which is
# never followed.
notes_repository_line_second_pointer() {
  local repository="$1"
  printf "'%s', named by origin's pointer, holds a pointer of its own - not followed, since a pointer is followed one hop; remove that one" "${repository}"
}

# notes_repository_line_credential_in_pointer: listed below the line when the pointer's
# URL holds a credential.
notes_repository_line_credential_in_pointer() {
  local pointer_path="$1"
  printf "origin's pointer (%s) holds a credential, which is stored on that branch and stays in its history - remove it from the pointer, revoke it and use a new one" "${pointer_path}"
}

# %% the unsaved edits line, printed only when CLAUDE.local.md may have held some

# unsaved_edits_line_copied: a copy of the old CLAUDE.local.md was kept.
unsaved_edits_line_copied() {
  local copy="$1"
  printf "the CLAUDE.local.md this session start replaced may hold unsaved edits; a copy is kept at '%s' - put back what was not saved yet, then save it" "${copy}"
}

# unsaved_edits_line_not_copied: it could not be copied, so it was not replaced.
unsaved_edits_line_not_copied() {
  local copy="$1"
  printf "CLAUDE.local.md may hold unsaved edits and could not be copied to '%s', so it was left as it is - save the edits, then run session-start.sh again" "${copy}"
}

# unsaved_edits_line_not_recorded: what this session start wrote could not be recorded.
unsaved_edits_line_not_recorded() {
  local written_hash_file="$1"
  printf "what CLAUDE.local.md holds now could not be recorded in '%s', so a later session start may keep a copy of it although nobody edited it - make that a file this session can write" "${written_hash_file}"
}

# %% the plan line

# plan_line_not_applicable: for a branch no plan item could ever track - the
# default branch, the notes branch, a detached HEAD.
plan_line_not_applicable() {
  printf 'not applicable (this branch never holds a plan item)'
}

# plan_line_no_plans_tracked: plans are not in use on the notes branch at all.
plan_line_no_plans_tracked() {
  local notes_branch="$1"
  printf "no plans tracked on '%s' yet" "${notes_branch}"
}

# plan_line_no_item_tracks_branch: plans are in use, and none holds an item for
# this branch. Even-handed on purpose: belonging to no plan is an ordinary
# state for most branches and must not read as a reprimand.
plan_line_no_item_tracks_branch() {
  local branch="$1"
  local tracked_plan_count="$2"
  printf "no item tracks branch '%s' (%s plan(s) tracked) - if this session's work belongs to one of them, add its item before starting; if it belongs to none, there is nothing to do" \
    "${branch}" "${tracked_plan_count}"
}

# plan_line_manifest_missing: the index names a plan whose manifest is not on
# the notes branch, so the two have drifted apart.
plan_line_manifest_missing() {
  local plan_id="$1"
  local manifest_path="$2"
  local notes_branch="$3"
  printf "'%s' tracks this branch, but %s is missing on '%s'" \
    "${plan_id}" "${manifest_path}" "${notes_branch}"
}

# plan_line_tracked: the branch is a tracked item of a plan that resolved.
plan_line_tracked() {
  local plan_id="$1"
  local tracking_issue="$2"
  printf "'%s' (tracking issue: %s)" "${plan_id}" "${tracking_issue}"
}

# %% the merged items line

# merged_items_line_no_plans: the notes branch holds no plans to record merged items in.
merged_items_line_no_plans() {
  printf 'not applicable (the notes branch holds no plans)'
}

# merged_items_line_not_checked: recording every plan's merged items failed, and
# nothing was changed.
merged_items_line_not_checked() {
  printf 'not checked - recording the plans'"'"' merged items failed; the error is above'
}

# %% the recommended models line

# recommended_models_line_not_applicable: no plan resolved for this branch, so no items
# were read.
recommended_models_line_not_applicable() {
  printf 'not applicable (this branch tracks no plan)'
}

# recommended_models_line_not_checked: reading the plan's items failed.
recommended_models_line_not_checked() {
  printf 'not checked - reading the plan'"'"'s items failed; the error is above'
}

# recommended_models_line_all_set: every item of the branch's plan carries one.
recommended_models_line_all_set() {
  local plan_id="$1"
  printf "every item of '%s' has one" "${plan_id}"
}

# recommended_models_line_unset: items of the branch's plan carry none; a session sets
# them by judgement, and nothing is written for the user.
recommended_models_line_unset() {
  local plan_id="$1"
  local item_identifiers="$2"
  printf "'%s' items without one: %s - run /plan-recommend-models %s" "${plan_id}" "${item_identifiers}" "${plan_id}"
}

# %% the git identity line

# git_identity_line_not_recorded: the notes branch carries no identity at all,
# so there is nothing to write into this clone.
git_identity_line_not_recorded() {
  local notes_branch="$1"
  local identity_path="$2"
  printf "not recorded on '%s' (%s) - run ./save-git-identity.sh to record one" \
    "${notes_branch}" "${identity_path}"
}

# git_identity_line_incomplete: an identity is recorded but only half of it,
# and half an identity cannot author a commit.
git_identity_line_incomplete() {
  local identity_path="$1"
  local notes_branch="$2"
  printf "%s on '%s' needs both user.name and user.email - nothing written" \
    "${identity_path}" "${notes_branch}"
}

# git_identity_line_already_set: this clone has an identity of its own, which
# the hook only ever fills a gap around rather than overriding.
git_identity_line_already_set() {
  local identity="$1"
  printf 'already set in this clone: %s - left unchanged' "${identity}"
}

# git_identity_line_written: the recorded identity was written into this
# clone's repository-local config.
git_identity_line_written() {
  local notes_branch="$1"
  local identity_path="$2"
  local identity="$3"
  printf "set from '%s' (%s): %s" "${notes_branch}" "${identity_path}" "${identity}"
}

# %% the setup line

# setup_line_not_checked: no step of the session start gave the setup verdict. $1 is the
# command that gives it.
setup_line_not_checked() {
  local command="$1"
  printf 'not checked - run: %s' "${command}"
}

# %% the cited names line

# cited_names_line_no_notes: there are no personal notes to read.
cited_names_line_no_notes() {
  printf 'not applicable (no personal notes)'
}

# cited_names_line_current: every module and skill the notes name is shipped.
cited_names_line_current() {
  printf 'every module and skill the notes name is shipped'
}

# cited_names_line_stale: the heading above the indented rows naming each
# module or skill the notes cite that this release no longer ships.
cited_names_line_stale() {
  local stale_count="$1"
  printf '%s name(s) in the notes are no longer shipped - correct them between the notes markers in CLAUDE.local.md, then run save-personal-notes.sh:' "${stale_count}"
}

# cited_names_line_not_checked: the module that reads the notes did not run.
cited_names_line_not_checked() {
  local module="$1"
  printf 'not checked - %s did not run' "${module}"
}

# %% the dependencies line

# dependencies_line_not_checked: nothing could be looked up - the interpreter or
# the package metadata is missing. Which of the two is check-setup.sh's row to
# word, and the setup line carries it, so this one does not say it twice.
dependencies_line_not_checked() {
  printf 'not checked - the setup line below says why'
}

# dependencies_line_install_running: another process held the install lock
# for longer than a session start waits.
dependencies_line_install_running() {
  local lock="$1"
  printf 'not checked - another process is still installing (lock %s)' "${lock}"
}

# dependencies_line_already_installed: the package's environment already had
# every requirement, so nothing was installed.
dependencies_line_already_installed() {
  local environment_directory="$1"
  printf 'already installed in %s' "${environment_directory}"
}

# dependencies_line_installed: what was missing or out of date, now installed
# by installing the package into its environment.
dependencies_line_installed() {
  local installed="$1"
  local environment_directory="$2"
  printf 'installed %s into %s' "${installed}" "${environment_directory}"
}

# dependencies_line_install_failed: the install did not work. Reported rather
# than fatal, and carrying what the installer itself said, because a hook that
# dies here takes everything after it down with it - the whole point is that
# the rest of the run continues.
dependencies_line_install_failed() {
  local missing="$1"
  local environment_directory="$2"
  local reason="$3"
  local install_command="$4"
  printf 'could not install %s into %s - %s - run: %s' \
    "${missing}" "${environment_directory}" "${reason}" "${install_command}"
}

# dependencies_line_environment_created: the package's environment did not
# exist, and now does, with the package installed into it.
dependencies_line_environment_created() {
  local environment_directory="$1"
  local source_tree="$2"
  printf 'created %s and installed %s into it' "${environment_directory}" "${source_tree}"
}

# dependencies_line_environment_not_created: no environment could be made -
# no supported interpreter, or nothing to fetch one with. Callers fall back to
# python3 until a later start manages it.
dependencies_line_environment_not_created() {
  local environment_directory="$1"
  local reason="$2"
  local python_requirement="$3"
  printf 'could not create %s - %s - run: uv venv --no-project --python "%s" %s' \
    "${environment_directory}" "${reason}" "${python_requirement}" \
    "${environment_directory}"
}

# dependencies_line_release_not_named: outside a checkout, the plugin names no
# release, so no package was installed for it.
dependencies_line_release_not_named() {
  local plugin_root="$1"
  printf 'not installed - the plugin at %s names no release in its plugin.json, so there is no package of its release to install; reinstall the plugin from the marketplace' \
    "${plugin_root}"
}

# %% the release line

# release_line_checkout: the plugin and the package are both the source of the
# checkout the plugin sits in.
release_line_checkout() {
  local checkout="$1"
  printf 'plugin and package both run from the checkout %s' "${checkout}"
}

# release_line_matching: the package is the plugin's own release.
release_line_matching() {
  local release="$1"
  printf 'plugin and package both at %s' "${release}"
}

# release_line_mismatched: the package is another release than the plugin's,
# so a hook may pass it what it does not accept.
release_line_mismatched() {
  local plugin_release="$1"
  local package_version="$2"
  local package_source="$3"
  printf "the plugin is %s but the package is %s - its hooks may pass what this package does not accept; start a new session, or install '%s'" \
    "${plugin_release}" "${package_version}" "${package_source}"
}

# release_line_not_named: the plugin names no release, so nothing pins the
# package to it.
release_line_not_named() {
  local package_version="$1"
  printf 'the plugin names no release, so nothing pins package %s to it - reinstall the plugin from the marketplace' \
    "${package_version}"
}

# release_line_package_not_read: the installed package's version could not be
# read, as when it is not installed.
release_line_package_not_read() {
  printf "could not read the installed package's version - see the dependencies line"
}

# %% the environments line

# environments_line_none_removed: every other package environment still has
# its project.
environments_line_none_removed() {
  printf 'none removed'
}

# environments_line_removed: the package environments of projects that are gone
# were removed.
environments_line_removed() {
  local removed="$1"
  printf 'removed %s - their projects are gone' "${removed}"
}

# %% the session-start steps line

# session_start_steps_line_not_run: the runner of the session-start steps failed, so
# none of their rows is in the summary. $1 is its error's last line, $2 the command.
session_start_steps_line_not_run() {
  local error="$1"
  local command="$2"
  printf 'not run (%s) - run: %s' "${error}" "${command}"
}

# %% the rows of the session-start steps

# session_start_rows_labelled: of the rows $2 the runner printed, the one labelled $1
# with the lines listed below it; nothing where there is none.
session_start_rows_labelled() {
  printf '%s\n' "$2" \
    | awk -v label="  $1:" '/^  [^ ]/ { labelled = index($0, label) == 1 } labelled'
}

# session_start_row_as_listed: the row labelled $1 of the rows $2, as a line listed below
# another row; it keeps its label only where it says that nothing was checked.
session_start_row_as_listed() {
  session_start_rows_labelled "$1" "$2" \
    | sed -e "s/^  $1: *not checked - /    $1: not checked - /" -e "s/^  $1: */    /"
}

# session_start_rows_not_labelled: the rows $2 without the one labelled $1.
session_start_rows_not_labelled() {
  printf '%s\n' "$2" \
    | awk -v label="  $1:" '/^  [^ ]/ { labelled = index($0, label) == 1 } !labelled'
}
