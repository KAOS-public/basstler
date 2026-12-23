"""
The setup checks of what the personal-notes branch holds, and of what needs it.
"""

from __future__ import annotations

import sys
import tomllib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path, PurePath, PurePosixPath

from basstler.class_property import classproperty
from basstler.credential_redaction import CredentialRedaction
from basstler.github.basstler_project import BasstlerProject
from basstler.github.stack_configuration import CommittedStackConfiguration
from basstler.locations import ProjectLocation
from basstler.setup import steps
from basstler.setup.checks import SetupCheck
from basstler.setup.exceptions import UnusableStackConfigurationError
from basstler.setup.report import (
    CheckResult,
    CheckStatus,
    InspectedClone,
    SetupCheckName,
)
from basstler.setup.steps import SetupCommand, SetupCommandOption
from basstler.text_file import TextFile
from basstler.upstream_reviews.action.branch import (
    ActionBranch,
    ActionInstallation,
    InstallationState,
)
from basstler.upstream_reviews.session_start_steps import UpstreamReviewsActionUpdate

# %% what the notes branch holds


@dataclass(frozen=True, kw_only=True)
class NotesBranchCheck(SetupCheck):
    """
    A remote has the notes branch.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.NOTES_BRANCH

    def result(self, *, clone: InspectedClone) -> CheckResult:
        notes = clone.fetched_notes()
        branch_name = notes.branch.location.branch
        redaction = CredentialRedaction.from_environment()
        if notes.serving_remote is None:
            tried = redaction.redacted(text=", ".join(notes.branch.candidate_remotes()))
            return CheckResult(
                status=CheckStatus.NEEDS_SETUP,
                detail=f"no '{branch_name}' branch on any of: {tried} - run "
                "./create-personal-notes-branch.sh (after pointing the remote at your "
                "own fork if it isn't already)",
            )
        return CheckResult(
            status=CheckStatus.OK,
            detail=f"'{branch_name}' found on "
            f"'{redaction.redacted(text=notes.serving_remote)}'",
        )


@dataclass(frozen=True, kw_only=True)
class NotesFileCheck(SetupCheck):
    """
    The notes branch has the notes file.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.NOTES_FILE

    def result(self, *, clone: InspectedClone) -> CheckResult:
        notes = clone.fetched_notes()
        location = notes.branch.location
        if notes.serving_remote is None:
            return CheckResult(
                status=CheckStatus.NEEDS_SETUP,
                detail="not checked - the branch that would hold it doesn't exist yet",
            )
        if notes.text_of(path=PurePosixPath(location.notes_path)) is None:
            return CheckResult(
                status=CheckStatus.NEEDS_SETUP,
                detail=f"'{location.branch}' exists but has no '{location.notes_path}'"
                " - session-start.sh will write no notes",
            )
        return CheckResult(
            status=CheckStatus.OK,
            detail=f"'{location.notes_path}' exists on '{location.branch}'",
        )


# %% the upstream the notes can name


