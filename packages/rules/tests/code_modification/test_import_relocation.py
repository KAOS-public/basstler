"""
Tests for :mod:`basstler.code_modification.import_relocation`: importing a name from the
module it moved to, and undoing it exactly.
"""

from __future__ import annotations

from pathlib import Path

import libcst
import pytest

from basstler.code_modification.exceptions import (
    ImportRelocationUnsupportedError,
    InvalidPythonNameError,
)
from basstler.code_modification.import_relocation import ImportRelocation
from basstler.python_module import PythonModule
from basstler.text_file import TextFile

from basstler_testing.constants.paths import CodeModificationSnippet

# %% the relocation

OLD_MODULE = PythonModule.from_dotted_name(dotted_name="helpers")
"""
The module the snippets import ``Mover`` from.
"""

NEW_MODULE = PythonModule.from_dotted_name(dotted_name="relocated")
"""
The module ``Mover`` moves to.
"""


@pytest.fixture
def relocation() -> ImportRelocation:
    """
    :return: The relocation of ``Mover`` from :data:`OLD_MODULE` to :data:`NEW_MODULE`.
    """
    return ImportRelocation(name="Mover", old_module=OLD_MODULE, new_module=NEW_MODULE)


def parsed(snippet: Path) -> libcst.Module:
    """
    :return: The module *snippet* holds.
    """
    return libcst.parse_module(snippet.read_bytes())


# %% relocating


def test_every_import_of_the_name_from_the_old_module_moves(relocation):
    """
    Both imports of the name, one aliased, come from the new module; the import of
    another name from the old module, and of the same name from another module, stay.
    """
    applied = relocation.apply(
        target=parsed(CodeModificationSnippet.RELOCATED_IMPORT_BEFORE)
    )

    assert applied.result.bytes == (
        CodeModificationSnippet.RELOCATED_IMPORT_AFTER.read_bytes()
    )


def test_the_inverse_restores_the_module_exactly(relocation):
    """
    Applying the inverse gives back the source character for character.
    """
    before = parsed(CodeModificationSnippet.RELOCATED_IMPORT_BEFORE)

    applied = relocation.apply(target=before)

    assert applied.inverse.apply(target=applied.result).result.code == before.code


# %% what is refused


@pytest.mark.parametrize(
    ("snippet", "statement"),
    [
        (
            CodeModificationSnippet.IMPORT_OF_SEVERAL_NAMES,
            "from helpers import Mover, Other",
        ),
        (CodeModificationSnippet.IMPORT_OF_EVERY_NAME, "from helpers import *"),
    ],
)
def test_an_import_of_other_names_beside_the_moved_one_is_refused(
    snippet, statement, relocation
):
    """
    One statement cannot import from two modules, so the relocation names the statement
    it cannot move instead of moving or dropping the other names.
    """
    with pytest.raises(ImportRelocationUnsupportedError) as raised:
        relocation.apply(target=parsed(snippet))

    lines = TextFile(path=snippet).read().splitlines()
    assert [lines[location.start.line - 1] for location in raised.value.locations] == [
        statement
    ]


@pytest.mark.parametrize("name", ["not-a-name", "class", "module.Name", "*", ""])
def test_a_relocation_of_what_is_no_identifier_is_refused(name):
    """
    Text that is no identifier cannot be imported from a module.
    """
    with pytest.raises(InvalidPythonNameError):
        ImportRelocation(name=name, old_module=OLD_MODULE, new_module=NEW_MODULE)


@pytest.mark.parametrize(
    "module_name", ["not-a-module", "package.class", ".helpers", ""]
)
def test_a_relocation_between_what_are_no_modules_is_refused(module_name):
    """
    Text that is no absolute dotted name of a module cannot be imported from.
    """
    module = PythonModule.from_dotted_name(dotted_name=module_name)

    with pytest.raises(InvalidPythonNameError):
        ImportRelocation(name="Mover", old_module=OLD_MODULE, new_module=module)
    with pytest.raises(InvalidPythonNameError):
        ImportRelocation(name="Mover", old_module=module, new_module=NEW_MODULE)
