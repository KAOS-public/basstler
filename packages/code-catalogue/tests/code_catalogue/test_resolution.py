"""
Tests for what a name in a file refers to.
"""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from basstler.code_catalogue.definitions import ClassDefinition
from basstler.code_catalogue.module_paths import ImportRoots, ModulePath
from basstler.code_catalogue.reader import DefinitionReader
from basstler.code_catalogue.references import UnknownReason, UnknownReference
from basstler.locations import WorkspaceLocation
from basstler.text_file import TextFile

from basstler_testing.code_catalogue_sample import SampleFile
from basstler_testing.constants.paths import CodeCatalogueSample

from .samples import CatalogueLookup

# %% names a file does not decide


def test_each_way_a_name_is_left_open_has_its_own_reason():
    """
    A name bound twice, by a wildcard, a loop or a class body that hides a builtin, and
    a member nothing defines, are unknown rather than resolved to the likeliest one.
    """
    names = next(
        definition
        for definition in DefinitionReader.for_file_alone(
            TextFile(CodeCatalogueSample.BINDINGS).read(), PurePosixPath("bindings.py")
        ).definitions()
        if isinstance(definition, ClassDefinition) and definition.name == "Names"
    )
    reasons = {
        attribute.name: [
            reference.reason
            for reference in attribute.declared_type.references
            if isinstance(reference, UnknownReference)
        ]
        for attribute in names.attributes
    }
    assert reasons == {
        "twice_bound": [UnknownReason.SEVERAL_BINDINGS],
        "from_a_wildcard": [UnknownReason.WILDCARD_IMPORT],
        "a_loop_variable": [UnknownReason.VALUE_WITHOUT_RECORD],
        "an_attribute_of_a_value": [UnknownReason.ATTRIBUTE_OF_VALUE],
        "missing_member": [UnknownReason.MEMBER_NOT_FOUND],
        "computed": [UnknownReason.NOT_A_NAME],
        "hidden_builtin": [UnknownReason.SEVERAL_BINDINGS],
    }


# %% relative imports


@pytest.mark.parametrize(
    ("attribute", "referred_to", "file"),
    [
        ("first", "shapes.areas.Shape", SampleFile.AREAS),
        ("corner", "shapes.areas.Corner", SampleFile.AREAS),
        ("colour", "shapes.colours.Colour", SampleFile.COLOURS),
    ],
)
def test_a_relative_import_is_followed_from_the_importing_file(
    base: CatalogueLookup, attribute: str, referred_to: str, file: SampleFile
):
    """
    A member, a renamed member and a module imported with leading dots are each
    followed.
    """
    (reference,) = base.attribute(
        "shapes.drawing.Drawing", attribute
    ).declared_type.references
    assert (reference.definition, reference.file) == (referred_to, file.path)


# %% import roots


@pytest.mark.parametrize(
    ("file", "module_path"),
    [
        (
            "packages/core/src/tool/part/names.py",
            ModulePath("tool.part.names", PurePosixPath("packages/core/src")),
        ),
        ("helpers/names.py", ModulePath("names", PurePosixPath("helpers"))),
        (
            "helpers/data/project/src/tool/names.py",
            ModulePath("data.project.src.tool.names", PurePosixPath("helpers")),
        ),
        ("packages/core/tests/unit/test_names.py", ModulePath("unit.test_names", None)),
        ("setup.py", ModulePath("setup", None)),
    ],
)
def test_a_file_is_imported_from_the_root_a_project_file_declares(
    file: str, module_path: ModulePath
):
    """
    A project file under another's import root is data and declares none; a file under
    no root is known through its enclosing packages only.
    """
    workspace = CodeCatalogueSample.WORKSPACE.value
    project_files = {
        PurePosixPath(path.relative_to(workspace).as_posix()): TextFile(path).read()
        for path in workspace.rglob(WorkspaceLocation.METADATA.name)
    }
    roots = ImportRoots.from_project_files(
        [PurePosixPath("packages/core/tests/unit/__init__.py")], project_files
    )
    assert roots.module_path(PurePosixPath(file)) == module_path
