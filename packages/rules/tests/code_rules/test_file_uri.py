"""
Tests for :mod:`basstler.code_rules.file_uri`: reporting file URLs built by putting a
path after ``file://``.
"""

from __future__ import annotations

from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_rules.checker import CheckerSuite
from basstler.code_rules.file_uri import FileUriChecker
from basstler.code_rules.fixes import SourceFixer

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


def test_a_path_put_after_the_file_scheme_in_another_way_is_reported():
    """
    How the string is put together makes no difference to the URL it gives.
    """
    snippet = MarkedSnippet(path=FileUriSnippet.BUILT_IN_OTHER_WAYS)
    assert snippet.reported_code(checker=FileUriChecker()) == [
        'added = "file://" + str(repository)',
        'page_added = "file://" + repository.as_posix() + "/page.html"',
        'with_root = f"file:///{repository}"',
    ]


def test_what_may_be_no_absolute_path_is_reported_without_a_fix():
    """
    Text has no :meth:`pathlib.PurePath.as_uri`, and that of a relative path raises, so
    the fix leaves the string as it is.
    """
    snippet = MarkedSnippet(path=FileUriSnippet.NO_CERTAIN_PATH)
    source_file = EditablePythonSourceFile(path=snippet.path)

    assert snippet.reported_lines(checker=FileUriChecker()) == snippet.marked_lines
    fixed = SourceFixer(checkers=(FileUriChecker(),)).fix_module(
        source_file=source_file
    )
    assert fixed.result.code == source_file.read()


def test_a_path_not_shown_to_be_absolute_is_reported_without_a_fix():
    """
    An argument, a joined path and an attribute may hold a relative path or text, so the
    string is left as it is.
    """
    snippet = MarkedSnippet(path=FileUriSnippet.UNPROVED_PATHS)
    source_file = EditablePythonSourceFile(path=snippet.path)

    assert snippet.reported_code(checker=FileUriChecker()) == [
        'subprocess.run(["git", "clone", f"file://{remote}", "clone"], check=True)',
        'return f"file://{root / page}"',
        'return f"file://{self.path}"',
    ]
    fixed = SourceFixer(checkers=(FileUriChecker(),)).fix_module(
        source_file=source_file
    )
    assert fixed.result.code == source_file.read()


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
