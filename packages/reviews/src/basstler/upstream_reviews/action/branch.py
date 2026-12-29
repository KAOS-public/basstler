"""
Installing the upstream-reviews Action on the fork's own branch.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any

from basstler.git.commit import GitCommit
from basstler.git.remote import Remote
from basstler.class_property import classproperty
from basstler.git.commands import CommitTrailer, GitCommandResult, GitCommandRunner
from basstler.git.remote_branch import RemoteBranch
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.reference import ReferenceNamespace
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.regular_expression import (
    Anchor,
    CharacterClass,
    RegularExpression,
    Separator,
)
from basstler.render_common import create_template_environment
from basstler.upstream_reviews.environment import UpstreamReviewsVariable
from basstler.github.basstler_project import BasstlerProject, BasstlerWorkflowInput
from basstler.github.release_version import ReleaseVersion
from basstler.github.repository import PullRequestReference
from basstler.git_vocabulary.option import GitOption

# %% the Action branch's names


class ActionBranch(StrEnum):
    """
    Where the Action lives in the fork.
    """

    NAME = "basstler/upstream-reviews"
    """
    The branch, outside both the fork's default branch and the ``claude/`` branches
    stack maintenance owns.
    """

    REQUESTS = "basstler/upstream-reviews-requests"
    """
    Where each request gets a branch of its own, holding the request and then its
    result, so no two reads ever write the same branch.
    """

    REFRESHES = "basstler/upstream-reviews-refresh"
    """
    Where each fork pull request gets a branch of its own, whose every push asks the
    mirror to read the pull request's upstream review again.
    """

    @classmethod
    def name_refresh_branch(cls, *, fork_pull_request: PullRequestReference) -> str:
        """
        :param fork_pull_request: A fork pull request.
        :return: The branch whose pushes refresh that pull request's mirror.
        """
        return f"{cls.REFRESHES}/{fork_pull_request.number}"

    @classmethod
    def name_request_branch(cls, *, identifier: str) -> str:
        """
        :param identifier: A request's identifier.
        :return: The branch carrying that request and its result.
        """
        return f"{cls.REQUESTS}/{identifier}"

    @staticmethod
    def request_commit_message(*, subject: str, identifier: str) -> str:
        """
        :param subject: What the commit does.
        :param identifier: The request whose branch the commit is on.
        :return: The message, whose trailer marks the branch as basstler's own.
        """
        return f"{subject}\n\n{CommitTrailer.ACTION_REQUEST}: {identifier}"

    @classproperty
    def install_command(cls) -> str:
        """
        How a reader is told to install the branch or bring it up to date.
        """
        options = cls.install_module_options(
            branch_or_tag="<the basstler release the session runs>"
        )
        return f'"${{BASSTLER_PYTHON}}" {options} (/setup-personal-notes runs it)'

    @staticmethod
    def install_module_options(*, branch_or_tag: str) -> str:
        """
        :param branch_or_tag: The basstler branch or release tag the Action is to run.
        :return: What the package's interpreter is started with to install the branch or
            bring it to *branch_or_tag*.
        """
        return (
            "-m basstler.setup.steps install-upstream-reviews-action "
            f"--branch-or-tag {branch_or_tag}"
        )


class ActionFile(StrEnum):
    """
    Every file on the Action branch and on a request's branch.
    """

    WORKFLOW = ".github/workflows/upstream-reviews.yml"
    MIRROR_WORKFLOW = ".github/workflows/upstream-reviews-mirror.yml"
    README = "README.md"
    REQUEST = "request.json"
    RESULT = "result.json"
    REFRESH = "refresh.json"

    @property
    def file_name(self) -> str:
        """:return: The file's own name, without its directory."""
        return Path(self.value).name


class BasstlerSource(StrEnum):
    """
    Where the reusable workflow and the package a run installs come from.
    """

    REPOSITORY = BasstlerProject.repository.full_name
    REUSABLE_WORKFLOW = ".github/workflows/upstream-reviews-action.yml"
    MIRROR_REUSABLE_WORKFLOW = ".github/workflows/upstream-reviews-mirror.yml"
    LATEST_RELEASE = "release"
    """
    The branch the release workflow moves to each release's tag, so it always holds the
    latest one.
    """


# %% installing


class ActionTemplate(StrEnum):
    """
    The templates in :attr:`ShippedPath.TEMPLATES` the Action's files are rendered
    from.
    """

    WORKFLOW = "upstream_reviews_action_workflow.yml"
    """
    The caller workflow.
    """

    MIRROR_WORKFLOW = "upstream_reviews_mirror_workflow.yml"
    """
    The caller workflow of the mirror.
    """

    README = "upstream_reviews_action_readme.md"
    """
    What a reader browsing the fork's branches finds there.
    """

    def render(self, **context: Any) -> str:
        """
        :param context: The values the template substitutes, by name.
        :return: The rendered file, without its final newline.
        """
        return create_template_environment().get_template(self.value).render(**context)


