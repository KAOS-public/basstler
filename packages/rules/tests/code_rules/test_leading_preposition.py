"""
Tests for :mod:`basstler.code_rules.leading_preposition`: the names it reports.
"""

from __future__ import annotations

from basstler.code_rules.leading_preposition import LeadingPrepositionChecker
from basstler_testing.constants.paths import MethodNameSnippet

from .marked_snippet import MarkedSnippet

# %% names beginning with a preposition


def test_every_function_and_method_beginning_with_a_preposition_is_reported():
    """
    Classmethods, methods, private methods and functions alike.
    """
    snippet = MarkedSnippet(path=MethodNameSnippet.PREPOSITIONAL_NAMES)

    assert sorted(snippet.reported_lines(checker=LeadingPrepositionChecker())) == (
        snippet.marked_lines
    )


def test_verb_phrases_alternative_constructors_and_conversions_are_not_reported():
    """
    ``from_`` and ``to_`` are allowed, a verb whose letters merely begin like a
    preposition is not one, and an override keeps the name its library chose.
    """
    snippet = MarkedSnippet(path=MethodNameSnippet.VERB_PHRASE_NAMES)

    assert snippet.reported_code(checker=LeadingPrepositionChecker()) == []
