"""
Tests for :mod:`basstler.code_rules.file_uri`: reporting file URLs built by putting a
path after ``file://``.
"""

from __future__ import annotations

from basstler.code_rules.checker import CheckerSuite
from basstler.code_rules.file_uri import FileUriChecker

from basstler_testing.constants.paths import FileUriSnippet

from .marked_snippet import MarkedSnippet

# %% file URLs


def test_a_path_put_after_the_file_scheme_is_reported():
    """
    Each formatted string that is ``file://`` followed by one path is reported.
    """
    snippet = MarkedSnippet(path=FileUriSnippet.PATH_AFTER_SCHEME)
    assert snippet.reported_code(checker=FileUriChecker()) == [
        'url = f"file://{repository}"',
        'nested_url = str(f"file://{repository.parent}")',
    ]


def test_other_urls_are_not_reported():
    """
    URLs that are anything but ``file://`` and one unconverted path are left alone.
    """
    assert list(FileUriChecker().violations(path=FileUriSnippet.OTHER_URLS)) == []


# %% this repository


def test_no_code_in_the_repository_puts_a_path_after_the_file_scheme(
    repository_sources,
):
    """
    Every file URL the package, its scripts and its suite build comes from
    :meth:`pathlib.PurePath.as_uri`, which Windows paths need.
    """
    violations = CheckerSuite(checkers=(FileUriChecker(),)).violations(
        paths=repository_sources
    )
    assert [violation.render() for violation in violations] == []
