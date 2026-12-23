"""
Tests for what the fixers write, and what they leave as it is.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.cross_file_rules.edits import FixPlan
from basstler.cross_file_rules.keyword_fix import KeywordArgumentFixer
from basstler.cross_file_rules.mixin_fix import FieldMixinFixer, MixinRefusal
from basstler.cross_file_rules.repository_code import RepositoryCode
from basstler.text_file import TextFile

from basstler_testing.code_catalogue_sample import SampleCommits
from basstler_testing.constants.paths import CrossFileRulesSample


def written_files(plan: FixPlan, checkout: Path) -> dict[str, str]:
    """
    :param plan: What a fixer changes.
    :param checkout: The checkout it is written to.
    :return: The text of each changed file afterwards.
    """
    return {
        file.as_posix(): TextFile(checkout / file).read().rstrip("\n")
        for file in plan.write(checkout)
    }


@pytest.mark.parametrize(
    ("fixer", "expected"),
    [
        (KeywordArgumentFixer(), CrossFileRulesSample.NAMED_ARGUMENTS),
        (FieldMixinFixer(), CrossFileRulesSample.SHARED_FIELD),
    ],
)
def test_a_fixer_writes_exactly_the_expected_files(
    fixer: KeywordArgumentFixer | FieldMixinFixer,
    expected: Path,
    garden: RepositoryCode,
    checkout: Path,
):
    written = written_files(fixer.plan(garden), checkout)
    assert written == SampleCommits.snippets_in(expected)


def test_a_class_whose_change_could_do_harm_is_left_with_the_reason(
    garden: RepositoryCode,
):
    refusals = FieldMixinFixer().plan(garden).refusals
    assert [(one.place.name, one.reason) for one in refusals] == [
        ("garden.plants.Bean.bed", MixinRefusal.POSITIONAL_CONSTRUCTION),
        ("garden.work.Hoeing.bed", MixinRefusal.NOT_AT_TOP_LEVEL),
    ]
