"""
Tests for telling a change to the rules' texts from a change to their code.
"""

from __future__ import annotations

import pytest

from basstler.rule_text_change import RuleModuleSource
from basstler.text_file import TextFile

from basstler_testing.constants.paths import RuleTextChangeFile


@pytest.mark.parametrize(
    ("head", "only_texts"),
    [
        (RuleTextChangeFile.BASE, True),
        (RuleTextChangeFile.REWORDED, True),
        (RuleTextChangeFile.ADDED_RULES, True),
        (RuleTextChangeFile.REMOVED_RULE, False),
        (RuleTextChangeFile.NEW_CHECKER, False),
        (RuleTextChangeFile.ADDED_CHECKED_RULE, False),
        (RuleTextChangeFile.CHANGED_CHECKER, False),
        (RuleTextChangeFile.NEW_IMPORT, False),
        (RuleTextChangeFile.CHANGED_PARENT, False),
        (RuleTextChangeFile.CHANGED_REFERENCE, False),
        (RuleTextChangeFile.ADDED_COMPUTED_SECTION, False),
        (RuleTextChangeFile.ADDED_METHOD, False),
        (RuleTextChangeFile.UNPARSABLE, False),
    ],
)
def test_only_new_words_and_rules_without_a_checker_are_a_change_of_texts(
    head: RuleTextChangeFile, only_texts: bool
):
    """
    Each version of the same rules beside whether only texts changed since the base.
    """
    base = RuleModuleSource(text=TextFile(path=RuleTextChangeFile.BASE.value).read())
    changed = RuleModuleSource(text=TextFile(path=head.value).read())

    assert changed.changes_only_texts_of(base=base) == only_texts


def test_a_base_that_does_not_parse_shows_nothing():
    """
    Without the base's syntax tree, no change can be shown to be one of texts.
    """
    base = RuleModuleSource(
        text=TextFile(path=RuleTextChangeFile.UNPARSABLE.value).read()
    )

    assert not base.changes_only_texts_of(base=base)
