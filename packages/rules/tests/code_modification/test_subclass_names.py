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
from basstler.locations import PathEnumeration

from basstler_testing.constants.paths import RuleFixExample, RuleFixExampleFile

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
