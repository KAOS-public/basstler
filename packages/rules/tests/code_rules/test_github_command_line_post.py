"""
Tests for :mod:`basstler.code_rules.github_command_line_post`: reporting command lines
that post on GitHub through its command line instead of a templated post.
"""

from __future__ import annotations

from basstler.code_rules.checker import CheckerSuite
from basstler.code_rules.github_command_line_post import GitHubCommandLinePostChecker
from basstler_testing.constants.paths import GitHubCommandLinePostSnippet

from .marked_snippet import MarkedSnippet

# %% command lines


def test_a_command_line_that_posts_is_reported():
    """
    A comment, an issue and a review are reported, whatever names the executable.
    """
    snippet = MarkedSnippet(path=GitHubCommandLinePostSnippet.POSTING_COMMANDS)
    assert snippet.reported_lines(checker=GitHubCommandLinePostChecker()) == (
        snippet.marked_lines
    )


def test_a_command_line_that_posts_is_reported_in_any_form():
    """
    One string, and options between the words, run the same subcommand.
    """
    snippet = MarkedSnippet(
        path=GitHubCommandLinePostSnippet.POSTING_COMMANDS_IN_OTHER_FORMS
    )
    assert snippet.reported_lines(checker=GitHubCommandLinePostChecker()) == (
        snippet.marked_lines
    )


def test_a_command_line_split_over_strings_is_reported_once():
    """
    Its first part alone is such a command line too, but no command of its own.
    """
    snippet = MarkedSnippet(path=GitHubCommandLinePostSnippet.SPLIT_COMMAND)
    assert snippet.reported_lines(checker=GitHubCommandLinePostChecker()) == (
        snippet.marked_lines
    )


def test_a_command_line_that_only_reads_is_not_reported():
    """
    Reading issues and pull requests posts nothing, so it is not reported.
    """
    snippet = MarkedSnippet(path=GitHubCommandLinePostSnippet.READING_COMMANDS)
    assert snippet.reported_lines(checker=GitHubCommandLinePostChecker()) == (
        snippet.marked_lines
    )


# %% this repository


def test_no_code_in_the_repository_posts_through_the_command_line(repository_sources):
    """
    Every issue and comment the package posts is a write built from a post.
    """
    violations = CheckerSuite(checkers=(GitHubCommandLinePostChecker(),)).violations(
        paths=repository_sources
    )
    assert [violation.render() for violation in violations] == []
