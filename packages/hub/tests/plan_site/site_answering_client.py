"""
A stand-in for GitHub that answers a site repository's resource and records writes.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from http import HTTPStatus

from basstler.github.client import (
    GitHubAttemptClient,
    GitHubResponse,
    GitHubWrite,
    HttpMethod,
)
from basstler.github.credential import CredentialProvider
from basstler.github.exceptions import GitHubRequestFailed

from basstler_testing.constants.paths import DatasetLocation
from basstler.text_file import TextFile

SITE_DETAILS = json.loads(
    TextFile(path=DatasetLocation.REPOSITORY_TRUNK_DEFAULT_BRANCH).read()
)
"""
The resource the stand-in site repository answers with.
"""

# %% a site repository answering from memory


@dataclass(kw_only=True)
class SiteAnsweringClient(GitHubAttemptClient):
    """
    Answers the site repository's resource, or refuses it with :attr:`refusal`, and
    accepts and records every write.
    """

    refusal: HTTPStatus | None = None
    """
    The status reading the site repository is refused with, ``None`` to answer it.
    """

    reads: list[str] = field(default_factory=list)
    """
    The path of every read, oldest first.
    """

    writes: list[GitHubWrite] = field(default_factory=list)
    """
    Every write sent, oldest first.
    """

    def attempt_get(self, *, path: str) -> GitHubResponse:
        self.reads.append(path)
        if self.refusal is None:
            return GitHubResponse(body=SITE_DETAILS)
        return GitHubResponse(
            body=None,
            failure=GitHubRequestFailed(
                status=self.refusal,
                detail="",
                method=HttpMethod.GET,
                path=path,
                credential_origin=CredentialProvider.CALLER,
            ),
        )

    def attempt_send(self, *, write: GitHubWrite) -> GitHubResponse:
        self.writes.append(write)
        return GitHubResponse(body=None)