class InstallationState(StrEnum):
    """
    How the fork's Action compares with the release installing it.
    """

    MISSING = "missing"
    STALE = "stale"
    CURRENT = "current"
    NEWER = "newer"


@dataclass(frozen=True, kw_only=True)
class ActionUpdate:
    """
    What bringing the fork's Action to a release found, and whether it changed it.
    """

    state: InstallationState
    """
    How the Action compared with the release when last read.
    """

    installed: str | None
    """
    The branch or tag it ran then, ``None`` where none is known.
    """

    push: GitCommandResult | None = None
    """
    The push bringing it to the release, ``None`` where it is not to be brought there.
    """


@dataclass(frozen=True, kw_only=True)
class ActionInstallation:
    """
    The Action as one basstler release writes it.
    """

    branch_or_tag: str
    """
    The basstler branch or release tag the workflow runs.
    """

    @classproperty
    def branch_or_tag_line(cls) -> re.Pattern[str]:
        r"""
        The line of an installed workflow naming the basstler branch or tag it runs.

        >>> pattern = ActionInstallation.branch_or_tag_line
        >>> line = pattern.search("      basstler_branch_or_tag: v4.2.2\n")
        >>> line[BasstlerWorkflowInput.BRANCH_OR_TAG]
        'v4.2.2'
        """
        return RegularExpression.sequence(
            Anchor.LINE_START,
            Separator.WHITESPACE.zero_or_more(),
            f"{BasstlerWorkflowInput.BRANCH_OR_TAG}:",
            Separator.WHITESPACE.zero_or_more(),
            CharacterClass.NON_WHITESPACE.one_or_more().captured_as(
                group=BasstlerWorkflowInput.BRANCH_OR_TAG
            ),
            Separator.WHITESPACE.zero_or_more(),
            Anchor.LINE_END,
        ).compiled()

    @property
    def workflow(self) -> str:
        """:return: The caller workflow."""
        return ActionTemplate.WORKFLOW.render(
            requests=ActionBranch.REQUESTS,
            repository=BasstlerSource.REPOSITORY,
            reusable_workflow=BasstlerSource.REUSABLE_WORKFLOW,
            branch_or_tag=self.branch_or_tag,
        )

    @property
    def mirror_workflow(self) -> str:
        """:return: The mirror's caller workflow."""
        return ActionTemplate.MIRROR_WORKFLOW.render(
            refreshes=ActionBranch.REFRESHES,
            repository=BasstlerSource.REPOSITORY,
            mirror_reusable_workflow=BasstlerSource.MIRROR_REUSABLE_WORKFLOW,
            branch_or_tag=self.branch_or_tag,
            token_secret=UpstreamReviewsVariable.UPSTREAM_READ_TOKEN,
        )

    @property
    def files(self) -> dict[ActionFile, str]:
        """:return: What installing writes."""
        return {
            ActionFile.WORKFLOW: self.workflow,
            ActionFile.MIRROR_WORKFLOW: self.mirror_workflow,
            ActionFile.README: ActionTemplate.README.render(
                refreshes=ActionBranch.REFRESHES,
                refresh=ActionFile.REFRESH,
                mirror_workflow=ActionFile.MIRROR_WORKFLOW,
                requests=ActionBranch.REQUESTS,
                request=ActionFile.REQUEST,
                workflow=ActionFile.WORKFLOW,
                result=ActionFile.RESULT,
            ),
        }

    @property
    def commit_message(self) -> str:
        """:return: The message of a commit writing :attr:`files`."""
        return f"Run basstler {self.branch_or_tag}'s upstream-reviews Action"

    def is_older_than(self, *, installed: str) -> bool:
        """
        :param installed: The branch or tag an installed Action runs.
        :return: Whether both name releases and that one is the newer.
        """
        this_release = ReleaseVersion.from_tag(tag=self.branch_or_tag)
        installed_release = ReleaseVersion.from_tag(tag=installed)
        return (
            this_release is not None
            and installed_release is not None
            and this_release < installed_release
        )

    def state(self, *, branch: RemoteBranch) -> tuple[InstallationState, str | None]:
        """
        :param branch: The fork's branch.
        :return: How it compares, and the branch or tag it runs when it is installed at
            all.
        :raises GitCommandFailed: If the fork cannot be read.
        """
        return self.state_at(branch=branch, tip=branch.read_tip())

    def state_at(
        self, *, branch: RemoteBranch, tip: GitCommit | None
    ) -> tuple[InstallationState, str | None]:
        """
        :meth:`state`, of a commit already fetched.

        :param tip: The branch's tip, ``None`` where the fork has no such branch.
        """
        workflow = (
            branch.repository.git.file_at(revision=tip, path=ActionFile.WORKFLOW)
            if tip
            else None
        )
        if workflow is None:
            return InstallationState.MISSING, None
        match = self.branch_or_tag_line.search(workflow)
        installed = match[BasstlerWorkflowInput.BRANCH_OR_TAG] if match else None
        if installed is not None and self.is_older_than(installed=installed):
            return InstallationState.NEWER, installed
        written = {
            path: branch.repository.git.file_at(revision=tip, path=path)
            for path in self.files
        }
        if written == self.files:
            return InstallationState.CURRENT, installed
        return InstallationState.STALE, installed

    def install(self, *, branch: RemoteBranch) -> bool:
        """
        Write the Action onto the fork's branch, whatever release it runs now.

        :param branch: The fork's branch.
        :return: Whether anything had to be pushed.
        :raises GitCommandFailed: If the fork cannot be read or refuses the push.
        """
        if self.state(branch=branch)[0] is InstallationState.CURRENT:
            return False
        branch.write(files=self.files, message=self.commit_message)
        return True

    def update(self, *, branch: RemoteBranch, attempts: int = 3) -> ActionUpdate:
        """
        Bring an Action the fork already has to this release, unless it runs a newer one,
        comparing again when another writer's commit landed first.

        :param branch: The fork's branch.
        :param attempts: How many times to compare and push before giving up.
        :return: What the last comparison found, and its push where it made one.
        :raises GitCommandFailed: If the fork cannot be read.
        """
        for _ in range(attempts):
            tip = branch.read_tip()
            state, installed = self.state_at(branch=branch, tip=tip)
            if state is not InstallationState.STALE:
                return ActionUpdate(state=state, installed=installed)
            # On the commit compared, so the fork refuses it once the branch moved on.
            push = branch.attempt_create(
                parent=tip, files=self.files, message=self.commit_message
            ).push
            if push.succeeded:
                break
        return ActionUpdate(state=state, installed=installed, push=push)


