"""
Tests for :mod:`basstler.code_rules.method_ignores_self`: finding methods that use
nothing of their instance.
"""

from __future__ import annotations

from basstler.code_rules.method_ignores_self import MethodIgnoresSelfChecker

from basstler_testing.constants.paths import MethodIgnoresSelfSnippet

from .marked_snippet import MarkedSnippet

# %% finding them


def test_every_method_never_mentioning_its_instance_is_reported():
    """
    A method reading only its parameters, and one reading only the module, are reported.
    """
    snippet = MarkedSnippet(MethodIgnoresSelfSnippet.METHODS_IGNORING_SELF)
    assert (
        sorted(snippet.reported_lines(MethodIgnoresSelfChecker()))
        == snippet.marked_lines
    )


def test_methods_using_or_required_on_their_instance_are_not_reported():
    """
    Overrides, hooks, samples and what Python or pytest calls are left alone.
    """
    snippet = MarkedSnippet(MethodIgnoresSelfSnippet.METHODS_NEEDING_SELF)
    assert snippet.reported_lines(MethodIgnoresSelfChecker()) == []


def test_a_finding_shows_the_source_text_it_is_about():
    """
    The reader sees the offending code without opening the file.
    """
    descriptions = [
        violation.description
        for violation in MethodIgnoresSelfChecker().violations(
            MethodIgnoresSelfSnippet.METHODS_IGNORING_SELF
        )
    ]
    assert any("`order: Order`" in description for description in descriptions)
