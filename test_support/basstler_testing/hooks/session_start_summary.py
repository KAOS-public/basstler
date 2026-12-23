"""
Reading session-start.sh's summary report back in a test: parsing a line out of it, and
rendering the line expected from the definitions the hook prints it from.
"""

from __future__ import annotations

import pytest

import os

import shlex
import subprocess
from enum import StrEnum
from pathlib import PurePath

from basstler.bash import Bash
from basstler.locations import PluginLocation

from basstler_testing.constants.paths import RepositoryLocation

MESSAGES_SCRIPT = (
    RepositoryLocation.HOOKS / PluginLocation.SESSION_START_MESSAGES_SCRIPT.name
)
"""
The shell file defining the wording of every summary line.
"""


class SummaryLine(StrEnum):
    """
    The labels of the summary report's lines, as session-start.sh prints them.
    """

    PERSONAL_NOTES = "personal notes"
    """
    Whether the personal notes were loaded, and from where.
    """

    NOTES_REPOSITORY = "notes repository"
    """
    Which separate notes repository the pointer on origin's notes branch named, or why
    it was not followed.
    """

    CITED_NAMES = "cited names"
    """
    Whether every module and skill the personal notes name is still shipped.
    """

    UNSAVED_EDITS = "unsaved edits"
    """
    Where a copy of a CLAUDE.local.md that may hold unsaved edits is.
    """

    PLAN = "plan"
    """
    Which plan, if any, tracks the current branch.
    """

    MERGED_ITEMS = "merged items"
    """
    Which items of every plan were recorded done because their pull requests merged,
    and dropped.
    """

    RECOMMENDED_MODELS = "recommended models"
    """
    Which items of the branch's plan carry no recommended model.
    """

    PLAN_SITE = "plan site"
    """
    The plan site, and where this session's work sits on it.
    """

    GIT_IDENTITY = "git identity"
    """
    Which git identity the clone commits with.
    """

    DEPENDENCIES = "dependencies"
    """
    Whether the package's environment exists and holds everything the package requires.
    """

    RELEASE = "release"
    """
    Whether the plugin and the installed package are one release.
    """

    SETUP = "setup"
    """
    check-setup.sh's verdict.
    """

    DEFAULT_BRANCH = "default branch"
    """
    What became of the default branch every session starts from.
    """

    PLUGIN_UPDATES = "plugin updates"
    """
    Whether the plugin updates itself, and the newer release where one is out.
    """

    ENVIRONMENTS = "environments"
    """
    Which package environments of projects that are gone were removed.
    """

    UPSTREAM_REVIEWS_ACTION = "reviews Action"
    """
    What became of the fork's upstream-reviews Action branch.
    """

    ACTIONS_USAGE = "Actions usage"
    """
    How near the workflows' runs and jobs are to the budget's daily ceilings.
    """

    MAIN_TESTS = "main tests"
    """
    Whether an issue reports the default branch's tests failing.
    """

    SESSION_START_STEPS = "steps"
    """
    Why the playbook's session-start steps, which print rows of their own, did not run.
    """

    PLAN_STATE_SHA = "plan state SHA"
    """
    The personal-notes commit this clone read plan state at.
    """


