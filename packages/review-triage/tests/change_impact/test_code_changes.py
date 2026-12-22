"""
Tests for telling apart the changes a record of what tests ran can answer for.
"""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from basstler.change_impact.code_changes import (
    ChangedFile,
    CodeChange,
    CodeChangeKind,
)
from basstler.git.commit_range import FileVersions
from basstler.text_file import TextFile
from basstler_testing.constants.paths import DatasetLocation

MODULE = PurePosixPath("packages/sample/src/basstler/module.py")


@pytest.fixture
def before() -> str:
    return TextFile(DatasetLocation.CHANGE_IMPACT / "code-changes" / "before.py").read()


@pytest.fixture
def after() -> str:
    return TextFile(DatasetLocation.CHANGE_IMPACT / "code-changes" / "after.py").read()


# %% changes


def test_each_change_of_a_module_is_named_with_its_kind(before, after):
    changed = ChangedFile(FileVersions(MODULE, base_text=before, head_text=after))

    assert set(changed.changes()) == {
        CodeChange(MODULE, "body", CodeChangeKind.BODY),
        CodeChange(MODULE, "Fields.method", CodeChangeKind.BODY),
        CodeChange(MODULE, "signature", CodeChangeKind.SIGNATURE),
        CodeChange(MODULE, "removed", CodeChangeKind.REMOVED),
        CodeChange(MODULE, "Gone", CodeChangeKind.REMOVED),
        CodeChange(MODULE, "added", CodeChangeKind.NEW),
        CodeChange(MODULE, "Fields", CodeChangeKind.CLASS),
        CodeChange(MODULE, "Methods", CodeChangeKind.METHODS),
        CodeChange(MODULE, "", CodeChangeKind.MODULE),
    }


def test_a_moved_module_is_removed_from_where_it_was(before):
    moved = FileVersions(
        MODULE.with_name("moved.py"),
        previous_path=MODULE,
        base_text=before,
        head_text=before,
    )

    assert ChangedFile(moved).changes() == (
        CodeChange(MODULE, "", CodeChangeKind.REMOVED),
    )


def test_a_file_that_is_not_python_is_one_change():
    path = PurePosixPath("docs/page.md")

    assert ChangedFile(FileVersions(path, base_text="a", head_text="b")).changes() == (
        CodeChange(path, "", CodeChangeKind.FILE),
    )
