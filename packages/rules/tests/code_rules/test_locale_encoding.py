"""
Tests for :mod:`basstler.code_rules.locale_encoding`: reporting text read or written in
the locale encoding, which on Windows cannot encode most of Unicode.
"""

from __future__ import annotations

from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_rules.checker import CheckerSuite
from basstler.code_rules.fixes import SourceFixer
from basstler.code_rules.locale_encoding import LocaleEncodingChecker
from basstler_testing.constants.paths import LocaleEncodingSnippet

from .marked_snippet import MarkedSnippet

# %% text


def test_every_kind_of_text_in_the_locale_encoding_is_reported():
    """
    File reads, writes and text-mode opens, and :mod:`subprocess` calls decoding their
    output, are each reported.
    """
    snippet = MarkedSnippet(path=LocaleEncodingSnippet.LOCALE_TEXT)
    assert (
        snippet.reported_lines(checker=LocaleEncodingChecker()) == snippet.marked_lines
    )


def test_text_in_another_encoding_than_utf_8_is_reported():
    """
    An encoding named, the locale's named or given as :data:`None`, and output decoded
    because of another argument than ``text`` are each reported.
    """
    snippet = MarkedSnippet(path=LocaleEncodingSnippet.OTHER_ENCODINGS)
    assert (
        snippet.reported_lines(checker=LocaleEncodingChecker()) == snippet.marked_lines
    )


def test_text_in_an_encoding_only_its_writer_knows_is_reported_without_a_fix():
    """
    Read as UTF-8, a file in the encoding named gives other text or none, and an
    encoding added to arguments that hold one already fails.
    """
    snippet = MarkedSnippet(path=LocaleEncodingSnippet.UNKNOWN_ENCODING)
    source_file = EditablePythonSourceFile(path=snippet.path)

    assert (
        snippet.reported_lines(checker=LocaleEncodingChecker()) == snippet.marked_lines
    )
    fixed = SourceFixer(checkers=(LocaleEncodingChecker(),)).fix_module(
        source_file=source_file
    )
    assert fixed.result.code == source_file.read()


def test_a_subprocess_imported_under_another_name_is_resolved():
    """
    A call is a :mod:`subprocess` call by what it imports, not by how it is spelled.
    """
    snippet = MarkedSnippet(path=LocaleEncodingSnippet.IMPORTED_SUBPROCESS)
    assert (
        snippet.reported_lines(checker=LocaleEncodingChecker()) == snippet.marked_lines
    )


def test_text_as_utf_8_and_bytes_are_not_reported():
    """
    Calls naming their encoding, and calls handling bytes, are left alone.
    """
    snippet = MarkedSnippet(path=LocaleEncodingSnippet.UTF_8_TEXT)
    assert (
        snippet.reported_lines(checker=LocaleEncodingChecker()) == snippet.marked_lines
    )


def test_an_encoding_passed_by_position_is_not_reported():
    """
    A call passing its encoding by position names one, so it is not given another.
    """
    assert (
        list(
            LocaleEncodingChecker().violations(
                path=LocaleEncodingSnippet.POSITIONAL_ENCODING
            )
        )
        == []
    )


def test_a_compressed_file_is_text_only_where_its_mode_says_so():
    """
    It is opened for bytes by default, and its encoding is the fourth argument.
    """
    snippet = MarkedSnippet(path=LocaleEncodingSnippet.COMPRESSED_FILES)
    assert (
        snippet.reported_lines(checker=LocaleEncodingChecker()) == snippet.marked_lines
    )


def test_a_file_compressed_with_lzma_is_text_only_where_its_mode_says_so():
    """
    It is opened as the other compressed files are.
    """
    snippet = MarkedSnippet(path=LocaleEncodingSnippet.LZMA_FILES)
    assert (
        snippet.reported_lines(checker=LocaleEncodingChecker()) == snippet.marked_lines
    )


def test_a_function_whose_name_is_bound_again_around_its_call_is_resolved():
    """
    A class binding the name of a function calls the function until then.
    """
    snippet = MarkedSnippet(path=LocaleEncodingSnippet.REBOUND_FUNCTIONS)
    assert (
        snippet.reported_lines(checker=LocaleEncodingChecker()) == snippet.marked_lines
    )


# %% calls that are not of open


def test_a_call_that_is_not_of_open_opens_no_file():
    """
    Only a call of :data:`TextFunction.OPEN` opens a file, whatever it is given.
    """
    assert (
        list(LocaleEncodingChecker().violations(path=LocaleEncodingSnippet.OTHER_CALLS))
        == []
    )


def test_the_fix_leaves_a_call_that_is_not_of_open_as_it_is():
    """
    Another object's own ``open`` takes no encoding, so given one it would fail.
    """
    source_file = EditablePythonSourceFile(path=LocaleEncodingSnippet.OTHER_CALLS)
    fixed = SourceFixer(checkers=(LocaleEncodingChecker(),)).fix_module(
        source_file=source_file
    )
    assert fixed.result.code == source_file.read()


def test_a_function_that_may_take_no_encoding_is_reported_without_a_fix():
    """
    Another object's method named as a path's fails once given an encoding, and so does
    a file opened for bytes in a mode the code computes.
    """
    snippet = MarkedSnippet(path=LocaleEncodingSnippet.UNCERTAIN_FUNCTIONS)
    source_file = EditablePythonSourceFile(path=snippet.path)

    assert (
        snippet.reported_lines(checker=LocaleEncodingChecker()) == snippet.marked_lines
    )
    fixed = SourceFixer(checkers=(LocaleEncodingChecker(),)).fix_module(
        source_file=source_file
    )
    assert fixed.result.code == source_file.read()


# %% this repository


def test_no_code_in_the_repository_reads_or_writes_text_in_the_locale_encoding(
    repository_sources,
):
    """
    Every text the package, its scripts and its suite read or write is UTF-8, so the
    suite passes on Windows too.
    """
    violations = CheckerSuite(checkers=(LocaleEncodingChecker(),)).violations(
        paths=repository_sources
    )
    assert [violation.render() for violation in violations] == []
