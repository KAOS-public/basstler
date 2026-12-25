"""
Tests for :mod:`basstler.text_file`: text read and written as UTF-8 whatever the locale
encoding.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.text_file import UTF_8, TextFile

from basstler_testing.constants.paths import TextFileSnippet

# %% reading and writing


def test_reading_decodes_the_file_as_utf_8():
    """
    Text no single-byte code page encodes reads back as it was written.
    """
    snippet = TextFileSnippet.NON_ASCII

    assert TextFile(path=snippet).read() == snippet.read_bytes().decode(UTF_8)


def test_writing_encodes_the_text_as_utf_8(tmp_path: Path):
    """
    The bytes written are the text's UTF-8 encoding.
    """
    text = TextFile(path=TextFileSnippet.NON_ASCII).read()
    written = tmp_path / TextFileSnippet.NON_ASCII._name_

    TextFile(path=written).write(text=text)

    assert written.read_bytes() == text.encode(UTF_8)


# %% newlines

CRLF_TEXT = "first\r\nsecond\nthird\r\n"
"""
Lines ended both ways, as a checkout with another newline setting leaves them.
"""

LF_TEXT = "first\nsecond\nthird\n"
"""
:data:`CRLF_TEXT` with every line ended by a line feed alone.
"""


def test_reading_ends_every_line_with_a_line_feed(tmp_path: Path):
    """
    The text read ends each line with ``\\n``, however the file's bytes end it.
    """
    stored = tmp_path / "stored.txt"
    stored.write_bytes(CRLF_TEXT.encode(UTF_8))

    assert TextFile(path=stored).read() == LF_TEXT


def test_writing_keeps_every_line_ending_as_given(tmp_path: Path):
    """
    The file gets the text's line endings, none translated.
    """
    written = tmp_path / "written.txt"

    TextFile(path=written).write(text=CRLF_TEXT)

    assert written.read_bytes() == CRLF_TEXT.encode(UTF_8)


# %% bytes that are no UTF-8

LATIN_1_BYTES = "un café\n".encode("latin-1")
"""
What an editor set to another encoding saves.
"""


def test_undecodable_bytes_are_written_back_as_they_were(tmp_path: Path):
    """
    A text that is only passed on is never refused for its encoding.
    """
    read, written = (
        TextFile(path=tmp_path / name, keeps_undecodable_bytes=True)
        for name in ("read.txt", "written.txt")
    )
    read.path.write_bytes(LATIN_1_BYTES)

    written.write(text=read.read())

    assert written.path.read_bytes() == LATIN_1_BYTES


def test_undecodable_bytes_are_refused_unless_they_are_to_be_kept(tmp_path: Path):
    """
    A text that is worked with is never half read.
    """
    stored = tmp_path / "stored.txt"
    stored.write_bytes(LATIN_1_BYTES)

    with pytest.raises(UnicodeDecodeError):
        TextFile(path=stored).read()