class SummaryMessage(StrEnum):
    """
    The situations session-start.sh reports, each carrying the session-start-messages.sh
    function that renders its line.
    """

    NOTES_REPOSITORY_FOLLOWED = "notes_repository_line_followed"
    """
    Origin's pointer named a separate notes repository, which the notes are read from.
    """

    NOTES_REPOSITORY_POINTER_NAMES_ORIGIN = "notes_repository_line_names_origin"
    """
    Origin's pointer named origin itself, so it was refused.
    """

    NOTES_REPOSITORY_POINTER_UNREADABLE = "notes_repository_line_unreadable"
    """
    Origin's pointer names no repository.
    """

    NOTES_REPOSITORY_SECOND_POINTER = "notes_repository_line_second_pointer"
    """
    The notes repository the pointer named holds a pointer of its own, which is never
    followed.
    """

    NOTES_REPOSITORY_POINTER_HOLDS_CREDENTIAL = (
        "notes_repository_line_credential_in_pointer"
    )
    """
    The URL in origin's pointer holds a credential.
    """

    PLAN_NOT_APPLICABLE = "plan_line_not_applicable"
    """
    The branch is one no plan item could ever track.
    """

    NO_PLANS_TRACKED = "plan_line_no_plans_tracked"
    """
    The notes branch tracks no plans at all.
    """

    NO_PLAN_ITEM_TRACKS_BRANCH = "plan_line_no_item_tracks_branch"
    """
    Plans are tracked, and none holds an item for this branch.
    """

    PLAN_MANIFEST_MISSING = "plan_line_manifest_missing"
    """
    The index names a plan whose manifest is not on the notes branch.
    """

    BRANCH_TRACKED_IN_PLAN = "plan_line_tracked"
    """
    The branch is a tracked item of a plan that resolved.
    """

    MERGED_ITEMS_NO_PLANS = "merged_items_line_no_plans"
    """
    The notes branch holds no plans, so there were no items to look up.
    """

    MERGED_ITEMS_NOT_CHECKED = "merged_items_line_not_checked"
    """
    Recording every plan's merged items failed, and nothing was changed.
    """

    RECOMMENDED_MODELS_NOT_APPLICABLE = "recommended_models_line_not_applicable"
    """
    No plan tracks the branch, so no items were read.
    """

    RECOMMENDED_MODELS_ALL_SET = "recommended_models_line_all_set"
    """
    Every item of the branch's plan carries one.
    """

    RECOMMENDED_MODELS_UNSET = "recommended_models_line_unset"
    """
    Some items of the branch's plan carry none, named for the session to set.
    """

    CITED_NAMES_CURRENT = "cited_names_line_current"
    """
    Every module and skill the notes name is shipped.
    """

    CITED_NAMES_STALE = "cited_names_line_stale"
    """
    The heading above the indented rows naming each name the notes cite that is no
    longer shipped.
    """

    CITED_NAMES_NOT_CHECKED = "cited_names_line_not_checked"
    """
    The module reading the notes did not run.
    """

    NO_NOTES_TO_CITE_NAMES = "cited_names_line_no_notes"
    """
    There are no personal notes to read names from.
    """

    NOTES_NOT_REACHED = "notes_line_not_reached"
    """
    The notes branch could not be fetched from a repository this session cannot reach.
    """

    NOTES_NO_ANSWER = "notes_line_no_answer"
    """
    The notes' remote stayed silent, and no session start had read the notes before.
    """

    NOTES_NO_ANSWER_EARLIER_NOTES = "notes_line_no_answer_earlier_notes"
    """
    The notes' remote stayed silent, and the notes an earlier session start read stay.
    """

    LOCAL_INSTRUCTIONS_COPIED = "unsaved_edits_line_copied"
    """
    The old CLAUDE.local.md may have held unsaved edits, and a copy of it was kept.
    """

    LOCAL_INSTRUCTIONS_NOT_REPLACED = "unsaved_edits_line_not_copied"
    """
    The old CLAUDE.local.md may hold unsaved edits and could not be copied, so it was
    left in place.
    """

    LOCAL_INSTRUCTIONS_NOT_RECORDED = "unsaved_edits_line_not_recorded"
    """
    The hash of the CLAUDE.local.md just written could not be recorded.
    """

    NO_GIT_IDENTITY_RECORDED = "git_identity_line_not_recorded"
    """
    The notes branch carries no git identity at all.
    """

    GIT_IDENTITY_INCOMPLETE = "git_identity_line_incomplete"
    """
    A git identity is recorded with only one of its two halves.
    """

    CLONE_HAS_ITS_OWN_GIT_IDENTITY = "git_identity_line_already_set"
    """
    The clone already has a repository-local identity, which is left alone.
    """

    GIT_IDENTITY_WRITTEN = "git_identity_line_written"
    """
    The recorded identity was written into this clone's repository-local config.
    """

    SETUP_NOT_CHECKED = "setup_line_not_checked"
    """
    No step of the session start gave the setup verdict.
    """

    DEPENDENCIES_NOT_CHECKED = "dependencies_line_not_checked"
    """
    Nothing could be looked up, because the interpreter or the package metadata is
    missing.
    """

    ENVIRONMENTS_NONE_REMOVED = "environments_line_none_removed"
    """
    Every other package environment still has its project.
    """

    ENVIRONMENTS_REMOVED = "environments_line_removed"
    """
    Package environments whose project directory is gone were removed.
    """

    DEPENDENCIES_ALREADY_INSTALLED = "dependencies_line_already_installed"
    """
    The package's environment already had every requirement, so nothing was installed.
    """

    DEPENDENCIES_INSTALLED = "dependencies_line_installed"
    """
    What was missing has just been installed into the package's environment.
    """

    DEPENDENCIES_ENVIRONMENT_CREATED = "dependencies_line_environment_created"
    """
    The package's environment did not exist, and has just been created with the package
    installed into it.
    """

    DEPENDENCIES_ENVIRONMENT_NOT_CREATED = "dependencies_line_environment_not_created"
    """
    The package's environment did not exist and could not be created, and the run
    carried on regardless.
    """

    DEPENDENCIES_INSTALL_FAILED = "dependencies_line_install_failed"
    """
    The install did not work, and the run carried on regardless.
    """

    DEPENDENCIES_RELEASE_NOT_NAMED = "dependencies_line_release_not_named"
    """
    The plugin names no release, so there is no package of its release to install.
    """

    RELEASE_MATCHING = "release_line_matching"
    """
    The installed package is the plugin's own release.
    """

    RELEASE_MISMATCHED = "release_line_mismatched"
    """
    The installed package is another release than the plugin's.
    """

    RELEASE_NOT_NAMED = "release_line_not_named"
    """
    The plugin names no release, so nothing pins the package to it.
    """

    RELEASE_FROM_CHECKOUT = "release_line_checkout"
    """
    The plugin and the package both run from the checkout the plugin sits in.
    """

    RELEASE_NOT_READ = "release_line_package_not_read"
    """
    The installed package's version could not be read.
    """

    SESSION_START_STEPS_NOT_RUN = "session_start_steps_line_not_run"
    """
    The runner of the playbook's session-start steps failed.
    """


