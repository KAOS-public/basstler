"""
Tests for :mod:`basstler.code_rules.mechanism_word_name`: finding names that say how or
when.
"""

from __future__ import annotations

from basstler.code_rules.mechanism_word_name import MechanismWordNameChecker

from basstler_testing.constants.paths import MechanismWordNameSnippet

from .marked_snippet import MarkedSnippet

# %% finding them


def test_every_name_with_a_mechanism_word_is_reported():
    """
    A class, a field, a method and a parameter are each reported.
    """
    snippet = MarkedSnippet(MechanismWordNameSnippet.MECHANISM_NAMES)
    assert (
        sorted(snippet.reported_lines(MechanismWordNameChecker()))
        == snippet.marked_lines
    )


def test_names_of_things_and_names_a_base_may_have_chosen_are_not_reported():
    """
    Names of tests, of decorators' inner functions and after a type are left alone.
    """
    snippet = MarkedSnippet(MechanismWordNameSnippet.NAMES_OF_THINGS)
    assert snippet.reported_lines(MechanismWordNameChecker()) == []


def test_a_finding_shows_the_source_text_it_is_about():
    """
    The reader sees the offending code without opening the file.
    """
    descriptions = [
        violation.description
        for violation in MechanismWordNameChecker().violations(
            MechanismWordNameSnippet.MECHANISM_NAMES
        )
    ]
    assert any("`paged_orders`" in description for description in descriptions)
