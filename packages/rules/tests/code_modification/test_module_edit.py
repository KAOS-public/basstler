"""
Tests for :class:`basstler.code_modification.file_actions.ModuleEdit`: the bytes of a
module that a change of its code leaves alone.
"""

from __future__ import annotations

import codecs
from pathlib import Path

import pytest

from basstler.code_modification.actions import ImportInsertion
from basstler.code_modification.file_actions import ModuleEdit
from basstler.code_modification.source_tree import SourceTree
from basstler.text_file import TextFile

from basstler_testing.constants.paths import CodeModificationSnippet


@pytest.mark.parametrize(
    ("beginning", "end"),
    [
        pytest.param(codecs.BOM_UTF8, b"\n", id="byte order mark"),
        pytest.param(b"", b"\r", id="lone carriage return at the end"),
        pytest.param(b"", b"\n\r", id="lone carriage return after the last line"),
        pytest.param(b"", b"\r\n", id="Windows line break at the end"),
        pytest.param(b"", b"", id="no line break at the end"),
    ],
)
def test_an_edit_keeps_how_the_file_begins_and_ends_and_is_undone_exactly(
    beginning, end
):
    """
    Undoing the edit gives back every byte of the file it was made to.
    """
    path = Path("module.py")
    before, after = (
        beginning + snippet.read_bytes().removesuffix(b"\n") + end
        for snippet in (
            CodeModificationSnippet.IMPORTS,
            CodeModificationSnippet.IMPORTS_WITH_TEXT_FILE,
        )
    )
    tree = SourceTree(files={path: before})

    applied = ModuleEdit(path=path, action=ImportInsertion(imported=TextFile)).apply(
        target=tree
    )

    assert applied.result.files == {path: after}
    assert applied.inverse.apply(target=applied.result).result == tree
