"""
Tests of how a pull request that was read stands, in words.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

import pytest

from basstler.github.states import CombinedCheckState, RestPullRequestState
from basstler.recommender.seen_pull_request import SeenPullRequest

from .ranked_work_builders import REPOSITORY

# %% its state


@pytest.mark.parametrize(
    ("fields", "text"),
    [
        ({"is_draft": True}, "open, a draft, checks not read"),
        (
            {"unsent_comment_count": 9, "checks": CombinedCheckState.SUCCESS},
            "open, 9 comments of yours not sent yet, checks passed",
        ),
        (
            {"checks": CombinedCheckState.FAILURE, "conflicts_with_base": True},
            "open, checks failed, conflicts with its base",
        ),
        (
            {"was_merged": True, "merged_on": date(2030, 1, 3)},
            "merged on 3 January",
        ),
        ({"state": RestPullRequestState.CLOSED}, "closed without a merge"),
    ],
)
def test_the_words_name_only_what_was_read(fields: dict[str, Any], text: str) -> None:
    """
    What was not read is said to be so or left out.
    """
    given = {"state": RestPullRequestState.OPEN, **fields}
    seen = SeenPullRequest(
        repository=REPOSITORY,
        number=12,
        read_at=datetime(2030, 1, 20, tzinfo=UTC),
        **given,
    )

    assert seen.state_text_on(day=date(2030, 1, 21)) == text
