"""
The run on a request's branch that answers the request a session pushed there.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from basstler.git.commit import GitCommit
from basstler.git.remote import Remote
from basstler.git.commands import GitCommandRunner
from basstler.git.remote_branch import RemoteBranch
from basstler.github.repository_access import GitHubRepository
from basstler.text_file import TextFile
from basstler.upstream_reviews.action.branch import ActionBranch, ActionFile
from basstler.upstream_reviews.action.open_pull_requests import (
    OpenPullRequestsAnswer,
    OpenPullRequestsRequest,
)

# %% the run


@dataclass(frozen=True, kw_only=True)
class ActionRun:
    """
    One run answering the request pushed on its own branch, with the runner's
    credential.
    """

    request_file: Path
    """
    The pushed request.
    """

    git: GitCommandRunner
    """
    The checkout of the request's branch.
    """

    remote: str
    """
    The fork's remote in :attr:`git`.
    """

    def answer(self) -> OpenPullRequestsAnswer:
        """
        :return: The upstream read as the pushed request asks.
        """
        request = OpenPullRequestsRequest.from_json(
            data=json.loads(TextFile(path=self.request_file).read())
        )
        return OpenPullRequestsAnswer.answering(
            request=request,
            upstream=GitHubRepository.from_environment(repository=request.upstream),
        )

    def publish_answer(self) -> GitCommit:
        """
        Answer the pushed request and commit the answer onto the request's branch.

        :return: The pushed commit.
        :raises GitCommandFailed: If the fork refuses the push.
        """
        answer = self.answer()
        return RemoteBranch(
            repository=Remote(git=self.git, location=self.remote),
            name=ActionBranch.name_request_branch(identifier=answer.request_identifier),
        ).write(
            files={ActionFile.RESULT: answer},
            message=ActionBranch.request_commit_message(
                subject="Answer", identifier=answer.request_identifier
            ),
        )
