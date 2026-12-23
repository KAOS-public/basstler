"""
Tests for what a name in a file refers to.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import pytest

from basstler.code_catalogue.catalogue import CommitCatalogueReader
from basstler.code_catalogue.definitions import ClassDefinition
from basstler.code_catalogue.module_paths import ImportRoots, ModulePath
from basstler.code_catalogue.reader import DefinitionReader
from basstler.code_catalogue.references import (
    DerivedReference,
    UnknownReason,
    UnknownReference,
)
from basstler.locations import WorkspaceLocation
from basstler.text_file import TextFile

from basstler_testing.code_catalogue_sample import SampleCommits, SampleFile
from basstler_testing.constants.paths import CodeCatalogueSample
from basstler_testing.symbolic_link import SymbolicLink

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


def test_a_name_bound_more_than_once_or_later_is_never_the_likeliest_definition():
    """
    A class is no base of itself: a base read before its name is bound in the file is
    the builtin of that name, and of two definitions neither is chosen.

    An annotation read before a class hides a builtin may mean either, a quoted one the
    class only.
    """
    definitions = DefinitionReader.for_file_alone(
        TextFile(CodeCatalogueSample.REPEATED_NAMES).read(), PurePosixPath("module.py")
    ).definitions()
    classes = [one for one in definitions if isinstance(one, ClassDefinition)]
    several = UnknownReason.SEVERAL_BINDINGS
    assert {one.name: one.bases[0].definition for one in classes if one.bases} == {
        "Again": several,
        "str": "builtins.str",
        "Early": UnknownReason.NAME_NOT_BOUND,
        "TimeoutError": "builtins.Exception",
        "InsideIf": several,
        "OfRepeated": several,
        "OfAlias": several,
        "OfDeclaredOnce": "module.Once",
        "OfLoopVariable": several,
        "Local": UnknownReason.NAME_NOT_BOUND,
        "OfLater": "module.Written",
    }
    annotated = next(one for one in classes if one.name == "Annotated")
    assert {
        attribute.name: attribute.declared_type.references[0].definition
        for attribute in annotated.attributes
    } == {
        "before": several,
        "quoted": "module.TimeoutError",
        "itself": "module.Annotated",
        "after": "module.str",
        "conditional": several,
    }
    assert [
        decorator.definition
        for one in classes
        if one.name == "Decorated"
        for decorator in one.decorators
    ] == ["module.decorated"]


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
        ("packages/core/src/conftest.py", ModulePath("conftest", None)),
        ("listed/listed/names.py", ModulePath("listed.names", PurePosixPath("listed"))),
        ("listed/listed/part/names.py", ModulePath("names", None)),
        (
            "flit-module/src/flitted/names.py",
            ModulePath("flitted.names", PurePosixPath("flit-module/src")),
        ),
        ("flit-module/tests/names.py", ModulePath("names", None)),
        (
            "flit-project/flit_named/part/names.py",
            ModulePath("flit_named.part.names", PurePosixPath("flit-project")),
        ),
        (
            "mapped/src/tool/names.py",
            ModulePath("tool.names", PurePosixPath("mapped/src")),
        ),
        ("empty/src/tool/names.py", ModulePath("names", None)),
    ],
)
def test_a_file_is_imported_from_the_root_a_project_file_declares(
    file: str, module_path: ModulePath
):
    """
    A project file under another's import root is data and declares none; a file under
    no root, or in no package the root ships, is known through its enclosing packages
    only.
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


def test_a_namespace_package_of_several_distributions_is_one_package(tmp_path: Path):
    """
    A module's path starts at the root its own distribution declares, so an import from
    another distribution's part of the package is followed there.
    """
    git = SampleCommits.empty_repository(tmp_path)
    commit = git.commit_files(
        None, SampleCommits.files_in(CodeCatalogueSample.SHARED_NAMESPACE), "Both"
    )
    row = CatalogueLookup(
        CommitCatalogueReader.at_revision(git, commit).catalogue()
    ).one("figures.rows.shape_row.ShapeRow")
    assert row.references == (
        DerivedReference(
            "Shape",
            "Shape",
            "figures.areas.Shape",
            PurePosixPath("core/src/figures/areas.py"),
        ),
    )


def test_a_path_that_may_reach_a_file_of_the_commit_is_never_taken_for_outside_it(
    tmp_path: Path,
):
    """
    A module is found by the path from every import root declared; one reached from a
    directory none declares is unknown rather than missing from the commit.
    """
    git = SampleCommits.empty_repository(tmp_path)
    files = SampleCommits.snippets_in(CodeCatalogueSample.IMPORTED_PATHS)
    commit = SymbolicLink(PurePosixPath("linked/link"), "target").commit_on(
        git, git.commit_files(None, files, "Files")
    )
    catalogue = CommitCatalogueReader.at_revision(git, commit).catalogue()
    areas = ("areas.Defined", PurePosixPath("src/shapes/areas.py"))
    unknown = (UnknownReason.UNDECLARED_IMPORT_ROOT, None)
    assert {
        one.name: (
            one.bases[0].definition,
            one.bases[0].file if isinstance(one.bases[0], DerivedReference) else None,
        )
        for one in catalogue.definitions
        if isinstance(one, ClassDefinition) and one.bases
    } == {
        "DeepestRoot": areas,
        "OtherRoot": areas,
        "Source": ("tool.names.Defined", PurePosixPath("hatch/lib/tool/names.py")),
        "RenamedSource": (
            "hatch_renamed.names.Defined",
            PurePosixPath("renamed/parts/names.py"),
        ),
        "RenamedPackage": (
            "setuptools_renamed.names.Defined",
            PurePosixPath("mapped/code/names.py"),
        ),
        "Script": unknown,
        "ScriptReadFromItsPackage": unknown,
        "AboveTheRoot": unknown,
        "BesideTheStandardLibrary": unknown,
        "ThroughALink": unknown,
        "External": ("numpy.ndarray", None),
    }


# %% a package's names and its modules


def test_a_name_a_package_binds_is_told_from_its_module_of_that_name(tmp_path: Path):
    """
    What the package's file imports from the module is the class; a name only a module
    has is the module; where Python's answer depends on what else was imported, or on a
    block that may not run, it is unknown.
    """
    catalogue = SampleCommits.catalogue_of(tmp_path, CodeCatalogueSample.PACKAGE_NAMES)
    assert {
        one.name: one.bases[0].definition
        for one in catalogue.definitions
        if isinstance(one, ClassDefinition) and one.bases
    } == {
        "ImportedName": "figures.areas.areas",
        "ReadFromThePackage": "figures.areas.areas",
        "RenamedModule": "figures.areas.areas",
        "FromTheModule": "figures.areas.areas",
        "InAnImportedModule": "figures.colours.colours",
        "InAModuleReadFromThePackage": "figures.colours.colours",
        "InAnUnboundModule": "figures.unbound.unbound",
        "InADirectory": "figures.nested.parts.Part",
        "FromAShadowedModule": "figures.defined.defined",
        "DefinedInThePackage": UnknownReason.SEVERAL_BINDINGS,
        "BoundForTypeCheckers": UnknownReason.SEVERAL_BINDINGS,
        "BoundByAWildcard": UnknownReason.WILDCARD_IMPORT,
    }
