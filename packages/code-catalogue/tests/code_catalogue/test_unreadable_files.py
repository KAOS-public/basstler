"""
Tests for the files of a commit the catalogue cannot read.
"""

from __future__ import annotations

import sys
from pathlib import Path, PurePosixPath

from basstler.code_catalogue.catalogue import (
    CommitCatalogueReader,
    UnreadableFile,
    UnreadableFileReason,
)
from basstler.code_catalogue.comparison import CatalogueComparison, ChangeStatus
from basstler.code_catalogue.document import ComparisonDocument, CommitSummary
from basstler.code_catalogue.module_paths import ImportRoots

from basstler_testing.code_catalogue_sample import SampleCommits
from basstler_testing.constants.paths import CodeCatalogueSample
from basstler_testing.symbolic_link import SymbolicLink

from .samples import LineAccount

# %% project files


def test_a_project_file_that_cannot_be_read_is_named_and_declares_nothing(
    tmp_path: Path,
):
    """
    One that is not TOML and one whose table has another shape leave the rest of the
    commit read as before.
    """
    catalogue = SampleCommits.catalogue_of(
        tmp_path, CodeCatalogueSample.INVALID_PROJECT_FILES
    )
    assert "shapes.Shape" in {one.qualified_name for one in catalogue.definitions}
    assert CommitSummary.from_catalogue(catalogue).unreadable_project_files == (
        PurePosixPath("tests/data/broken/pyproject.toml"),
        PurePosixPath("tests/data/misshapen/pyproject.toml"),
    )


def test_a_project_file_that_is_no_text_is_named_as_unreadable():
    """
    Its text is unknown, so it declares nothing.
    """
    project_file = PurePosixPath("pyproject.toml")
    roots = ImportRoots.from_project_files([project_file], {project_file: None})
    assert (roots.roots, roots.unreadable_project_files) == ((), (project_file,))


# %% symbolic links


def test_a_file_that_becomes_a_symbolic_link_is_undecided_not_empty(tmp_path: Path):
    """
    A link is no module without definitions: it is named as unreadable, what the file
    defined is undecided and its lines are accounted for.
    """
    git = SampleCommits.empty_repository(tmp_path)
    files = SampleCommits.snippets_in(CodeCatalogueSample.INVALID_PROJECT_FILES)
    base = git.commit_files(None, files, "Files")
    module = PurePosixPath("src/shapes/__init__.py")
    head = SymbolicLink(module, "../../shapes.py").commit_on(git, base)
    assert CommitCatalogueReader.at_revision(
        git, head
    ).catalogue().unreadable_files == (
        UnreadableFile(module, UnreadableFileReason.SYMBOLIC_LINK),
    )
    comparison = CatalogueComparison.between(git, base, head)
    assert {change.qualified_name: change.status for change in comparison.changes} == {
        "shapes": ChangeStatus.UNDECIDED,
        "shapes.Shape": ChangeStatus.UNDECIDED,
    }
    LineAccount(ComparisonDocument.from_comparison(comparison)).assert_adds_up_to(
        comparison.changed_lines
    )


# %% Python's own limits


def test_code_past_pythons_limits_is_read_or_named_as_unreadable(tmp_path: Path):
    """
    A deep expression and a long number are read; an expression Python itself cannot
    parse and a file of another encoding are named with the reason, never read wrongly.
    """
    recursion_limit = sys.getrecursionlimit()
    digit_limit = sys.get_int_max_str_digits()
    catalogue = SampleCommits.catalogue_of(tmp_path, CodeCatalogueSample.LIMITS)
    assert {one.qualified_name for one in catalogue.definitions} == {
        "deep",
        "deep.add",
        "deep.Below",
        "long_number",
        "long_number.NUMBER",
        "long_number.Below",
    }
    assert catalogue.unreadable_files == (
        UnreadableFile(PurePosixPath("latin.py"), UnreadableFileReason.NOT_UTF_8),
        UnreadableFile(
            PurePosixPath("too_deep.py"), UnreadableFileReason.TOO_DEEPLY_NESTED
        ),
    )
    assert (sys.getrecursionlimit(), sys.get_int_max_str_digits()) == (
        recursion_limit,
        digit_limit,
    )