@dataclass(frozen=True, kw_only=True)
class StackUpstreamCheck(SetupCheck):
    """
    The project or the notes name the upstream, which only ``/upstream-reviews`` needs.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.STACK_UPSTREAM

    def result(self, *, clone: InspectedClone) -> CheckResult:
        project_file = CommittedStackConfiguration(
            project_root=clone.project_root
        ).project_file
        if project_file.is_file() and self.names_upstream(
            path=ProjectLocation.PROJECT_STACK_CONFIGURATION.value,
            read=TextFile(path=project_file).read,
        ):
            return CheckResult(
                status=CheckStatus.OK,
                detail="named in the project's committed "
                f"{ProjectLocation.PROJECT_STACK_CONFIGURATION.as_posix()}",
            )
        notes = clone.fetched_notes()
        personal_file = ProjectLocation.PERSONAL_STACK_CONFIGURATION
        if self.names_upstream(
            path=personal_file.value,
            read=lambda: notes.text_of(path=personal_file) or "",
        ):
            return CheckResult(
                status=CheckStatus.OK,
                detail=f"named in {personal_file.as_posix()} on "
                f"'{notes.branch.location.branch}'",
            )
        configure_command = (
            f"{Path(sys.executable).as_posix()} -m {steps.__name__} "
            f"{SetupCommand.CONFIGURE_UPSTREAM} {SetupCommandOption.REPOSITORY} "
            "<owner>/<name>"
        )
        if clone.requires_upstream:
            return CheckResult(
                status=CheckStatus.NEEDS_SETUP,
                detail="no upstream named, which /upstream-reviews needs - run: "
                f"{configure_command}",
            )
        return CheckResult(
            status=CheckStatus.INFORMATIONAL,
            detail="no upstream named - the stack pass follows the clone's own remote; "
            f"only /upstream-reviews needs one, set with: {configure_command}",
        )

    @staticmethod
    def names_upstream(*, path: PurePath, read: Callable[[], str]) -> bool:
        """
        :param path: A ``stack.toml``, as an error is to name it.
        :param read: Reads its text.
        :return: Whether it names the upstream.
        :raises UnusableStackConfigurationError: If its content is no stack
            configuration.
        """
        with ThreadPoolExecutor(max_workers=1) as executor:
            upstream = executor.submit(
                lambda: CommittedStackConfiguration.named_upstream_repository(
                    values=tomllib.loads(read())
                )
            )
        error = upstream.exception()
        if isinstance(error, ValueError):
            raise UnusableStackConfigurationError(
                path=path, reason=str(error)
            ) from error
        return upstream.result() is not None


@dataclass(frozen=True, kw_only=True)
class UpstreamReviewsActionCheck(SetupCheck):
    """
    The fork's upstream-reviews Action, where it is installed, runs the session's
    release.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.UPSTREAM_REVIEWS_ACTION

    @classproperty
    def status_when_unreadable(cls) -> CheckStatus:
        """
        :attr:`SetupCheck.status_when_unreadable`, of an Action ``/upstream-reviews``
        can do without.
        """
        return CheckStatus.INFORMATIONAL

    def result(self, *, clone: InspectedClone) -> CheckResult:
        if StackUpstreamCheck().result(clone=clone).status is not CheckStatus.OK:
            return CheckResult(
                status=CheckStatus.INFORMATIONAL,
                detail="not checked - no upstream named for it to read",
            )
        branch_or_tag = BasstlerProject.branch_or_tag_matching(plugin=clone.plugin_root)
        if branch_or_tag is None:
            return CheckResult(
                status=CheckStatus.INFORMATIONAL,
                detail="not checked - the plugin names no release for it to run; see "
                f"{SetupCheckName.BASSTLER_VERSION}",
            )
        branch = UpstreamReviewsActionUpdate.fork_branch(
            project_root=clone.project_root
        )
        state, installed = ActionInstallation(branch_or_tag=branch_or_tag).state(
            branch=branch
        )
        fork = CredentialRedaction.from_environment().redacted(
            text=branch.repository.location
        )
        install_command = (
            f"{Path(sys.executable).as_posix()} "
            f"{ActionBranch.install_module_options(branch_or_tag=branch_or_tag)}"
        )
        match state:
            case InstallationState.CURRENT:
                return CheckResult(
                    status=CheckStatus.OK,
                    detail=f"'{fork}' runs basstler {branch_or_tag}'s Action on "
                    f"{branch.name}",
                )
            case InstallationState.STALE:
                return CheckResult(
                    status=CheckStatus.NEEDS_SETUP,
                    detail=f"'{fork}' runs the Action at {installed or state}, not "
                    f"{branch_or_tag} - run: {install_command}",
                )
            case InstallationState.MISSING:
                return CheckResult(
                    status=CheckStatus.INFORMATIONAL,
                    detail=f"not installed on '{fork}' - /upstream-reviews reads the "
                    "upstream from the session instead; to read it in the fork's "
                    f"Actions, run: {install_command}",
                )
