"""
Tests for :mod:`basstler.code_modification.import_relocation`: importing a name from the
module it moved to, and undoing it exactly.
"""

from __future__ import annotations

from pathlib import Path

import libcst
import pytest

from basstler.code_modification.command_line import (
    CodeModificationExitCode,
    relocate_import,
)
from basstler.code_modification.exceptions import SharedImportError
from basstler.code_modification.import_relocation import ImportRelocation
from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.text_file import TextFile

from basstler_testing.constants.paths import CodeModificationSnippet

# %% the module changed


@pytest.fixture
def before() -> libcst.Module:
    """
    :return: The module importing the name twice from the module it moves out of.
    """
    return EditablePythonSourceFile(
        path=CodeModificationSnippet.RELOCATED_IMPORT_BEFORE
    ).parse()


@pytest.fixture
def relocation() -> ImportRelocation:
    """
    :return: The relocation of ``Mover`` from ``helpers`` to ``relocated``.
    """
    return ImportRelocation(name="Mover", old_module="helpers", new_module="relocated")


# %% relocating


def test_every_import_of_the_name_from_the_old_module_moves(
    before: libcst.Module, relocation: ImportRelocation
):
    """
    Both imports of the name, one aliased, come from the new module; the import of
    another name from the old module, and of the same name from another module, stay.
    """
    applied = relocation.apply(target=before)

    assert (
        applied.result.code
        == TextFile(path=CodeModificationSnippet.RELOCATED_IMPORT_AFTER).read()
    )


def test_the_inverse_restores_the_module_exactly(
    before: libcst.Module, relocation: ImportRelocation
):
    """
    Applying the inverse gives back the source character for character.
    """
    applied = relocation.apply(target=before)

    assert applied.inverse.apply(target=applied.result).result.code == before.code


def test_an_import_of_other_names_beside_the_moved_one_is_refused(
    relocation: ImportRelocation,
):
    """
    One statement cannot import from two modules, so the relocation refuses it instead
    of dropping the other names.
    """
    module = EditablePythonSourceFile(
        path=CodeModificationSnippet.SHARED_IMPORT
    ).parse()

    with pytest.raises(SharedImportError):
        relocation.apply(target=module)


# %% the command


@pytest.fixture
def importing_file(tmp_path: Path) -> TextFile:
    """
    :return: A file importing the name from the module it moves out of.
    """
    file = TextFile(path=tmp_path / "module.py")
    file.write(
        text=TextFile(path=CodeModificationSnippet.RELOCATED_IMPORT_BEFORE).read()
    )
    return file


def test_the_command_relocates_each_file_and_reports_the_change(
    importing_file: TextFile, relocation: ImportRelocation
):
    """
    A file importing the name from the old module is rewritten, and the exit status says
    something changed.
    """
    status = relocate_import(
        relocation.name,
        relocation.old_module,
        relocation.new_module,
        (importing_file.path,),
    )

    assert (status, importing_file.read()) == (
        CodeModificationExitCode.CHANGES_MADE,
        TextFile(path=CodeModificationSnippet.RELOCATED_IMPORT_AFTER).read(),
    )


def test_the_command_writes_no_file_when_it_refuses_one(
    importing_file: TextFile, relocation: ImportRelocation
):
    """
    A file that could be relocated stays as it is when a later one is refused.
    """
    with pytest.raises(SharedImportError):
        relocate_import(
            relocation.name,
            relocation.old_module,
            relocation.new_module,
            (importing_file.path, CodeModificationSnippet.SHARED_IMPORT),
        )

    assert (
        importing_file.read()
        == TextFile(path=CodeModificationSnippet.RELOCATED_IMPORT_BEFORE).read()
    )
