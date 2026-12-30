"""
The setup checks of what the session works as: its access to the notes and its git
identity.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from basstler.class_property import classproperty
from basstler.github.client import GitHubAttemptClient, GitHubRestClient
from basstler.locations import ClaudeCodeVariable
from basstler.personal_notes.access import NotesRepositoryAccess
from basstler.personal_notes.fetched_notes import FetchedNotes
from basstler.personal_notes.git_identity import CommitAuthor, GitIdentityRecord
from basstler.setup.checks import SetupCheck
from basstler.setup.environment import GitAuthorVariable
from basstler.setup.locations import SetupPluginLocation
from basstler.setup.report import (
    CheckResult,
    CheckStatus,
    InspectedClone,
    SetupCheckName,
)
from basstler.setup.session_start_steps import SetupVerdict

# %% what the session works as


@dataclass(frozen=True, kw_only=True)
class NotesRepositoryAccessCheck(SetupCheck):
    """
    A cloud session reaches the repository the notes are kept in.
    """

    client: GitHubAttemptClient = field(default_factory=GitHubRestClient)
    """
    Reads the notes repository.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.NOTES_REPOSITORY_ACCESS

    def result(self, *, clone: InspectedClone) -> CheckResult:
        access = (
            NotesRepositoryAccess.from_clone(
                project_root=clone.project_root, environment=os.environ
            )
            if ClaudeCodeVariable.REMOTE.is_true()
            else None
        )
        missing = (
            None
            if access is None
            else access.missing_access(
                client=self.client, retry_command=SetupVerdict.retry_command
            )
        )
        if missing is None:
            return CheckResult(
                status=CheckStatus.OK,
                detail="the notes repository is the checkout's own, or this session "
                "reaches it",
            )
        return CheckResult(
            status=CheckStatus.NEEDS_SETUP, detail=" ".join(missing.split())
        )


@dataclass(frozen=True, kw_only=True)
class GitIdentityCheck(SetupCheck):
    """
    A commit made in the clone is authored by the identity the notes record.
    """

    client: GitHubAttemptClient = field(default_factory=GitHubRestClient)
    """
    Asks GitHub whose credential the session holds.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.GIT_IDENTITY

    @classproperty
    def precedence_note(cls) -> str:
        """
        Where to look for what sets an identity other than the recorded one.
        """
        if any(variable.read() for variable in GitAuthorVariable):
            return (
                f"{'/'.join(GitAuthorVariable)} are set in this environment, which "
                "outranks every git config file"
            )
        return "check user.name and user.email in git config --local and --global"

    def result(self, *, clone: InspectedClone) -> CheckResult:
        notes = clone.fetched_notes()
        if notes.serving_remote is None:
            return CheckResult(
                status=CheckStatus.NEEDS_SETUP,
                detail="not checked - the branch that would record it doesn't exist yet",
            )
        in_force = CommitAuthor.in_force(git=notes.branch.git)
        if in_force is None:
            return CheckResult(
                status=CheckStatus.NEEDS_SETUP,
                detail="git cannot determine an author identity here at all - commits "
                "will fail until user.name and user.email are set",
            )
        return self.compare(in_force=in_force, notes=notes, clone=clone)

    def compare(
        self, *, in_force: CommitAuthor, notes: FetchedNotes, clone: InspectedClone
    ) -> CheckResult:
        """
        :param in_force: Who a commit made now is authored by.
        :param notes: The notes, which record who it should be.
        :param clone: The clone to check.
        :return: Whether they are the same.
        """
        path = GitIdentityRecord.from_session(
            project_root=clone.project_root, environment=os.environ, client=self.client
        ).path
        where = f"'{path}' on '{notes.branch.location.branch}'"
        configuration = notes.text_of(path=path)
        recorded = (
            None
            if configuration is None
            else CommitAuthor.from_configuration(
                git=notes.branch.git, configuration=configuration
            )
        )
        if recorded is None:
            return CheckResult(
                status=CheckStatus.NEEDS_SETUP,
                detail=f"no complete {where} - commits here are authored as {in_force},"
                " and a fresh clone gets no identity at all - run "
                f"./{SetupPluginLocation.GIT_IDENTITY_SAVING_SCRIPT.name} --name "
                "<your name> --email <your email>",
            )
        if recorded != in_force:
            return CheckResult(
                status=CheckStatus.NEEDS_SETUP,
                detail=f"'{path}' records {recorded}, but commits here are authored as "
                f"{in_force} - {self.precedence_note}",
            )
        return CheckResult(
            status=CheckStatus.OK,
            detail=f"commits here are authored as {in_force}, matching {where}",
        )
