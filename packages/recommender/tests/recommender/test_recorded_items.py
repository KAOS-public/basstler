"""
Tests for basstler.recommender.recorded_items: a record's items as they stood before
their work began, and how many others waited for each.
"""

from __future__ import annotations

from basstler.recommender.recorded_items import ItemRecord

from basstler_testing.constants.paths import DailyListDataset

RECORD = ItemRecord.read_from(file=DailyListDataset.RECORDED_ITEMS.value)
"""
The dataset's record.
"""


def test_an_item_begun_before_it_was_written_down_is_left_out():
    """
    Its text may say how the work went.
    """
    assert [item.identifier for item in RECORD.items] == [
        "figure-script",
        "faster-build",
        "new-theme",
    ]


def test_an_item_is_waited_for_by_name_by_plan_and_through_others():
    """
    The theme waits for the whole thesis plan, of which the figures wait for the build;
    the chapter, left out, is not counted as waiting for the figures.
    """
    assert {
        task.recorded.identifier: (
            task.recorded.text_before_start.depends_on,
            task.leverage,
        )
        for task in RECORD.tasks
    } == {
        "figure-script": (("toolbox/faster-build",), 1),
        "faster-build": ((), 2),
        "new-theme": (("owner/repo:thesis",), 0),
    }
