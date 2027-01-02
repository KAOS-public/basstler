"""
Tests for :mod:`basstler.text_file`: text read and written as UTF-8 whatever the locale
encoding.
"""

from __future__ import annotations

import os
import stat
import sys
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


# %% writing whole


@pytest.fixture
def written_file(tmp_path: Path) -> TextFile:
    """
    :return: A file already holding a text.
    """
    file = TextFile(path=tmp_path / "list.json")
    file.write(text="before")
    return file


def test_a_whole_write_makes_the_file(tmp_path: Path):
    """
    As a plain write does, with nothing left beside it.
    """
    file = TextFile(path=tmp_path / "list.json")

    file.write_whole(text=CRLF_TEXT)

    assert file.path.read_bytes() == CRLF_TEXT.encode(UTF_8)
    assert list(tmp_path.iterdir()) == [file.path]


def test_a_write_cut_short_leaves_the_file_as_it_was(
    written_file: TextFile, monkeypatch: pytest.MonkeyPatch
):
    """
    The writer is interrupted halfway through its text.
    """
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
        written_file.write_whole(text="after it all")

    assert written_file.read() == "before"
    assert list(written_file.path.parent.iterdir()) == [written_file.path]


def test_a_whole_write_is_on_the_disk_before_it_takes_the_file_s_place(
    written_file: TextFile, monkeypatch: pytest.MonkeyPatch
):
    """
    So a computer that loses power right after it does not leave an empty file.
    """
    flushed = []
    flush = os.fsync

    def note_and_flush(descriptor: int) -> None:
        """
        :param descriptor: The open file to bring to the disk.
        """
        flushed.append((os.fstat(descriptor).st_size, written_file.read()))
        flush(descriptor)

    monkeypatch.setattr(os, "fsync", note_and_flush)
    written_file.write_whole(text="after it all")

    assert flushed == [(len("after it all"), "before")]


def test_two_writers_of_one_file_do_not_disturb_each_other(
    written_file: TextFile, monkeypatch: pytest.MonkeyPatch
):
    """
    Another process writes the same file while the first has not finished.
    """
    other_writer = get_context("spawn").Process(
        target=written_file.write_whole, kwargs={"text": "from the other"}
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
    written_file.write_whole(text="from the first")

    assert other_writer.exitcode == 0
    assert written_file.read() == "from the first"
    assert list(written_file.path.parent.iterdir()) == [written_file.path]


@pytest.mark.parametrize("mode", [0o600, 0o640, 0o755, 0o444])
@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows keeps no such permissions of a file"
)
def test_a_whole_write_keeps_the_file_s_permissions(mode: int, written_file: TextFile):
    """
    A private file stays private, and a script stays one that runs.
    """
    written_file.path.chmod(mode)

    written_file.write_whole(text="after")

    assert stat.S_IMODE(written_file.path.stat().st_mode) == mode
    assert written_file.read() == "after"


@pytest.mark.parametrize("exists", [True, False])
@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows keeps no such permissions of a file"
)
def test_a_whole_write_gives_the_file_the_permissions_asked_for(
    exists: bool, written_file: TextFile
):
    """
    Whether it makes the file or replaces one others may read.
    """
    written_file.path.chmod(0o644)
    if not exists:
        written_file.path.unlink()

    written_file.write_whole(text="after", permissions=0o600)

    assert stat.S_IMODE(written_file.path.stat().st_mode) == 0o600


def test_a_new_file_gets_the_permissions_of_a_plain_write(tmp_path: Path):
    """
    Nothing makes it more private or more public than any other file written.
    """
    plain = TextFile(path=tmp_path / "plain.txt")
    whole = TextFile(path=tmp_path / "whole.txt")

    plain.write(text="text")
    whole.write_whole(text="text")

    assert whole.path.stat().st_mode == plain.path.stat().st_mode


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows allows links only to some users"
)
def test_a_whole_write_through_a_link_writes_the_file_it_points_to(
    written_file: TextFile,
):
    """
    As a plain write does, so the link stays one.
    """
    link = TextFile(path=written_file.path.with_name("link.json"))
    os.symlink(written_file.path, link.path)

    link.write_whole(text="after")

    assert link.path.is_symlink()
    assert written_file.read() == "after"


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows allows links only to some users"
)
def test_a_whole_write_to_a_loop_of_links_fails_as_a_plain_write_does(tmp_path: Path):
    """
    No link of the loop becomes a file.
    """
    first = TextFile(path=tmp_path / "first.json")
    second = TextFile(path=tmp_path / "second.json")
    os.symlink(second.path, first.path)
    os.symlink(first.path, second.path)
    with pytest.raises(OSError) as plain_failure:
        first.write(text="text")

    with pytest.raises(OSError) as whole_failure:
        first.write_whole(text="text")

    assert whole_failure.value.errno == plain_failure.value.errno
    assert sorted(tmp_path.iterdir()) == [first.path, second.path]
    assert first.path.is_symlink()
    assert second.path.is_symlink()


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows limits the whole path before the name"
)
def test_a_whole_write_takes_the_longest_name_a_file_can_have(tmp_path: Path):
    """
    Nothing made beside the file has a name that grows with its own.
    """
    file = TextFile(path=tmp_path / f"{'a' * 251}.txt")

    file.write_whole(text="text")

    assert file.read() == "text"
    assert list(tmp_path.iterdir()) == [file.path]


@pytest.mark.skipif(
    sys.platform != "win32", reason="elsewhere an open file can be replaced"
)
def test_windows_refuses_to_replace_a_file_a_reader_holds_open(
    written_file: TextFile,
):
    """
    The write fails, and the file stays as it was with nothing left beside it.
    """
    with written_file.path.open(encoding=UTF_8):
        with pytest.raises(PermissionError):
            written_file.write_whole(text="after")

    assert written_file.read() == "before"
    assert list(written_file.path.parent.iterdir()) == [written_file.path]


@pytest.mark.skipif(
    sys.platform != "win32", reason="elsewhere its directory decides who replaces it"
)
def test_windows_refuses_to_replace_a_read_only_file(written_file: TextFile):
    """
    As it refuses a plain write of one.
    """
    written_file.path.chmod(stat.S_IREAD)

    with pytest.raises(PermissionError):
        written_file.write_whole(text="after")

    assert written_file.read() == "before"
    assert list(written_file.path.parent.iterdir()) == [written_file.path]
    written_file.path.chmod(stat.S_IWRITE)
