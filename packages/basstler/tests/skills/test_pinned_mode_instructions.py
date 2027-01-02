"""
Tests that the skills resolving a pinned mode say how to go on when it cannot be read.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.plan.item_mode import CommandLineOption, PlanItemModeExitCode
from basstler.text_file import TextFile

from basstler_testing.constants.paths import SkillDirectory
from basstler_testing.skill_reading import SkillReading
from .test_skill_document_sizes import reading_set


@pytest.mark.parametrize(
    "directory",
    [
        SkillDirectory.PLAN_ITEM_KICKOFF,
        SkillDirectory.PLAN_ITEM_RESOLVE,
        SkillDirectory.PULL_REQUEST_RESOLVE,
    ],
)
def test_a_skill_asks_the_user_when_the_pinned_mode_cannot_be_read(directory: Path):
    """
    A document the skill reads names the refusal's status, the question's tool and the
    option the answer is passed with, in one paragraph.
    """
    status = PlanItemModeExitCode.PINNED_MODES_UNREADABLE
    [paragraph] = [
        paragraph
        for document in reading_set(SkillReading(directory=directory).instructions_path)
        for paragraph in TextFile(path=document).read().split("\n\n")
        if f"{status.value} (`{status.name_for_a_caller}`)" in paragraph
    ]

    assert "AskUserQuestion" in paragraph
    assert CommandLineOption.REQUESTED in paragraph
