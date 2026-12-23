"""
Tests for cutting a change along its folders.
"""

from __future__ import annotations

from pathlib import PurePosixPath

from basstler.open_pull_requests.folder_cut import ChangePart, FolderCut


def parts_of(files: dict[str, int], *, longest_part: int) -> tuple[ChangePart, ...]:
    """
    :param files: The changed lines of each file.
    :param longest_part: How long a part may be.
    :return: The parts of the change.
    """
    return FolderCut(
        changed_lines={PurePosixPath(path): count for path, count in files.items()},
        longest_part=longest_part,
    ).parts


def part(*folders: str, line_count: int) -> ChangePart:
    """
    :param folders: Files and folders.
    :param line_count: Their changed lines.
    :return: The part they make.
    """
    return ChangePart(folders=tuple(map(PurePosixPath, folders)), line_count=line_count)


def test_a_short_change_stays_whole():
    """
    Nothing is cut that can be read at once.
    """
    assert parts_of({"docs/a": 4, "source/b": 6}, longest_part=10) == (
        part(".", line_count=10),
    )


def test_neighbours_are_joined_while_they_stay_short():
    """
    A folder is opened only when it is too long, and small neighbours stay together.
    """
    assert parts_of(
        {"docs/a": 3, "guide/b": 4, "source/c": 6, "source/d": 9}, longest_part=10
    ) == (
        part("docs", "guide", line_count=7),
        part("source/c", line_count=6),
        part("source/d", line_count=9),
    )


def test_a_long_file_is_a_part_of_its_own():
    """
    A file is never cut.
    """
    assert parts_of({"source/a": 30, "source/b": 2}, longest_part=10) == (
        part("source/a", line_count=30),
        part("source/b", line_count=2),
    )


def test_a_part_names_its_folder_once():
    """
    The folder all of a part is in is written before what of it belongs to the part.
    """
    assert (
        str(part("source/a", "source/b", line_count=1200))
        == "source: a, b (1,200 lines)"
    )


def test_parts_at_the_top_are_named_without_a_folder():
    """
    There is no folder around them to name.
    """
    assert str(part("docs", "source", line_count=9)) == "docs, source (9 lines)"
