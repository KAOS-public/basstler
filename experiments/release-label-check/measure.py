"""
Runs the release label check on every merged pull request of a repository.

Usage:
    .venv/bin/python experiments/release-label-check/measure.py --repository <owner/name>
"""

from __future__ import annotations

from collections import Counter

from cyclopts import App

from basstler.github.client import GitHubRestClient
from basstler.github.release_label_check import DescribedPullRequest
from basstler.github.repository_access import PullRequestListState
from basstler.github.repository_option import RepositoryArgument

app = App(help=__doc__)
"""
The measurement.
"""


class ClosedPullRequest(DescribedPullRequest):
    """
    A closed pull request, merged or not.
    """

    merged_at: str | None
    """
    When it merged, as an ISO 8601 timestamp, ``None`` unless it did.
    """


@app.default
def measure(*, repository: RepositoryArgument) -> None:
    """
    Print each mismatch, then how many merged pull requests declare each part.

    :param repository: The repository, as ``owner/name``.
    """
    closed = GitHubRestClient().get_entries(
        path=PullRequestListState.CLOSED.path_on(repository=repository)
    )
    pulls = [ClosedPullRequest.from_json(data=entry) for entry in closed]
    merged = sorted(
        (pull for pull in pulls if pull.merged_at is not None),
        key=lambda pull: pull.number,
    )
    declared: Counter[str] = Counter()
    for pull in merged:
        declared[pull.declaration.part if pull.declaration else "nothing"] += 1
        if pull.mismatch is not None:
            print(pull.mismatch)
    print(f"{len(merged)} merged pull requests, the last #{merged[-1].number}.")
    for part, count in declared.items():
        print(f"{count} declare {part}.")


if __name__ == "__main__":
    app()
