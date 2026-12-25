"""
Tests for basstler.recommender.landed_elsewhere: merged work of repositories the
recommender cannot read itself.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.recommender.landed_elsewhere import (
    LandedElsewhere,
    MergedElsewhere,
    RepositoryElsewhere,
)
from basstler.recommender.work_past import (
    MergedPullRequest,
    WorkGroup,
    WorkGrouping,
)

from .work_past_builders import TOOLBOX, moment


@pytest.mark.parametrize(
    ("focus_area_name", "group"),
    [("tooling", WorkGroup.TOOLS), ("company", WorkGroup.OTHER)],
)
def test_merged_work_is_for_what_its_repository_serves(
    tmp_path: Path, focus_area_name: str, group: WorkGroup
):
    """
    The file names one merged pull request and reads back as it was written.
    """
    LandedElsewhere(
        repositories=(
            RepositoryElsewhere(
                repository=TOOLBOX,
                focus_area_name=focus_area_name,
                pull_requests=(
                    MergedElsewhere(
                        pull_request_number=3,
                        landed_at=moment(4),
                        hand_written_line_count=12,
                    ),
                ),
            ),
        )
    ).write_to(folder=tmp_path)

    merged = LandedElsewhere.read_from(folder=tmp_path).merged_pull_requests(
        grouping=WorkGrouping(tools_area_name="tooling", tool_matchers=())
    )

    assert merged == (
        MergedPullRequest(
            repository=TOOLBOX,
            pull_request_number=3,
            landed_at=moment(4),
            hand_written_line_count=12,
            group=group,
        ),
    )
