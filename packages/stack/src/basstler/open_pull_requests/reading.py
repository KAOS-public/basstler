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
from basstler.github.repository_access import GitHubRepository, PullRequestListState
from basstler.github.repository_details import RepositoryDetailsRead
from basstler.github.rest_models import PullRequestEnd
from basstler.open_pull_requests.model import OpenPile, OpenPullRequest


@dataclass(frozen=True, kw_only=True)
class OpenPileReader(HasRepository):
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
        return "refs/basstler/open-pull-requests"

    def read(self) -> OpenPile:
        """
        :return: The open pull requests, at the commits just fetched.
        """
        listed = [
            OpenPullRequest.from_json(data=entry)
            for entry in self.client.get_entries(
                path=PullRequestListState.OPEN.path_on(repository=self.repository)
            )
        ]
        details = RepositoryDetailsRead(repository=self.repository)
        default_branch = details.parse(
            body=self.client.get(path=details.path)
        ).default_branch
        opened = {pull_request.head.name for pull_request in listed}
        base_names = {pull_request.base.name for pull_request in listed} - opened
        references = {
            f"refs/heads/{name}": f"{self.fetched_references}/bases/{name}"
            for name in sorted(base_names | {default_branch.name})
        } | {
            self._head_reference(pull_request=pull_request): self._kept_reference(
                pull_request=pull_request
            )
            for pull_request in listed
        }
        self.remote.git.run(
            "fetch",
            GitOption.QUIET,
            GitOption.NO_TAGS,
            GitOption.NO_WRITE_FETCH_HEAD,
            self.remote.location,
            *(f"+{source}:{kept}" for source, kept in references.items()),
        )
        return OpenPile(
            git=self.remote.git,
            pull_requests=tuple(
                self._at_fetched_commits(
                    pull_request=pull_request, base_names=base_names
                )
                for pull_request in listed
            ),
            default_branch=PullRequestEnd(
                repository=self.repository,
                name=default_branch.name,
                commit=self._base_commit(name=default_branch.name),
            ),
            checks=GitHubRepository(repository=self.repository, client=self.client),
        )

    def _head_reference(self, *, pull_request: OpenPullRequest) -> str:
        """
        :param pull_request: An open pull request.
        :return: The reference GitHub keeps its head under.
        """
        return PullRequestReference(
            repository=self.repository, number=pull_request.number
        ).head_reference

    def _kept_reference(self, *, pull_request: OpenPullRequest) -> str:
        """
        :param pull_request: An open pull request.
        :return: The reference its head is kept under in the clone.
        """
        return f"{self.fetched_references}/heads/{pull_request.number}"

    def _base_commit(self, *, name: str) -> str:
        """
        :param name: A fetched branch pull requests are opened on.
        :return: The commit it is at.
        """
        return self.remote.git.commit_at(
            reference=f"{self.fetched_references}/bases/{name}"
        )

    def _at_fetched_commits(
        self, *, pull_request: OpenPullRequest, base_names: set[str]
    ) -> OpenPullRequest:
        """
        :param pull_request: An open pull request, as listed.
        :param base_names: The fetched branches pull requests are opened on.
        :return: It with its ends at the commits fetched, which may be newer.
        """
        head = replace(
            pull_request.head,
            commit=self.remote.git.commit_at(
                reference=self._kept_reference(pull_request=pull_request)
            ),
        )
        base = pull_request.base
        if base.name in base_names:
            base = replace(base, commit=self._base_commit(name=base.name))
        return replace(pull_request, head=head, base=base)
