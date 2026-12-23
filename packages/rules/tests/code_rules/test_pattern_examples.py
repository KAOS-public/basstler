"""
Tests for :mod:`basstler.code_rules.pattern_examples`: every code pattern shows what it
matches.
"""

from __future__ import annotations

from basstler.code_rules.checker import CheckerSuite
from basstler.code_rules.pattern_examples import PatternExampleChecker
from basstler_testing.constants.paths import PatternExampleSnippet

from .marked_snippet import MarkedSnippet

# %% the check


def test_a_pattern_without_an_example_is_reported():
    """
    A pattern showing an example is not, and neither is a class that is no pattern.
    """
    snippet = MarkedSnippet(path=PatternExampleSnippet.PATTERNS)
    assert (
        snippet.reported_lines(checker=PatternExampleChecker()) == snippet.marked_lines
    )


# %% this repository


def test_every_pattern_in_the_repository_shows_what_it_matches(repository_sources):
    """
    No pattern of the package, its scripts or its suite leaves its shape to be worked
    out from its matcher.
    """
    violations = CheckerSuite(checkers=(PatternExampleChecker(),)).violations(
        paths=repository_sources
    )
    assert [violation.render() for violation in violations] == []
