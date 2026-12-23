"""
Print the numbers of the problem: how many pull requests are open, how old and how large
they are, and how soon the others merged.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from pathlib import Path

from recorded import RecordedPullRequest, Recording

from basstler.git.commands import GitCommandRunner

# %% ends


def merged_between(
    *,
    pull_requests: Sequence[RecordedPullRequest],
    earliest: timedelta,
    latest: timedelta,
) -> str:
    """
    :param pull_requests: Pull requests.
    :param earliest: An age.
    :param latest: A higher age.
    :return: How many of those open at the first age had merged by the second.
    """
    asked = [
        one
        for one in pull_requests
        if one.closed_at is None or one.closed_at - one.created_at > earliest
    ]
    merged = [
        one
        for one in asked
        if one.merged_at is not None and one.closed_at - one.created_at <= latest
    ]
    return f"{len(merged)} of {len(asked)} ({len(merged) / len(asked):.0%})"


# %% the numbers


def main() -> None:
    """
    Print them.
    """
    recording = Recording(clone=GitCommandRunner(working_directory=Path.cwd()))
    now, day = recording.taken_at, timedelta(days=1)
    still_open = [one for one in recording.pull_requests if one.closed_at is None]
    recent = [
        one
        for one in recording.pull_requests
        if one.created_at >= datetime.fromisoformat("2026-11-08T00:00:00+00:00")
    ]
    print(
        f"{len(still_open)} open, {sum(one.is_draft for one in still_open)} drafts, "
        f"{sum(one.created_at.date() == now.date() for one in still_open)} opened today"
    )
    print(
        "merged within a day: "
        + merged_between(
            pull_requests=[one for one in recent if now - one.created_at >= day],
            earliest=timedelta(0),
            latest=day,
        )
    )
    print(
        "open after a week, merged in the next: "
        + merged_between(
            pull_requests=[one for one in recent if now - one.created_at >= 14 * day],
            earliest=7 * day,
            latest=14 * day,
        )
    )


if __name__ == "__main__":
    main()
