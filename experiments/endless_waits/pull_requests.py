"""
The pull requests of basstler, as GitHub listed them on the day of the measurement.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

# %% one pull request


class ListedPullRequest(ValidatedJSONModel):
    """
    When a pull request was opened and closed, and the commit it landed as.
    """

    number: int
    """
    Its number, kept when the repository moved between owners.
    """

    created_at: datetime
    """
    When it was opened.
    """

    merged_at: datetime | None
    """
    When it was merged, ``None`` when it was not.
    """

    closed_at: datetime | None
    """
    When it was closed, ``None`` while it is open.
    """

    merge_commit_sha: str | None
    """
    The commit it landed as, or GitHub's trial merge of an open one.
    """


# %% all of them


@dataclass(frozen=True, kw_only=True)
class PullRequestListing:
    """
    Every pull request, by its number.
    """

    by_number: dict[int, ListedPullRequest]
    """
    The pull requests.
    """

    @classmethod
    def from_file(cls, *, path: Path) -> PullRequestListing:
        """
        :param path: A JSON list of pull requests.
        :return: The listing.
        """
        listed = [
            ListedPullRequest.from_json(data=entry)
            for entry in json.loads(TextFile(path=path).read())
        ]
        return cls(by_number={entry.number: entry for entry in listed})

    @property
    def merged(self) -> list[ListedPullRequest]:
        """
        The merged ones, the first merged first.
        """
        return sorted(
            (entry for entry in self.by_number.values() if entry.merged_at is not None),
            key=lambda entry: (entry.merged_at, entry.number),
        )
