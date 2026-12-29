"""
Tests for :mod:`basstler.code_rules.package_boundaries`: reporting imports of a
distribution the importing module's distribution does not list.
"""

from __future__ import annotations

import ast
import shutil
import tempfile
from pathlib import Path

import pytest

from basstler.code_rules.package_boundaries import (
    BoundaryCrossing,
    FileImports,
    ImportStatement,
    LibraryCrossing,
    ModuleRenames,
    PackageAtCommit,
    PackageBoundaryChecker,
    PackageCrossings,
)
from basstler.git.commands import GitCommandFailed
from basstler.git.commit import GitCommit
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.reference import SymbolicReference
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.locations import PackageLocation
from basstler.python_module import PythonModule
from basstler.python_source_file import PythonSourceFile
from basstler.package_map import Workspace
from basstler.text_file import TextFile

from basstler_testing.constants.paths import (
    PackageBoundarySnippet,
    ThirdPartyImportSnippet,
)

NAMESPACE_ROOT = PythonModule.from_dotted_name(
    dotted_name=PackageLocation.DIRECTORY.name
)
"""
The package the dataset's modules are named relative to.
"""

# %% the dataset's workspace


@pytest.fixture
def checker() -> PackageBoundaryChecker:
    """
    :return: A checker of the dataset's workspace.
    """
    return PackageBoundaryChecker(
        workspace=Workspace(root=PackageBoundarySnippet.DIRECTORY.value)
    )


def violation_lines(checker: PackageBoundaryChecker, path: Path) -> list[int]:
    """
    :return: The first line of each violation *checker* reports in *path*.
    """
    return [violation.first_line for violation in checker.violations(path=path)]


# %% imports


def test_an_import_of_a_listed_distribution_is_not_reported(checker):
    """
    The higher distribution lists the lower one, so both its imports of it are allowed.
    """
    assert violation_lines(checker, PackageBoundarySnippet.LISTED_IMPORT) == []


def test_an_import_of_an_unlisted_distribution_is_reported(checker):
    """
    The lower distribution does not list the higher one.
    """
    import_line = 7

    assert violation_lines(checker, PackageBoundarySnippet.UNLISTED_IMPORT) == [
        import_line
    ]


def test_a_from_import_of_a_module_names_that_module(checker):
    """
    ``from basstler.high import caller`` imports the module ``high.caller``.
    """
    (crossing,) = checker.crossings(
        imports=FileImports(path=PackageBoundarySnippet.UNLISTED_IMPORT)
    )

    assert crossing.imported_module == PythonModule.from_dotted_name(
        dotted_name="high.caller", root=NAMESPACE_ROOT
    )


# %% the statements read


def test_every_form_of_absolute_import_is_read_in_the_order_written():
    """
    An import may rename what it takes, span lines or stand below the top level; a
    relative one stays within its distribution.
    """
    path = PackageBoundarySnippet.IMPORT_FORMS.value
    source_lines = TextFile(path=path).read().splitlines()

    def statement(first: str, last: str, module: str, *names: str) -> ImportStatement:
        """
        :return: The import of *module* from the line *first* to the line *last*.
        """
        return ImportStatement(
            first_line=source_lines.index(first) + 1,
            last_line=source_lines.index(last) + 1,
            module=PythonModule.from_dotted_name(dotted_name=module),
            names=names,
        )

    future = "from __future__ import annotations"
    renamed = "import os.path as system_path"
    guard = "from typing import TYPE_CHECKING"
    nested = "    import json"
    after_nested = "from pathlib import PurePath"
    assert FileImports(path=path).statements == (
        statement(future, future, "__future__", "annotations"),
        statement(renamed, renamed, "os.path"),
        statement(
            "from collections.abc import (",
            ")",
            "collections.abc",
            "Iterator",
            "Mapping",
        ),
        statement(guard, guard, "typing", "TYPE_CHECKING"),
        statement(nested, nested, "json"),
        statement(after_nested, after_nested, "pathlib", "PurePath"),
    )


# %% modules


def test_a_file_outside_the_package_is_not_checked(checker):
    """
    A test or a script belongs to no distribution.
    """
    assert violation_lines(checker, Path(__file__)) == []


# %% the package's crossings


@pytest.fixture
def parsed_paths(monkeypatch) -> list[Path]:
    """
    :return: The path of every source file parsed from now on, in order.
    """
    paths = []
    parse = PythonSourceFile.syntax_tree

    def recording_parse(source_file: PythonSourceFile) -> ast.Module:
        """
        Parse as before, noting the file.
        """
        paths.append(source_file.path)
        return parse(source_file)

    monkeypatch.setattr(PythonSourceFile, "syntax_tree", recording_parse)
    return paths


def test_listing_the_crossings_parses_each_module_once(checker, parsed_paths):
    """
    Parsing is what takes the time, and both kinds of crossing come from one parse.
    """
    checker.package_crossings()

    assert parsed_paths
    assert len(parsed_paths) == len(set(parsed_paths))


