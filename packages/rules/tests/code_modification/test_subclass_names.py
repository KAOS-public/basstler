"""
Tests for :mod:`basstler.code_modification.subclass_names`: the names a module binds to
the subclasses of a class.
"""

from __future__ import annotations

from pathlib import Path

import libcst
import pytest

from basstler import locations
from basstler.code_modification import subclass_names
from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_modification.subclass_names import (
    SubclassNameFinder,
    SubclassNames,
)
from basstler.code_modification.syntax import BodySyntax
from basstler.code_rules.posix_path_text import PosixPathTextChecker
from basstler.locations import PathEnumeration, WorkspaceLocation

from basstler_testing.constants.paths import (
    DatasetLocation,
    RepositoryLocation,
    RuleFixExample,
    RuleFixExampleFile,
)

# %% names


def subclass_names_of(finder: SubclassNameFinder, module: libcst.Module) -> set[str]:
    """
    :return: Each name *module* defines or imports that *finder* knows as a subclass.
    """
    statements = BodySyntax(body=module).statements
    known = SubclassNames(finder=finder, statements=statements)
    return {
        name
        for statement in statements
        for name in finder.bound_names(statement=statement)
        if name in known
    }


def test_the_subclasses_a_module_defines_are_those_python_sees_in_it():
    """
    Reading the source finds the classes importing the module gives.
    """
    module = EditablePythonSourceFile(path=Path(locations.__file__)).parse()

    assert subclass_names_of(
        SubclassNameFinder(base_class=PathEnumeration), module
    ) == {
        name
        for name, value in vars(locations).items()
        if isinstance(value, type)
        and issubclass(value, PathEnumeration)
        and value is not PathEnumeration
    }


def test_an_imported_subclass_is_known_by_the_name_it_is_imported_as():
    """
    The example imports ``ProjectLocation`` as ``Location``.
    """
    example = RuleFixExample.DIRECTORY / PosixPathTextChecker.__name__ / "joined-path"
    module = EditablePythonSourceFile(path=example / RuleFixExampleFile.BEFORE).parse()

    assert subclass_names_of(
        SubclassNameFinder(base_class=PathEnumeration), module
    ) == {"Location"}


# %% modules that are not installed


def test_a_subclass_of_a_package_that_is_not_installed_is_found_in_its_sources():
    """
    A module's classes are read where its sources are, whether or not Python can import
    it.
    """
    package = DatasetLocation.UNINSTALLED_PACKAGE.value
    module = EditablePythonSourceFile(path=package / "importer.py").parse()
    finder = SubclassNameFinder(
        base_class=PathEnumeration, source_directories=(package / "src",)
    )

    assert subclass_names_of(finder, module) == {"NotesLocation"}


def test_the_classes_of_every_distribution_are_found_whichever_are_installed():
    """
    The plan site's locations are read by name as they are by path, though the rules do
    not require the plan site.
    """
    locations_file = (
        RepositoryLocation.ROOT
        / WorkspaceLocation.PACKAGES
        / "hub"
        / WorkspaceLocation.PACKAGE_SOURCE
        / "plan_site"
        / "locations.py"
    )
    finder = SubclassNameFinder(base_class=PathEnumeration)

    module = EditablePythonSourceFile(path=locations_file).parse()

    names = subclass_names_of(finder, module)

    assert "SiteTemplate" in names
    assert {
        name
        for statement in finder.statements_of(
            dotted_name="basstler.plan_site.locations"
        )
        for name in finder.bound_names(statement=statement)
        if finder.module_binds_subclass(
            dotted_name="basstler.plan_site.locations", name=name
        )
    } == names


# %% long modules


def class_statement(name: str, *bases: str) -> libcst.ClassDef:
    """
    :return: An empty class of *name* deriving from *bases*.
    """
    return libcst.ClassDef(
        name=libcst.Name(name),
        bases=[libcst.Arg(value=libcst.Name(base)) for base in bases],
        body=libcst.SimpleStatementLine(body=[libcst.Pass()]),
    )


def redeclared_classes(depth: int) -> list[libcst.ClassDef]:
    """
    :return: One name declared *depth* times, each time deriving from itself.
    """
    return [class_statement("A0", "A0") for _ in range(depth)]


def classes_of_two_bases(depth: int) -> list[libcst.ClassDef]:
    """
    :return: *depth* pairs of classes, each deriving from both of the pair before.
    """
    return [
        class_statement(f"{letter}{level}", f"A{level - 1}", f"B{level - 1}")
        for level in range(1, depth + 1)
        for letter in "AB"
    ]


@pytest.mark.parametrize("classes", [redeclared_classes, classes_of_two_bases])
def test_each_base_of_a_module_is_read_at_most_twice(classes, monkeypatch):
    """
    The work of looking a name up grows with the module, not with the ways through its
    bases.
    """
    statements = classes(16)
    read_bases = []
    get_full_name = subclass_names.get_full_name_for_node

    def record_read(node: libcst.CSTNode) -> str | None:
        """
        Name *node* and remember it.
        """
        read_bases.append(node)
        return get_full_name(node)

    monkeypatch.setattr(subclass_names, "get_full_name_for_node", record_read)
    finder = SubclassNameFinder(base_class=PathEnumeration)
    assert read_bases == []

    known = statements[-2].name.value in SubclassNames(
        finder=finder, statements=statements
    )

    assert not known
    assert 0 < len(read_bases) <= 2 * sum(len(each.bases) for each in statements)


def test_a_subclass_at_the_end_of_a_long_chain_of_bases_is_found():
    """
    A chain longer than Python's recursion limit is followed to its root.
    """
    statements = [
        class_statement("C0", PathEnumeration.__name__),
        *(class_statement(f"C{level}", f"C{level - 1}") for level in range(1, 1200)),
    ]
    finder = SubclassNameFinder(base_class=PathEnumeration)

    assert statements[-1].name.value in SubclassNames(
        finder=finder, statements=statements
    )
