"""
Tests for basstler.recommender.habit_review: every habit found in one past.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.recommender.finishing_habits import HalfFinishedWork
from basstler.recommender.habit_review import HabitReview
from basstler.recommender.idea_habits import NewIdeasAroundQuiet
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.work_findings import WorkFindings
from basstler.text_file import TextFile
from basstler_testing.constants.paths import PriorityPolicyFile

from .work_past_builders import past, piece


@pytest.fixture
def policy() -> PriorityPolicy:
    """
    :return: An invented policy.
    """
    return PriorityPolicy.from_yaml(
        text=TextFile(path=PriorityPolicyFile.DAILY_LIST).read()
    )


def test_bringing_work_to_an_end_leads(policy: PriorityPolicy, tmp_path: Path):
    """
    The file reads back as it was written.
    """
    work = past(*(piece(name=f"open-{number}", started=1) for number in range(20)))
    findings = HabitReview(past=work, policy=policy).findings()
    assert findings.findings[0] == HalfFinishedWork(past=work).finding()
    findings.write_to(folder=tmp_path)
    assert WorkFindings.read_from(folder=tmp_path) == findings


def test_what_is_not_shown_comes_last(policy: PriorityPolicy):
    """
    Twenty pieces went quiet without anything new beginning elsewhere.
    """
    work = past(
        *(
            piece(name=f"quiet-{number}", started=1, days=(5, 6))
            for number in range(20)
        ),
        *(piece(name=f"waiting-{number}") for number in range(20)),
    )
    findings = HabitReview(past=work, policy=policy).findings().findings
    assert len(findings) > 2
    assert findings[-1] == NewIdeasAroundQuiet(past=work).finding()


def test_an_empty_past_shows_nothing(policy: PriorityPolicy):
    """
    Without a piece there is no first day to count from.
    """
    assert HabitReview(past=past(), policy=policy).findings() == WorkFindings()