def test_the_package_s_crossings_are_listed_by_module(checker):
    """
    The dataset's one crossing is the lower distribution's import of the higher one.
    """
    assert checker.package_crossings().crossings == (
        BoundaryCrossing(
            importing_module=PythonModule.from_dotted_name(
                dotted_name="low.upward", root=NAMESPACE_ROOT
            ),
            imported_module=PythonModule.from_dotted_name(
                dotted_name="high.caller", root=NAMESPACE_ROOT
            ),
        ),
    )


def test_a_crossing_the_base_does_not_hold_is_new(checker):
    """
    Against a base with no crossings, every crossing of the package is new.
    """
    crossings = checker.package_crossings()

    assert crossings.added_since(base=PackageCrossings(crossings=())) == (
        crossings.crossings
    )


def test_a_crossing_the_base_holds_is_not_new(checker):
    """
    A crossing the base already had is left for the item that moves its code.
    """
    crossings = checker.package_crossings()

    assert crossings.added_since(base=crossings) == ()


# %% renamed modules


def test_a_crossing_the_base_holds_under_a_module_s_old_name_is_not_new(checker):
    """
    A module that moved keeps the crossings it had under its old name.
    """
    crossings = checker.package_crossings()
    (crossing,) = crossings.crossings
    renames = ModuleRenames(
        new_module_by_old_module={
            PythonModule.from_dotted_name(
                dotted_name="low.before_the_move", root=NAMESPACE_ROOT
            ): crossing.importing_module
        }
    )
    base = PackageCrossings(
        crossings=(
            BoundaryCrossing(
                importing_module=PythonModule.from_dotted_name(
                    dotted_name="low.before_the_move", root=NAMESPACE_ROOT
                ),
                imported_module=crossing.imported_module,
            ),
        )
    )

    assert crossings.added_since(base=base.renamed(renames=renames)) == ()


@pytest.fixture
def moved_package(scratch_repository) -> tuple[PackageBoundaryChecker, str]:
    """
    :return: A checker of the dataset's workspace committed in a scratch repository,
        and the commit before its lower distribution's importing module was moved.
    """
    workspace = scratch_repository.project_root / PackageBoundarySnippet.DIRECTORY.name
    shutil.copytree(PackageBoundarySnippet.DIRECTORY.value, workspace)
    scratch_repository.commit_everything(message="add the workspace")
    base_commit = scratch_repository.git.commit_at(revision=UnresolvedRevision.head)
    low = workspace / PackageBoundarySnippet.UNLISTED_IMPORT.relative_to(
        PackageBoundarySnippet.DIRECTORY
    )
    scratch_repository.run_git(
        GitSubcommand.MOVE, str(low), str(low.with_name("moved.py"))
    )
    scratch_repository.commit_everything(message="move the importing module")
    return PackageBoundaryChecker(workspace=Workspace(root=workspace)), base_commit


def test_a_module_git_detects_as_moved_is_renamed(moved_package, scratch_repository):
    """
    The importing module's move is read as a rename from its old dotted name.
    """
    checker, base_commit = moved_package

    assert checker.module_renames(
        git=scratch_repository.git, base_commit=base_commit
    ) == (
        ModuleRenames(
            new_module_by_old_module={
                PythonModule.from_dotted_name(
                    dotted_name="low.upward", root=NAMESPACE_ROOT
                ): PythonModule.from_dotted_name(
                    dotted_name="low.moved", root=NAMESPACE_ROOT
                )
            }
        )
    )


# %% the package at another commit


def test_the_package_at_a_commit_is_read_under_that_commit_s_distributions(
    moved_package, scratch_repository, checker
):
    """
    The base commit's package holds the crossings under the names it had then.
    """
    moved_checker, base_commit = moved_package

    with PackageAtCommit(
        git=scratch_repository.git,
        commit=base_commit,
        workspace_root=moved_checker.workspace.root,
    ) as base_checker:
        base_crossings = base_checker.package_crossings()

    assert base_crossings == checker.package_crossings()


def test_the_package_at_a_commit_is_removed_on_exit(moved_package, scratch_repository):
    """
    Reading the base leaves no worktree behind.
    """
    moved_checker, base_commit = moved_package
    package_at_commit = PackageAtCommit(
        git=scratch_repository.git,
        commit=base_commit,
        workspace_root=moved_checker.workspace.root,
    )

    with package_at_commit:
        pass

    assert not package_at_commit.directory.exists()


def test_a_package_at_a_commit_git_refuses_leaves_no_directory_behind(
    scratch_repository, tmp_path, monkeypatch
):
    """
    A worktree that is never entered is never exited, so entering it cleans up itself.
    """
    temporary_directory = tmp_path / "temporary"
    temporary_directory.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", temporary_directory.as_posix())
    package_at_commit = PackageAtCommit(
        git=scratch_repository.git,
        commit=GitCommit(object_hash="no-such-commit"),
        workspace_root=scratch_repository.project_root,
    )

    with pytest.raises(GitCommandFailed), package_at_commit:
        pass

    assert list(temporary_directory.iterdir()) == []


