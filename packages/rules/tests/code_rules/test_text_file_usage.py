"""
Tests for :mod:`basstler.code_rules.text_file_usage`: reporting the text a path reads
and writes itself, which a text file reads and writes as UTF-8.
"""

from __future__ import annotations

from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_rules.fixes import SourceFixer
from basstler.code_rules.text_file_usage import TextFileChecker

from basstler_testing.constants.paths import TextFileUsageSnippet

# %% what is reported


def test_every_read_and_write_of_a_path_is_reported():
    """
    A path's text read and written as UTF-8 or in the locale encoding is reported.
    """
    violations = TextFileChecker().violations(path=TextFileUsageSnippet.PATH_TEXT_CALLS)
    assert [violation.first_line for violation in violations] == list(range(10, 14))


def test_the_text_of_what_may_be_no_path_is_reported_without_a_fix():
    """
    A text file can only read and write what is a path.
    """
    source_file = EditablePythonSourceFile(path=TextFileUsageSnippet.OTHER_OBJECTS)
    lines = source_file.read().splitlines()

    assert [
        lines[violation.first_line - 1]
        for violation in TextFileChecker().violations(path=source_file.path)
    ] == ["box.read_text()", 'box.write_text("→")']
    fixed = SourceFixer(checkers=(TextFileChecker(),)).fix_module(
        source_file=source_file
    )
    assert fixed.result.code == source_file.read()


def test_what_a_text_file_does_not_do_is_not_reported():
    """
    Another encoding, error handling, newline translation and bytes are left alone.
    """
    assert (
        list(TextFileChecker().violations(path=TextFileUsageSnippet.KEPT_CALLS)) == []
    )
