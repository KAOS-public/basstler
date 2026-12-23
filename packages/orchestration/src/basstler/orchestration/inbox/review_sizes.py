"""
How long the reviews are whose boards do not say it, as GitHub tells.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Self

from basstler.github.client import (
    GitHubAttemptReader,
    GitHubRestClient,
    UnauthenticatedGitHubRestClient,
)
from basstler.github.exceptions import GitHubUnreachableError
from basstler.github.pull_request_state import PullRequestRecord
from basstler.github.repository import PullRequestReference
from basstler.orchestration.inbox.board_reading import Board
from basstler.orchestration.inbox.board_rows import BoardItem, ItemKind
from basstler.orchestration.inbox.row_reading import BoardRow
from basstler.orchestration.inbox.web_page import WebPage


@dataclass(frozen=True, kw_only=True)
class ReviewSizes:
    """
    The changed lines of the pull requests that boards ask the person to review.
    """

    client: GitHubAttemptReader
    """
    What GitHub is asked through.
    """

    @classmethod
    def from_environment(cls) -> Self:
        """
        :return: The sizes this computer may read, those of public repositories where it
            has no login to GitHub.
        """
        client = GitHubRestClient()
        if client.found_credential is None:
            return cls(client=UnauthenticatedGitHubRestClient())
        return cls(client=client)

    @staticmethod
    def unsized_pull_request(
        *, row: BoardRow[BoardItem]
    ) -> PullRequestReference | None:
        """
        :param row: A board's item.
        :return: The pull request it asks to review without saying its size, ``None``
            for any other item.
        """
        content = row.content
        if content.kind is not ItemKind.REVIEW or content.lines is not None:
            return None
        return WebPage(url=content.url or "").pull_request

    def changed_lines(
        self, *, pull_requests: frozenset[PullRequestReference]
    ) -> dict[PullRequestReference, int]:
        """
        :param pull_requests: Some pull requests.
        :return: How many lines each changes, without those GitHub does not tell; no
            further one is asked for once GitHub cannot be reached.
        """
        lines: dict[PullRequestReference, int] = {}
        for pull_request in sorted(
            pull_requests, key=lambda reference: (reference.url, reference.number)
        ):
            response = self.client.attempt_get(
                path=pull_request.repository.pull_request_path(
                    number=pull_request.number
                )
            )
            if isinstance(response.failure, GitHubUnreachableError):
                break
            if response.failure is not None:
                continue
            record = PullRequestRecord.from_api(api_record=response.body)
            if record.changed_line_count is not None:
                lines[pull_request] = record.changed_line_count
        return lines

    def with_size(
        self,
        *,
        row: BoardRow[BoardItem],
        changed_lines: Mapping[PullRequestReference, int],
    ) -> BoardRow[BoardItem]:
        """
        :param row: A board's item.
        :param changed_lines: The sizes known.
        :return: The item, with its size where it lacked one that is known.
        """
        lines = changed_lines.get(self.unsized_pull_request(row=row))
        if lines is None:
            return row
        return replace(row, content=replace(row.content, lines=lines))

    def completed(self, *, boards: tuple[Board, ...]) -> tuple[Board, ...]:
        """
        :param boards: Some boards.
        :return: The boards, each review with its size where the board or GitHub tells.
        """
        wanted = {
            self.unsized_pull_request(row=row)
            for board in boards
            for row in board.items
        }
        changed_lines = self.changed_lines(pull_requests=frozenset(wanted - {None}))
        return tuple(
            replace(
                board,
                items=tuple(
                    self.with_size(row=row, changed_lines=changed_lines)
                    for row in board.items
                ),
            )
            for board in boards
        )
