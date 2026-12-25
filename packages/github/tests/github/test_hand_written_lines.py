"""
Tests for basstler.github.hand_written_lines: which lines of a change somebody wrote.
"""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from basstler.github.hand_written_lines import HandWrittenLines
from basstler.github.rest_models import RestPullRequestFile


def changed(path: str, *, patch: str | None) -> RestPullRequestFile:
    """
    :param path: A file.
    :param patch: Its changed lines, ``None`` when they are not shown.
    :return: It with nine changed lines.
    """
    return RestPullRequestFile(path=PurePosixPath(path), changes=9, patch=patch)


@pytest.mark.parametrize(
    ("path", "is_written"),
    [
        ("src/door.py", True),
        ("docs/data.md", True),
        ("uv.lock", False),
        ("tests/dataset/door.py", False),
        ("src/door_generated.py", False),
        ("figures/Door.PNG", False),
        ("web/door.min.js", False),
    ],
)
def test_a_file_is_written_by_hand_unless_its_name_says_otherwise(
    path: str, is_written: bool
):
    """
    A directory of data counts by its whole name alone.
    """
    assert HandWrittenLines.is_written_by_hand(file=changed(path, patch="")) is (
        is_written
    )


def test_a_line_that_only_moved_and_an_empty_one_count_for_nothing():
    """
    One line is moved to another file and indented, one is changed.
    """
    files = (
        changed("a.py", patch="@@ -1,2 +1,1 @@\n-open()\n-shut(1)\n+shut(2)"),
        changed("b.py", patch="@@ -0,0 +1,2 @@\n+    open()\n+\n unchanged"),
    )

    assert HandWrittenLines(files=files).count == 2


def test_a_file_whose_lines_are_not_shown_counts_whole():
    """
    GitHub leaves out the lines of a very large change.
    """
    files = (changed("a.py", patch=None), changed("door.png", patch=None))

    assert HandWrittenLines(files=files).count == 9
