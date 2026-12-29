"""
Tests for :mod:`basstler.code_modification.subclass_names`: the names a module binds to
the subclasses of a class.
"""

from __future__ import annotations

from pathlib import Path

from basstler import locations
from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_modification.subclass_names import SubclassNameFinder
from basstler.code_rules.posix_path_text import PosixPathTextChecker
from basstler.locations import PathEnumeration, WorkspaceLocation

from basstler_testing.constants.paths import (
    DatasetLocation,
    RepositoryLocation,
    RuleFixExample,
    RuleFixExampleFile,
)

# %% names


def test_the_subclasses_a_module_defines_are_those_python_sees_in_it():
    """
    Reading the source finds the classes importing the module gives.
    """
    module = EditablePythonSourceFile(path=Path(locations.__file__)).parse()

    assert SubclassNameFinder(base_class=PathEnumeration).names_in(module=module) == {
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

    assert SubclassNameFinder(base_class=PathEnumeration).names_in(module=module) == {
        "Location"
    }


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

    assert finder.names_in(module=module) == {"NotesLocation"}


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

    names = finder.names_in(
        module=EditablePythonSourceFile(path=locations_file).parse()
    )

    assert "SiteTemplate" in names
    assert finder.names_in_module(dotted_name="basstler.plan_site.locations") == names
