"""
Opening an item's work: its branch and its draft pull request.
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass
from pathlib import Path

from krrood.patterns.interface import Interface

from basstler.git.base_and_head import BaseAndHead
from basstler.git.branch import Branch
from basstler.git.commands import GitCommandRunner
from basstler.environment import GitHubCredentialVariable
from basstler.git_reference import ReferenceNamespace
from basstler.git_subcommand import GitSubcommand, RemoteSubcommand
from basstler.github.client import (
    GitHubHttpClient,
    GitHubRestClient,
    UnauthenticatedGitHubRestClient,
)
from basstler.github.exceptions import GitHubUnreachableError
from basstler.github.pull_request import NewPullRequest
from basstler.github.pull_request_record import (
    PullRequestField,
)
from basstler.github.repository import (
    GitHubAddress,
    PullRequestReference,
)
from basstler.plan.item_bootstrap.documents import PlanDocuments, ProjectCheckout
from basstler.plan.item_bootstrap.exceptions import (
    BranchAlreadyPublishedError,
    PullRequestDetailsMissingError,
    PullRequestRefusedError,
    PullRequestUnconfirmedError,
    UnknownBaseBranchError,
)
from basstler.plan.item_bootstrap.manifest_text import ManifestText
from basstler.plan.item_bootstrap.report import BootstrapReport, LandedRemoval
from basstler.plan.kickoff_review import OwedReview, OwedReviewLedger
from basstler.plan.model import (
    ItemStatus,
    ManifestKey,
)
from basstler.git_option import GitOption

# %% opening the work


class PullRequestOpener(Interface):
    """
    Creating a pull request on a forge, so the git work around it is testable without
    network access.
    """

    @abstractmethod
    def open_pull_request(
        self, *, pull_request: NewPullRequest
    ) -> PullRequestReference:
        """
        Create *pull_request*.

        :param pull_request: The pull request to create.
        :raises PullRequestRefusedError: If the remote declines it.
        :raises PullRequestUnconfirmedError: If the remote does not answer.
        :return: The created pull request.
        """


@dataclass(frozen=True, kw_only=True)
class GitHubPullRequestOpener(PullRequestOpener):
    """
    Opens pull requests through GitHub's REST API.

    Sends a bearer token when the environment supplies one and nothing otherwise, since
    inside a Claude Code session the agent proxy supplies the credential.
    """

    api_root: str = GitHubAddress.API
    """
    The API host, overridable for a GitHub Enterprise deployment.
    """

    def open_pull_request(
        self, *, pull_request: NewPullRequest
    ) -> PullRequestReference:
        response = self.client.attempt_send(write=pull_request)
        if isinstance(response.failure, GitHubUnreachableError):
            raise PullRequestUnconfirmedError(detail=response.failure.error_message())
        if response.failure is not None:
            raise PullRequestRefusedError(detail=response.failure.error_message())
        return PullRequestReference(
            repository=pull_request.branches.base.repository,
            number=response.body[PullRequestField.NUMBER.key],
        )

    @property
    def client(self) -> GitHubHttpClient:
        """
        What the creation is sent through, sending the environment's token if it carries
        one.
        """
        if GitHubCredentialVariable.first_set() is None:
            return UnauthenticatedGitHubRestClient(api_root=self.api_root)
        return GitHubRestClient(api_root=self.api_root)


@dataclass(frozen=True, kw_only=True)
class WorkOpenRequest:
    """
    What opening an item's work needs: the branch to create and the pull request to open
    on it.
    """

    plan_identifier: str
    """
    The plan the item belongs to.
    """

    item_identifier: str
    """
    The item being opened, which must already be tracked.
    """

    branch: str
    """
    The branch to create and publish.
    """

    base_branch: str
    """
    The branch to create it from and target the pull request at.
    """

    session_url: str
    """
    The session doing the work, recorded on the item.

    Required rather than derived: a session's environment cannot be asked which session
    it is, and a script that guessed would record something wrong in silence.
    """

    pull_request_title: str | None = None
    """
    The pull request's title, needed only when this module creates it.
    """

    pull_request_body: str | None = None
    """
    The pull request's description, needed only when this module creates it.
    """

    pull_request_number: int | None = None
    """
    A pull request the caller has already created, so that it is attributed to them;
    ``None`` to have this module create it.
    """


@dataclass(kw_only=True)
class WorkOpener:
    """
    The git half of opening an item's work: branch from the base, mark the start, and
    publish.
    """

    project_root: Path
    """
    The repository the branch is created in.
    """

    remote: str = "origin"
    """
    The remote the branch is published to.
    """

    def publish(self, *, request: WorkOpenRequest) -> None:
        """
        Create the branch from its base and push it, so a pull request has a head.

        The opening commit is empty by construction: the whole point of this tool is
        that the branch exists before any implementation does, and a pull request needs
        a commit its base does not have.

        :param request: The work being opened.
        :raises UnknownBaseBranchError: If this clone has no branch of the base's name.
        """
        checkout = ProjectCheckout(project_root=self.project_root)
        base_reference = f"{ReferenceNamespace.BRANCHES}/{request.base_branch}"
        if not checkout.attempt_git(
            GitSubcommand.SHOW_REFERENCE,
            GitOption.VERIFY,
            GitOption.QUIET,
            base_reference,
        ).succeeded:
            raise UnknownBaseBranchError(base_branch=request.base_branch)
        checkout.run_git(
            GitSubcommand.CHECKOUT, GitOption.NEW_BRANCH, request.branch, base_reference
        )
        checkout.run_git(
            GitSubcommand.COMMIT,
            GitOption.ALLOW_EMPTY,
            GitOption.QUIET,
            GitOption.MESSAGE,
            f"Bootstrap {request.item_identifier}",
        )
        branch_reference = f"{ReferenceNamespace.BRANCHES}/{request.branch}"
        checkout.run_git(
            RemoteSubcommand.PUSH,
            GitOption.SET_UPSTREAM,
            GitOption.END_OF_OPTIONS,
            self.remote,
            f"{branch_reference}:{branch_reference}",
        )

    def open(
        self,
        *,
        request: WorkOpenRequest,
        pull_request_opener: PullRequestOpener | None = None,
    ) -> BootstrapReport:
        """
        Create the item's branch and draft pull request, record both on the item, and
        record the code review its pull request is owed. A pull request the remote
        declines or does not answer leaves the published branch; a refused save leaves
        the pull request too. Every other refusal leaves nothing behind.

        :param request: The work to open.
        :param pull_request_opener: What creates the pull request, defaulting to GitHub.
        :raises UnknownItemError: If the plan does not track the item yet.
        :raises ItemInBracketsError: If the item is not written over lines of its own.
        :raises PullRequestDetailsMissingError: If it must create a pull request but was
            given nothing to create one from.
        :raises BranchAlreadyPublishedError: If the branch already exists on the remote.
        :raises UnknownBaseBranchError: If it must create the branch and this clone has
            no branch of the base's name.
        :raises PullRequestRefusedError: If the pull request could not be created.
        :raises PullRequestUnconfirmedError: If GitHub did not answer the creation.
        :raises PlanSaveRefusedError: If the edited plan breaks a rule or a size limit.
        :return: What was opened.
        """
        opener = pull_request_opener or GitHubPullRequestOpener()
        if request.pull_request_number is None and not (
            request.pull_request_title and request.pull_request_body
        ):
            raise PullRequestDetailsMissingError(
                item_identifier=request.item_identifier
            )
        documents = PlanDocuments.load(
            plan_identifier=request.plan_identifier, project_root=self.project_root
        )
        repository = documents.repository_for(item_identifier=request.item_identifier)
        manifest_text = ManifestText.from_text(manifest_text=documents.manifest_text)
        # An item whose lines cannot be edited is refused before anything is published.
        manifest_text.locate_item_block(
            plan_identifier=request.plan_identifier,
            item_identifier=request.item_identifier,
        )

        if not ProjectCheckout(project_root=self.project_root).branch_is_published(
            branch=request.branch, remote=self.remote
        ):
            self.publish(request=request)
        elif request.pull_request_number is None:
            raise BranchAlreadyPublishedError(branch=request.branch, remote=self.remote)

        created = (
            PullRequestReference(
                repository=repository, number=request.pull_request_number
            )
            if request.pull_request_number is not None
            else opener.open_pull_request(
                pull_request=NewPullRequest(
                    branches=BaseAndHead(
                        base=Branch(repository=repository, name=request.base_branch),
                        head=Branch(repository=repository, name=request.branch),
                    ),
                    title=request.pull_request_title,
                    body=request.pull_request_body,
                )
            )
        )

        opened_manifest_text = manifest_text.set_item_fields(
            plan_identifier=request.plan_identifier,
            item_identifier=request.item_identifier,
            values_by_key={
                ManifestKey.BRANCH: request.branch,
                ManifestKey.PULL_REQUEST_NUMBER: created.number,
                ManifestKey.SESSION: request.session_url,
                ManifestKey.STATUS: ItemStatus.IN_PROGRESS.value,
            },
        )
        saved = documents.save(
            manifest_text=opened_manifest_text,
            roadmap_text=documents.roadmap_text,
            project_root=self.project_root,
        )
        OwedReviewLedger(git=GitCommandRunner(working_directory=self.project_root)).owe(
            review=OwedReview(
                branch=request.branch,
                base_branch=request.base_branch,
                remote=self.remote,
                pull_request_number=created.number,
            )
        )
        return BootstrapReport(
            plan_identifier=request.plan_identifier,
            item_identifier=request.item_identifier,
            branch=request.branch,
            pull_request_number=created.number,
            pull_request_url=(
                created.url if request.pull_request_number is None else None
            ),
            removal=LandedRemoval.from_saved_plan(
                saved=saved, item_identifier=request.item_identifier
            ),
        )