def summary_value(output: str, label: SummaryLine) -> str:
    """
    Extract one line's value from the summary report.

    :param output: session-start.sh's standard output.
    :param label: The summary line to read.
    :return: Everything after the label, stripped.
    :raises pytest.fail.Exception: If the report has no such line.
    """
    prefix = f"  {label}:"
    for line in output.splitlines():
        if line.startswith(prefix):
            return line[len(prefix) :].strip()
    pytest.fail(f"no '{label}' line in this summary report:\n{output}")


def summary_message(message: SummaryMessage, *arguments: str | PurePath) -> str:
    """
    Render one summary line from the same definitions session-start.sh prints it from,
    so an assertion is never a second copy of the wording.

    :param message: The summary line to render.
    :param arguments: That message's arguments, in order; a path is passed with forward
        slashes, as the shell writes it.
    :return: The rendered line.
    """
    call = shlex.join(
        (
            message,
            *(
                argument.as_posix() if isinstance(argument, PurePath) else argument
                for argument in arguments
            ),
        )
    )
    # Read from standard input, as bytes: Git Bash drops quotes of a command line's
    # arguments, and a carriage return would become part of the last one.
    result = subprocess.run(
        Bash.locate(environment=os.environ).command("-s", MESSAGES_SCRIPT),
        input=f'source "$1"\n{call}\n'.encode(),
        capture_output=True,
    )
    if result.returncode != 0:
        pytest.fail(result.stderr.decode())
    return result.stdout.decode()