def test_a_commit_holding_no_distributions_has_no_checker(scratch_repository):
    """
    A commit from before the distributions moved into a workspace has nothing to
    compare.
    """
    shutil.copy(PackageBoundarySnippet.UNLISTED_IMPORT, scratch_repository.project_root)
    scratch_repository.commit_everything(message="a module outside any workspace")

    with PackageAtCommit(
        git=scratch_repository.git,
        commit=GitCommit(object_hash=SymbolicReference.HEAD),
        workspace_root=scratch_repository.project_root,
    ) as base_checker:
        assert base_checker is None


# %% third-party libraries


@pytest.fixture
def library_checker() -> PackageBoundaryChecker:
    """
    :return: A checker of the workspace whose lower distribution requires ``pydantic``.
    """
    return PackageBoundaryChecker(
        workspace=Workspace(root=ThirdPartyImportSnippet.DIRECTORY.value)
    )


@pytest.mark.parametrize(
    "snippet",
    [
        ThirdPartyImportSnippet.LISTED,
        ThirdPartyImportSnippet.REQUIRED,
        ThirdPartyImportSnippet.STANDARD,
        ThirdPartyImportSnippet.INHERITED,
    ],
    ids=lambda snippet: snippet.value.read_text(encoding="utf-8").splitlines()[1],
)
def test_an_import_of_a_library_the_distribution_may_use_is_not_reported(
    library_checker, snippet
):
    """
    A library the distribution lists, one a listed library requires, one a distribution
    it lists requires and the standard library are all allowed.
    """
    assert violation_lines(library_checker, snippet) == []


def test_an_import_of_a_library_no_requirement_leads_to_is_reported(library_checker):
    """
    ``libcst`` is installed, yet nothing the distribution lists requires it.
    """
    import_line = 7

    assert violation_lines(library_checker, ThirdPartyImportSnippet.UNREQUIRED) == [
        import_line
    ]


def test_an_import_of_an_uninstalled_library_is_reported(library_checker):
    """
    A library installed nowhere cannot be among the requirements.
    """
    (crossing,) = library_checker.library_crossings(
        imports=FileImports(path=ThirdPartyImportSnippet.UNINSTALLED)
    )

    assert crossing.module.top_level_package == PythonModule.from_dotted_name(
        dotted_name="no_such_library_installed"
    )


def test_a_library_crossing_names_the_imported_library(library_checker):
    """
    The crossing carries the top-level package imported, as the source spells it.
    """
    (crossing,) = library_checker.library_crossings(
        imports=FileImports(path=ThirdPartyImportSnippet.UNREQUIRED)
    )

    assert crossing.module.top_level_package == PythonModule.from_dotted_name(
        dotted_name="libcst"
    )


def test_the_package_s_library_crossings_are_listed_by_module(library_checker):
    """
    The workspace holds one library crossing per unrequired or uninstalled import.
    """
    assert library_checker.package_crossings().library_crossings == (
        LibraryCrossing(
            importing_module=PythonModule.from_dotted_name(
                dotted_name="low.uninstalled_library", root=NAMESPACE_ROOT
            ),
            imported_library=PythonModule.from_dotted_name(
                dotted_name="no_such_library_installed"
            ),
        ),
        LibraryCrossing(
            importing_module=PythonModule.from_dotted_name(
                dotted_name="low.unrequired_library", root=NAMESPACE_ROOT
            ),
            imported_library=PythonModule.from_dotted_name(dotted_name="libcst"),
        ),
    )


def test_a_library_crossing_the_base_holds_is_not_new(library_checker):
    """
    A library crossing the base already had is left for the item that fixes it.
    """
    crossings = library_checker.package_crossings()

    assert crossings.added_since(base=crossings) == ()


def test_a_library_crossing_the_base_does_not_hold_is_new(library_checker):
    """
    Against a base with no crossings, every library crossing is new.
    """
    crossings = library_checker.package_crossings()

    assert crossings.added_since(base=PackageCrossings(crossings=())) == (
        *crossings.crossings,
        *crossings.library_crossings,
    )


def test_a_library_crossing_follows_its_module_s_rename(library_checker):
    """
    A module that moved keeps the library crossings it had under its old name.
    """
    crossings = library_checker.package_crossings()
    renames = ModuleRenames(
        new_module_by_old_module={
            PythonModule.from_dotted_name(
                dotted_name="low.before_the_move", root=NAMESPACE_ROOT
            ): PythonModule.from_dotted_name(
                dotted_name="low.unrequired_library", root=NAMESPACE_ROOT
            )
        }
    )
    base = PackageCrossings(
        crossings=(),
        library_crossings=(
            LibraryCrossing(
                importing_module=PythonModule.from_dotted_name(
                    dotted_name="low.before_the_move", root=NAMESPACE_ROOT
                ),
                imported_library=PythonModule.from_dotted_name(dotted_name="libcst"),
            ),
            LibraryCrossing(
                importing_module=PythonModule.from_dotted_name(
                    dotted_name="low.uninstalled_library", root=NAMESPACE_ROOT
                ),
                imported_library=PythonModule.from_dotted_name(
                    dotted_name="no_such_library_installed"
                ),
            ),
        ),
    )

    assert crossings.added_since(base=base.renamed(renames=renames)) == ()
