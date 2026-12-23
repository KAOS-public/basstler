"""
Reading a repository's open pull requests from GitHub, and their commits into a clone.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from basstler.class_property import classproperty
from basstler.git.command_options import GitOption
from basstler.git.remote import Remote
from basstler.github.client import GitHubClient
from basstler.github.repository import HasRepository, PullRequestReference
from basstler.github.repository_access import PullRequestListState
from basstler.github.repository_details import RepositoryDetailsRead
from basstler.github.rest_models import PullRequestEnd, RestPullRequestSummary
from basstler.unstack.stacked_change import OpenStacks


@dataclass(frozen=True, kw_only=True)
class OpenStacksReader(HasRepository):
    """
    Reads every open pull request of :attr:`repository`.
    """

    client: GitHubClient
    """
    The client GitHub is read through.
    """

    remote: Remote
    """
    The remote of the current clone that is :attr:`repository`.
    """

    @classproperty
    def fetched_references(cls) -> str:
        """
        Where in the clone the fetched commits are kept, away from its branches.
        """
        return "refs/basstler/unstack"

    def read(self) -> OpenStacks:
        """
        :return: The open pull requests, at the commits just fetched. A shallow clone gets
            its whole history first.
        """
        listed = [
            RestPullRequestSummary.from_json(data=entry)
            for entry in self.client.get_entries(
                path=PullRequestListState.OPEN.path_on(repository=self.repository)
            )
        ]
        details = RepositoryDetailsRead(repository=self.repository)
        default_branch = details.parse(
            body=self.client.get(path=details.path)
        ).default_branch
        landing = f"{self.fetched_references}/default-branch"
        self.remote.git.run(
            "fetch",
            GitOption.QUIET,
            GitOption.NO_TAGS,
            GitOption.NO_WRITE_FETCH_HEAD,
            *([GitOption.UNSHALLOW] if self._is_shallow else []),
            self.remote.location,
            f"+refs/heads/{default_branch.name}:{landing}",
            *(
                f"+{self._reference_to(pull_request=one).head_reference}"
                f":{self._kept_reference(pull_request=one)}"
                for one in listed
            ),
        )
        return OpenStacks(
            git=self.remote.git,
            pull_requests=tuple(
                self._at_fetched_commit(pull_request=one) for one in listed
            ),
            default_branch=PullRequestEnd(
                repository=self.repository,
                name=default_branch.name,
                commit=self.remote.git.commit_at(reference=landing),
            ),
        )

    @property
    def _is_shallow(self) -> bool:
        """
        Whether the clone was made without its old commits, among which a branch may
        have left another.
        """
        answer = self.remote.git.run("rev-parse", "--is-shallow-repository")
        return answer == "true"

    def _reference_to(
        self, *, pull_request: RestPullRequestSummary
    ) -> PullRequestReference:
        """
        :param pull_request: An open pull request.
        :return: The reference to it.
        """
        return PullRequestReference(
            repository=self.repository, number=pull_request.number
        )

    def _kept_reference(self, *, pull_request: RestPullRequestSummary) -> str:
        """
        :param pull_request: An open pull request.
        :return: The reference its head is kept under in the clone.
        """
        return f"{self.fetched_references}/heads/{pull_request.number}"

    def _at_fetched_commit(
        self, *, pull_request: RestPullRequestSummary
    ) -> RestPullRequestSummary:
        """
        :param pull_request: An open pull request, as listed.
        :return: It with its head at the commit fetched, which may be newer.
        """
        commit = self.remote.git.commit_at(
            reference=self._kept_reference(pull_request=pull_request)
        )
        return replace(pull_request, head=replace(pull_request.head, commit=commit))
