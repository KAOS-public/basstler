"""
Tests for :mod:`basstler.code_rules.restating_docstring`: finding docstrings that repeat
the name.
"""

from __future__ import annotations

from basstler.code_rules.restating_docstring import RestatingDocstringChecker

from basstler_testing.constants.paths import RestatingDocstringSnippet

from .marked_snippet import MarkedSnippet

# %% finding them


def test_every_docstring_repeating_its_name_and_type_is_reported():
    """
    Inflected forms and the owner's name count as words of the name.
    """
    snippet = MarkedSnippet(RestatingDocstringSnippet.RESTATING_DOCSTRINGS)
    assert (
        sorted(snippet.reported_lines(RestatingDocstringChecker()))
        == snippet.marked_lines
    )


def test_docstrings_adding_anything_are_not_reported():
    """
    A source, a unit or an exception is content.
    """
    snippet = MarkedSnippet(RestatingDocstringSnippet.INFORMATIVE_DOCSTRINGS)
    assert snippet.reported_lines(RestatingDocstringChecker()) == []


def test_a_finding_shows_the_source_text_it_is_about():
    """
    The reader sees the offending code without opening the file.
    """
    descriptions = [
        violation.description
        for violation in RestatingDocstringChecker().violations(
            RestatingDocstringSnippet.RESTATING_DOCSTRINGS
        )
    ]
    assert any(
        "`The login of the owner.`" in description for description in descriptions
    )
