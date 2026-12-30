"""
Tests for :mod:`basstler.code_modification.symbol_rename`: renaming a symbol in a module
wherever it is named, leaving text that only mentions it, and undoing it exactly.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import libcst
import pytest

from basstler.code_modification.actions import NodeReplacements
from basstler.code_modification.command_line import (
    CodeModificationExitCode,
    rename as rename_symbol,
)
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_modification.symbol_rename import SymbolRename
from basstler.text_file import TextFile

from basstler_testing.constants.paths import CodeModificationSnippet

# %% the module renamed


@pytest.fixture
def before() -> libcst.Module:
    """
    :return: The module naming the renamed class in every kind of place.
    """
    return EditablePythonSourceFile(
        path=CodeModificationSnippet.RENAMED_SYMBOL_BEFORE
    ).parse()


@pytest.fixture
def rename() -> SymbolRename:
    """
    :return: The rename of the class, leaving the text that mentions it.
    """
    return SymbolRename(old_name="Serializer", new_name="PythonSerializer")


@pytest.fixture
def rename_with_mentions(rename: SymbolRename) -> SymbolRename:
    """
    :return: The rename of the class and of the text that mentions it.
    """
    return replace(rename, include_mentions=True)


# %% renaming


def test_every_place_naming_the_symbol_is_renamed_and_nothing_else(
    before: libcst.Module, rename: SymbolRename
):
    """
    Imports, a base class, annotations, calls and an attribute are renamed, an import's
    alias kept; the docstring, the comment and the string, which only mention the name,
    are not.
    """
    applied = rename.apply(target=before)

    assert (
        applied.result.code
        == TextFile(path=CodeModificationSnippet.RENAMED_SYMBOL_AFTER).read()
    )


def test_mentions_in_docstrings_comments_and_strings_are_renamed_when_asked(
    before: libcst.Module, rename_with_mentions: SymbolRename
):
    """
    With mentions included the docstring, the comment and the string name the new symbol
    too.
    """
    applied = rename_with_mentions.apply(target=before)

    assert (
        applied.result.code
        == TextFile(
            path=CodeModificationSnippet.RENAMED_SYMBOL_AND_MENTIONS_AFTER
        ).read()
    )


def test_the_inverse_restores_the_module_exactly(
    before: libcst.Module, rename_with_mentions: SymbolRename
):
    """
    Applying the inverse of a rename gives back the source character for character.
    """
    applied = rename_with_mentions.apply(target=before)

    assert applied.inverse.apply(target=applied.result).result.code == before.code


def test_a_longer_name_containing_the_symbol_is_neither_named_nor_mentioned(
    rename_with_mentions: SymbolRename,
):
    """
    ``SerializerKind`` is a different name, in code and in text alike.
    """
    module = EditablePythonSourceFile(path=CodeModificationSnippet.LONGER_NAME).parse()

    assert rename_with_mentions.apply(target=module).result.code == module.code


def test_the_occurrences_are_the_places_the_name_is_a_name(
    before: libcst.Module, rename: SymbolRename
):
    """
    Each occurrence is where the module holds the name, in the order of the source.
    """
    lines = before.code.splitlines()

    occurrences = rename.occurrences(module=PositionedModule(module=before))

    assert [
        lines[occurrence.location.start.line - 1].strip() for occurrence in occurrences
    ] == [
        "from serialization import Serializer, SerializerKind",
        "from serialization import Serializer as Writer",
        "class Handler(Serializer):",
        "def build(self, kind: SerializerKind) -> Serializer:",
        "return serialization.Serializer.default()",
    ]


def test_a_module_without_the_symbol_needs_no_replacement(rename: SymbolRename):
    """
    There is nothing to rename, so nothing is to be undone either.
    """
    module = EditablePythonSourceFile(path=CodeModificationSnippet.TWO_CALLS).parse()

    assert rename.apply(target=module).inverse == NodeReplacements(replacements=())


# %% the command


@pytest.mark.parametrize(
    ("include_mentions", "expected"),
    [
        (False, CodeModificationSnippet.RENAMED_SYMBOL_AFTER),
        (True, CodeModificationSnippet.RENAMED_SYMBOL_AND_MENTIONS_AFTER),
    ],
)
def test_the_command_renames_each_file_and_reports_the_change(
    tmp_path: Path, rename: SymbolRename, include_mentions: bool, expected: Path
):
    """
    A file naming the symbol is rewritten, its mentions too when asked, and the exit
    status says something changed.
    """
    source = TextFile(path=tmp_path / "module.py")
    source.write(
        text=TextFile(path=CodeModificationSnippet.RENAMED_SYMBOL_BEFORE).read()
    )

    status = rename_symbol(
        rename.old_name,
        rename.new_name,
        (source.path,),
        include_mentions=include_mentions,
    )

    assert (status, source.read()) == (
        CodeModificationExitCode.CHANGES_MADE,
        TextFile(path=expected).read(),
    )


def test_the_command_leaves_a_file_without_the_symbol_alone(
    tmp_path: Path, rename: SymbolRename
):
    """
    Nothing is written for a file that does not name the symbol.
    """
    source = TextFile(path=tmp_path / "module.py")
    source.write(text=TextFile(path=CodeModificationSnippet.TWO_CALLS).read())
    written_at = source.path.stat().st_mtime_ns

    status = rename_symbol(rename.old_name, rename.new_name, (source.path,))

    assert (status, source.path.stat().st_mtime_ns) == (
        CodeModificationExitCode.SUCCESS,
        written_at,
    )
