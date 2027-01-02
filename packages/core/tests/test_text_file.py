"""
Tests for :mod:`basstler.text_file`: text read and written as UTF-8 whatever the locale
encoding.
"""

from __future__ import annotations

import os
from multiprocessing import get_context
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


# %% a write cut short


def test_a_write_cut_short_leaves_the_file_as_it_was(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    A reader never finds half a file, whatever stopped the writer.
    """
    file = TextFile(path=tmp_path / "list.json")
    file.write_whole(text="before")
    write_bytes = Path.write_bytes

    def write_half(self: Path, data: bytes) -> None:
        """
        :param self: A file.
        :param data: What to write to it, of which only half is.
        """
        write_bytes(self, data[: len(data) // 2])
        raise KeyboardInterrupt

    monkeypatch.setattr(Path, "write_bytes", write_half)
    with pytest.raises(KeyboardInterrupt):
        file.write_whole(text="after it all")

    assert file.read() == "before"


def test_a_file_a_write_left_unfinished_is_told_from_the_others(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    The write stops before its file takes the place of the earlier one.
    """
    file = TextFile(path=tmp_path / "list.json")
    file.write_whole(text="before")
    monkeypatch.setattr(os, "replace", lambda *_: None)
    file.write_whole(text="after")

    [unfinished] = (path for path in tmp_path.iterdir() if path != file.path)
    assert TextFile(path=unfinished).is_unfinished
    assert not file.is_unfinished


def test_two_writers_of_one_file_do_not_disturb_each_other(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Another process writes the same file while the first has not finished.
    """
    file = TextFile(path=tmp_path / "list.json")
    other_writer = get_context("spawn").Process(
        target=file.write_whole, kwargs={"text": "from the other"}
    )
    write_bytes = Path.write_bytes

    def write_and_wait(self: Path, data: bytes) -> None:
        """
        :param self: A file.
        :param data: What to write to it, before the other writer writes all of its own.
        """
        write_bytes(self, data)
        other_writer.start()
        other_writer.join()

    monkeypatch.setattr(Path, "write_bytes", write_and_wait)
    file.write_whole(text="from the first")

    assert other_writer.exitcode == 0
    assert file.read() == "from the first"
    assert list(tmp_path.iterdir()) == [file.path]
