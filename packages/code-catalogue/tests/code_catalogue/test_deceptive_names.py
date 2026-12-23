"""
Tests for names that seem to refer to one definition and may refer to another.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import pytest

from basstler.code_catalogue.definitions import ClassDefinition, DefinitionKind
from basstler.code_catalogue.reader import DefinitionReader
from basstler.code_catalogue.references import UnknownReason
from basstler.text_file import TextFile

from basstler_testing.code_catalogue_sample import SampleCommits
from basstler_testing.constants.paths import CodeCatalogueSample

from .samples import CatalogueLookup

# %% what each class derives from


@pytest.fixture(scope="module")
def deceptive(tmp_path_factory: pytest.TempPathFactory) -> CatalogueLookup:
    """
    :return: The catalogue of the files with deceptive names.
    """
    return CatalogueLookup(
        SampleCommits.catalogue_of(
            tmp_path_factory.mktemp("deceptive"), CodeCatalogueSample.DECEPTIVE_NAMES
        )
    )


def bases_in(catalogue: CatalogueLookup, module: str) -> dict[str, str]:
    """
    :param catalogue: A catalogue.
    :param module: The dotted path of one of its modules.
    :return: What the first base of each of its classes refers to, by the class's name.
    """
    return {
        one.name: one.bases[0].definition
        for one in catalogue.catalogue.definitions
        if isinstance(one, ClassDefinition) and one.module == module and one.bases
    }


def test_a_wildcard_import_may_replace_only_what_is_bound_above_it(
    deceptive: CatalogueLookup,
):
    """
    The wildcard brings one of the two names above it; what is below it stands.
    """
    assert bases_in(deceptive, "wildcard") == {
        "OfReplaced": UnknownReason.WILDCARD_IMPORT,
        "OfKept": "wildcard.Kept",
        "OfBelow": "wildcard.Below",
    }


def test_a_name_a_function_within_binds_again_is_unknown(deceptive: CatalogueLookup):
    """
    ``nonlocal`` lets a function replace a class of the function around it.
    """
    assert bases_in(deceptive, "rebound") == {
        "OfNonlocal": UnknownReason.SEVERAL_BINDINGS,
        "OfRebound": UnknownReason.SEVERAL_BINDINGS,
        "OfKept": "rebound.outer.<locals>.Kept",
    }


def test_a_definition_declared_global_has_the_name_python_gives_it(
    deceptive: CatalogueLookup,
):
    """
    Its qualified name starts at the module, as ``__qualname__`` does, while the
    function still holds it.
    """
    assert {
        one.qualified_name: one.owner
        for one in deceptive.catalogue.definitions
        if one.owner is not None
        and one.owner.startswith(("rebound.define", "rebound.b"))
        or one.name in {"Global", "Held"}
    } == {
        "rebound.Global": "rebound.define",
        "rebound.Global.Held": "rebound.Global",
        "rebound.build": "rebound.define",
        "rebound.build.<locals>.Local": "rebound.build",
    }


def test_a_private_name_in_a_class_and_a_module_attribute_are_unknown(
    deceptive: CatalogueLookup,
):
    """
    Python puts the class's name before a private name read within it, and every module
    has attributes a builtin has too.
    """
    assert bases_in(deceptive, "private") == {
        "OfHidden": "private.__Hidden",
        "OfPrivate": UnknownReason.PRIVATE_NAME,
        "OfPrivateInMethod": UnknownReason.PRIVATE_NAME,
        "OfHeld": UnknownReason.PRIVATE_NAME,
        "OfModuleAttribute": UnknownReason.VALUE_WITHOUT_RECORD,
    }


def test_a_module_the_standard_library_has_too_is_unknown(deceptive: CatalogueLookup):
    """
    Which is imported depends on the import path; a module beside a script counts only
    for the scripts beside it.
    """
    assert bases_in(deceptive, "standard") == {
        "OfQueue": UnknownReason.STANDARD_MODULE_TOO,
        "OfLogging": "logging.Handler",
    }
    assert bases_in(deceptive, "run") == {
        "OfLogging": UnknownReason.STANDARD_MODULE_TOO,
        "OfJSON": "json.JSONDecoder",
    }


# %% type parameters


def test_a_type_alias_holds_its_type_parameters():
    """
    They are recorded as those of a class or function are.
    """
    assert [
        (one.qualified_name, one.owner)
        for one in DefinitionReader.for_file_alone(
            TextFile(CodeCatalogueSample.GENERIC_ALIAS).read(),
            PurePosixPath("alias.py"),
        ).definitions()
        if one.kind is DefinitionKind.TYPE_PARAMETER
    ] == [("alias.Pair.First", "alias.Pair"), ("alias.Pair.Rest", "alias.Pair")]


# %% a package at the root


def test_a_package_at_the_root_of_the_commit_is_read(tmp_path: Path):
    """
    The search for the directory a module is imported from ends at the root.
    """
    catalogue = SampleCommits.catalogue_of(tmp_path, CodeCatalogueSample.ROOT_PACKAGE)
    assert [one.qualified_name for one in catalogue.definitions] == [
        "__init__",
        "shapes",
        "shapes.Shape",
    ]
