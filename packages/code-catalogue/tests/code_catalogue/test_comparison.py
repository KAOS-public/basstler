"""
Tests for what two commits hold differently.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path, PurePosixPath

import pytest

from basstler.code_catalogue.catalogue import CommitCatalogue, CommitCatalogueReader
from basstler.code_catalogue.comparison import (
    CatalogueComparison,
    ChangeStatus,
    DefinitionMatch,
    MatchRule,
    MissingMatch,
    RelationKind,
    UncoveredReason,
    UnmatchedReason,
)
from basstler.code_catalogue.definitions import DefinitionPart
from basstler.code_catalogue.document import ComparisonDocument
from basstler.code_catalogue.locations import CatalogueProjectLocation
from basstler.git.commit_range import ChangedLines, CommitRange
from basstler.text_file import TextFile

from basstler_testing.constants.paths import CodeCatalogueSample, RepositoryLocation

from basstler_testing.code_catalogue_sample import SampleCommits, SampleFile

from .samples import CatalogueLookup, LineAccount


# %% what changed


def test_each_change_names_the_parts_that_differ(comparison: CatalogueComparison):
    """
    A reformatted or commented definition is no change; every other one is listed once
    with exactly what differs.
    """
    assert {
        change.qualified_name: (change.status, change.changed_parts)
        for change in comparison.changes
    } == {
        "shapes.areas.Corner": (
            ChangeStatus.CHANGED,
            (DefinitionPart.DOCUMENTATION,),
        ),
        "shapes.areas.Shape.grown": (
            ChangeStatus.CHANGED,
            (DefinitionPart.SIGNATURE,),
        ),
        "shapes.areas.Polygon": (
            ChangeStatus.CHANGED,
            (DefinitionPart.BODY, DefinitionPart.ATTRIBUTES),
        ),
        "shapes.areas.Polygon.area": (ChangeStatus.CHANGED, (DefinitionPart.BODY,)),
        "shapes.areas.identity": (ChangeStatus.REMOVED, ()),
        "shapes.areas.Circle": (ChangeStatus.ADDED, ()),
        "report": (ChangeStatus.CHANGED, (DefinitionPart.IMPORTS,)),
    }


def test_a_name_in_one_commit_only_has_no_match_and_claims_no_rename(
    comparison: CatalogueComparison,
):
    """
    An added and a removed definition each say why no counterpart was found.
    """
    assert {
        change.match
        for change in comparison.changes
        if change.status is not ChangeStatus.CHANGED
    } == {MissingMatch(UnmatchedReason.NAME_IN_ONE_COMMIT)}


# %% matching across files


def moved(
    catalogue: CommitCatalogue, qualified_name: str, file: PurePosixPath
) -> CommitCatalogue:
    """
    :param catalogue: A catalogue.
    :param qualified_name: A definition of it.
    :param file: Another file.
    :return: The catalogue with the definition in that file.
    """
    return replace(
        catalogue,
        definitions=tuple(
            replace(one, file=file) if one.qualified_name == qualified_name else one
            for one in catalogue.definitions
        ),
    )


def test_a_definition_of_one_name_in_another_file_is_matched_by_its_name(
    base: CatalogueLookup,
):
    """
    Its file is what differs.
    """
    name = "shapes.colours.default_colour"
    (change,) = CatalogueComparison(
        base.catalogue,
        moved(base.catalogue, name, PurePosixPath("moved.py")),
        changed_lines=(),
    ).changes
    assert (change.qualified_name, change.match, change.changed_parts) == (
        name,
        DefinitionMatch(MatchRule.SAME_NAME),
        (DefinitionPart.FILE,),
    )


def test_a_definition_missing_where_the_file_cannot_be_read_is_undecided(
    base: CatalogueLookup,
):
    """
    A file the other commit's version of does not parse says nothing of what it added.
    """
    name = "shapes.colours.default_colour"
    unreadable = SampleFile.UNPARSABLE.path
    (undecided,) = [
        change
        for change in CatalogueComparison(
            replace(
                base.catalogue,
                definitions=tuple(
                    one
                    for one in base.catalogue.definitions
                    if one.qualified_name != name
                ),
            ),
            moved(base.catalogue, name, unreadable),
            changed_lines=(),
        ).changes
    ]
    assert (undecided.status, undecided.match) == (
        ChangeStatus.UNDECIDED,
        MissingMatch(UnmatchedReason.UNREADABLE_FILE),
    )


def test_a_name_that_refers_to_another_definition_is_a_change(base: CatalogueLookup):
    """
    An annotation written the same that now means another class changes what its
    definition refers to.
    """
    name = "shapes.areas.identity"
    identity = base.one(name)
    signature = identity.signature
    returned = signature.returned_type
    retargeted = replace(
        identity,
        signature=replace(
            signature,
            returned_type=replace(
                returned,
                references=(
                    replace(returned.references[0], qualified_name="other.Corner"),
                ),
            ),
        ),
    )
    assert CatalogueComparison.changed_parts(identity, retargeted) == (
        DefinitionPart.REFERENCED_DEFINITIONS,
    )


# %% what is around a change


def test_each_related_definition_says_which_changes_it_is_listed_for(
    comparison: CatalogueComparison,
):
    """
    Only unchanged definitions are listed: those holding a changed one, and those a
    changed one names, each with every such change.
    """
    assert {
        related.definition.qualified_name: [
            (relation.kind, relation.change.qualified_name)
            for relation in related.relations
        ]
        for related in comparison.related
    } == {
        "shapes.areas": [
            (RelationKind.HOLDS, f"shapes.areas.{name}")
            for name in (
                "Corner",
                "Shape.grown",
                "Polygon",
                "Polygon.area",
                "identity",
                "Circle",
            )
        ],
        "shapes.areas.Corners": [(RelationKind.REFERRED_TO_BY, "shapes.areas.Polygon")],
        "shapes.areas.Shape": [
            (RelationKind.HOLDS, "shapes.areas.Shape.grown"),
            (RelationKind.REFERRED_TO_BY, "shapes.areas.Shape.grown"),
            (RelationKind.REFERRED_TO_BY, "shapes.areas.Polygon"),
            (RelationKind.REFERRED_TO_BY, "shapes.areas.Circle"),
        ],
        "shapes.colours.Colour": [
            (RelationKind.REFERRED_TO_BY, "shapes.areas.Polygon")
        ],
    }


# %% what no changed definition covers


def test_lines_in_no_changed_definition_are_listed_with_the_reason(
    comparison: CatalogueComparison,
):
    """
    A comment beside an unchanged function, an import, a file that is no Python and one
    that does not parse each leave lines no changed definition is written on.
    """
    head = {uncovered.file: uncovered for uncovered in comparison.uncovered}
    assert {file: uncovered.reason for file, uncovered in head.items()} == {
        SampleFile.PROJECT.path: UncoveredReason.NOT_PYTHON,
        SampleFile.AREAS.path: UncoveredReason.IN_NO_CHANGED_DEFINITION,
        SampleFile.COLOURS.path: UncoveredReason.IN_NO_CHANGED_DEFINITION,
        SampleFile.UNPARSABLE.path: UncoveredReason.UNREADABLE_FILE,
        SampleFile.SCRIPT.path: UncoveredReason.ONLY_IN_MODULE,
    }
    script = TextFile(CodeCatalogueSample.HEAD_TREE / SampleFile.SCRIPT).read()
    assert [
        script.splitlines()[lines.first - 1 : lines.last]
        for lines in head[SampleFile.SCRIPT.path].head
    ] == [["from shapes.areas import Shape"]]


def test_every_line_git_finds_changed_is_accounted_for_once(
    commits: SampleCommits, comparison: CatalogueComparison
):
    """
    The changed definitions' lines and the lines left out make up git's changed lines.
    """
    LineAccount(ComparisonDocument.from_comparison(comparison)).assert_adds_up_to(
        CommitRange(commits.git, commits.base, commits.head).changed_lines()
    )


def test_every_changed_line_of_a_real_pull_request_is_accounted_for():
    """
    The sample document of pull request 504 accounts for each line of its recorded
    patch.
    """
    sample = ComparisonDocument.from_json(
        json.loads(
            TextFile(
                RepositoryLocation.ROOT / CatalogueProjectLocation.SAMPLE_COMPARISON
            ).read()
        )
    )
    patch = CodeCatalogueSample.PULL_REQUEST_504_PATCH.read_bytes()
    paths = [
        PurePosixPath(line.rpartition(b" b/")[2].decode())
        for line in patch.splitlines()
        if line.startswith(b"diff --git a/")
    ]
    LineAccount(sample).assert_adds_up_to(
        [
            ChangedLines(path, *runs)
            for path, runs in zip(paths, CommitRange.hunks_by_file(patch), strict=True)
        ]
    )


@pytest.mark.parametrize("is_reused", [True, False])
def test_a_file_both_commits_hold_the_same_is_read_again_when_its_import_moved(
    tmp_path: Path, is_reused: bool
):
    """
    Reusing the base commit's reading gives what reading the head commit afresh gives,
    with the class of an unchanged file now deriving from the moved one.
    """
    git = SampleCommits.empty_repository(tmp_path)
    files = SampleCommits.files_in(CodeCatalogueSample.SHARED_NAMESPACE)
    base = git.commit_files(None, files, "Base")
    moved_from, moved_to = (
        "core/src/figures/areas.py",
        "core/src/figures/areas/__init__.py",
    )
    head = git.commit_files(
        base, {moved_to: files[moved_from]}, "Head", removed_paths=(moved_from,)
    )
    reader = CommitCatalogueReader.at_revision(
        git, head, CommitCatalogueReader.at_revision(git, base) if is_reused else None
    )
    row = CatalogueLookup(reader.catalogue()).one("figures.rows.shape_row.ShapeRow")
    assert [reference.file for reference in row.references] == [PurePosixPath(moved_to)]


# %% what a changed import names


@pytest.mark.parametrize(
    ("base", "head", "changed_part"),
    [
        ("import p.a", "import p.b", DefinitionPart.IMPORTS),
        ("import p.a", "import p", DefinitionPart.IMPORTS),
        (
            "from __future__ import annotations",
            "from __future__ import division",
            DefinitionPart.BODY,
        ),
    ],
)
def test_an_import_naming_another_module_is_a_change(
    tmp_path: Path, base: str, head: str, changed_part: DefinitionPart
):
    """
    A module binding the same name through another module, or compiled in another way,
    is changed, and the line is not taken for formatting.
    """
    git = SampleCommits.empty_repository(tmp_path)
    file = "module.py"
    first = git.commit_files(None, {file: base}, "Base")
    comparison = CatalogueComparison.between(
        git, first, git.commit_files(first, {file: head}, "Head")
    )
    (change,) = comparison.changes
    assert change.changed_parts == (changed_part,)
    assert [uncovered.reason for uncovered in comparison.uncovered] == [
        UncoveredReason.ONLY_IN_MODULE
    ]
