"""
Tests of the documents the owner's page is made of.
"""

from __future__ import annotations

import pytest

from basstler.recommender.page_documents import RecommendationDocument
from basstler.recommender.work_task import TaskKind

# %% an entry of the list


@pytest.mark.parametrize("key", ["task_kind", "kind"])
def test_the_kind_of_a_task_is_read_under_both_names_and_written_as_task_kind(
    key: str,
) -> None:
    """
    Entries kept from an earlier page still hold the earlier name.
    """
    entry = RecommendationDocument.from_json(
        data={
            "area": "tools",
            "title": "Read the change",
            "order": 1,
            "effort": "",
            "reasons": [],
            "helps": {},
            key: "review",
        }
    )
    assert entry.task_kind is TaskKind.REVIEW
    assert entry.to_json()["task_kind"] == TaskKind.REVIEW
