"""
Tests for what two commits hold differently.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import PurePosixPath

import pytest

from basstler.code_catalogue.catalogue import CommitCatalogue
from basstler.code_catalogue.comparison import (
    CatalogueComparison,
    ChangeStatus,
    DefinitionMatch,
    MatchRule,
    MissingMatch,
    UnmatchedReason,
)
from basstler.code_catalogue.definitions import DefinitionPart

from basstler_testing.code_catalogue_sample import SampleFile

from .samples import CatalogueLookup


@pytest.fixture(scope="module")
def comparison(base: CatalogueLookup, head: CatalogueLookup) -> CatalogueComparison:
    """
    :return: The sample project's two versions, compared.
    """
    return CatalogueComparison(base.catalogue, head.catalogue)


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
        base.catalogue, moved(base.catalogue, name, PurePosixPath("moved.py"))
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


def test_related_definitions_hold_or_are_named_by_a_changed_one(
    comparison: CatalogueComparison,
):
    """
    Only unchanged definitions are listed: the module, the class holding a changed
    method, and the types a changed definition names.
    """
    assert [one.qualified_name for one in comparison.related] == [
        "shapes.areas",
        "shapes.areas.Corners",
        "shapes.areas.Shape",
        "shapes.colours.Colour",
    ]
