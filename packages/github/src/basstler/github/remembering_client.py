"""
A client for one run that reads a great many things of GitHub.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any, Self

from basstler.github.client import (
    GitHubFullClient,
    GitHubResponse,
    GitHubRestClient,
    GitHubWrite,
    RequestPace,
    RetryPolicy,
)


@dataclass(kw_only=True)
class RememberingGitHubClient(GitHubFullClient):
    """
    Asks GitHub for each path once, so everything one run makes says the same of it.

    .. warning::
        What changes on GitHub during the run is not seen, so it is for short runs that
        only read.
    """

    client: GitHubFullClient
    """
    What asks GitHub.
    """

    answer_by_path: dict[str, GitHubResponse] = field(default_factory=dict)
    """
    The answer to each path read on its own so far, refusals included.
    """

    pages_by_path: dict[str, list[Any]] = field(default_factory=dict)
    """
    The pages of each listing read so far.
    """

    @classmethod
    def for_many_reads(cls) -> Self:
        """
        :return: A client with the environment's credential that stays within what
            GitHub allows a minute, and waits where GitHub asks it to.
        """
        return cls(
            client=GitHubRestClient(
                pace=RequestPace(),
                retry_policy=RetryPolicy(
                    longest_rate_limit_wait=timedelta(minutes=2),
                    asks_again_after_timeout=True,
                ),
            )
        )

    @property
    def has_credential(self) -> bool:
        """
        Whether :attr:`client` has one.
        """
        return self.client.has_credential

    def get(self, *, path: str) -> Any:
        return self.attempt_get(path=path).raise_if_failed()

    def attempt_get(self, *, path: str) -> GitHubResponse:
        if path not in self.answer_by_path:
            self.answer_by_path[path] = self.client.attempt_get(path=path)
        return self.answer_by_path[path]

    def get_pages(self, *, path: str) -> list[Any]:
        if path not in self.pages_by_path:
            self.pages_by_path[path] = self.client.get_pages(path=path)
        return self.pages_by_path[path]

    def attempt_send(self, *, write: GitHubWrite) -> GitHubResponse:
        return self.client.attempt_send(write=write)
