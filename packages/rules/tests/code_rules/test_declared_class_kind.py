"""
Tests for :mod:`basstler.code_rules.declared_class_kind`: the classes it reports.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from basstler.code_rules.declared_class_kind import DeclaredClassKindChecker
from basstler.locations import WorkspaceLocation

from basstler_testing.constants.paths import DeclaredClassKindSnippet

from .marked_snippet import MarkedSnippet

# %% classes of no declared kind


def test_classes_that_are_no_dataclass_interface_or_mixin_are_reported():
    """
    Each class declares its own kind, so subclassing a dataclass, an interface or a
    mixin is not enough; a class with a base the project does not control, such as an
    enum or a metaclass, one its base makes a dataclass and one an enum mixes in are
    left out.
    """
    snippet = MarkedSnippet(path=DeclaredClassKindSnippet.CLASSES)

    assert snippet.reported_code(checker=DeclaredClassKindChecker()) == [
        "class Registered(metaclass=Registering):  # violation",
        "class MakesDataclasses:  # violation",
        "class Plain:  # violation",
        "class Abstract(ABC):  # violation",
        "class SubclassOfDataclass(Decorated):  # violation",
        "class ImplementsInterface(Readable):  # violation",
        "class InheritsMixin(  # violation\n    Loud,",
        "class Box[Content]:  # violation",
        "class Outer:  # violation",
        "class Inner:  # violation",
        "class Local:  # violation",
    ]


def test_in_an_unimportable_module_only_a_class_without_bases_is_reported():
    """
    A class with bases might have one the project does not control.
    """
    snippet = MarkedSnippet(path=DeclaredClassKindSnippet.UNIMPORTABLE)

    assert snippet.reported_code(checker=DeclaredClassKindChecker()) == [
        "class WithoutBases:  # violation"
    ]


# %% test suites


def test_a_class_of_a_test_suite_is_not_reported(tmp_path: Path):
    """
    The classes reported elsewhere are left alone in a directory of tests.
    """
    tests = tmp_path / WorkspaceLocation.TESTS
    tests.mkdir()
    module = Path(shutil.copy(DeclaredClassKindSnippet.CLASSES, tests))

    assert list(DeclaredClassKindChecker().violations(path=module)) == []