# %% pruning


@dataclass(frozen=True, kw_only=True)
class AbandonedRequests:
    """
    The request branches on the fork that no read waits for any more.
    """

    git: GitCommandRunner
    """
    The clone to work in.
    """

    remote: str
    """
    The fork's remote.
    """

    abandoned_after: timedelta = timedelta(hours=1)
    """
    How long after its last commit a request branch is abandoned; longer than any read
    waits for its result.
    """

    def identifiers(self) -> list[str]:
        """
        :return: The request of every branch basstler made whose last commit is older
            than :attr:`abandoned_after`; a branch whose last commit's request trailer
            does not name its own request is a person's, and never listed.
        """
        local = f"{RemoteBranch.local_reference_prefix}/{ActionBranch.REQUESTS}"
        self.git.fetch(
            f"+{ReferenceNamespace.BRANCHES}/{ActionBranch.REQUESTS}/*:{local}/*",
            remote=self.remote,
            options=(
                GitOption.NO_TAGS,
                GitOption.NO_WRITE_FETCH_HEAD,
                GitOption.PRUNE,
            ),
        )
        listed = self.git.run(
            GitSubcommand.FOR_EACH_REFERENCE,
            GitOption.COMMIT_TIME_AND_REFERENCE_FORMAT,
            local,
        )
        oldest_waited_for = time.time() - self.abandoned_after.total_seconds()
        old = [
            reference.removeprefix(f"{local}/")
            for committed, reference in (line.split() for line in listed.splitlines())
            if int(committed) < oldest_waited_for
        ]
        return [
            identifier
            for identifier in old
            if self.git.trailer_value(
                revision=UnresolvedRevision(expression=f"{local}/{identifier}"),
                trailer=CommitTrailer.ACTION_REQUEST,
            )
            == identifier
        ]

    def delete(self) -> list[str]:
        """
        Delete every abandoned request branch from the fork.

        :return: The identifiers of the deleted requests.
        :raises GitCommandFailed: If the fork refuses a deletion.
        """
        identifiers = self.identifiers()
        for identifier in identifiers:
            RemoteBranch(
                repository=Remote(git=self.git, location=self.remote),
                name=ActionBranch.name_request_branch(identifier=identifier),
            ).delete().raise_if_failed()
        return identifiers
