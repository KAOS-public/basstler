"""
Tests for review_criteria/decision_kinds.py: the kinds of decision the owner confirmed,
and who settles a point of each kind.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import PurePosixPath

import pytest
import yaml
from pydantic import ValidationError

from basstler.github.repository import Repository
from basstler.review_comments.exceptions import PrivateCommentsInPublicNotesError
from basstler.review_comments.notes import PrivateCommentGuard
from basstler.review_criteria.catalogue import Catalogue
from basstler.review_criteria.decision_kinds import (
    DecisionKind,
    DecisionKindCatalogue,
    Decider,
)
from basstler.review_criteria.evidence import CommentLink
from basstler.review_criteria.exceptions import NotesBranchNotFetchedError
from basstler.review_criteria.locations import ReviewCriterionLocation
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.github.visibility_client import visibility_client
from basstler_testing.notes_branch import notes_branch_keeping
from basstler_testing.upstream_reviews.recorded_rest_pull_request import UPSTREAM

PRIVATE_REPOSITORY = Repository(owner="an-owner", name="private-repository")
"""
A private repository whose comments may be evidence.
"""

CONFIRMED_AT = datetime(2026, 1, 1, tzinfo=UTC)
"""
When the decision kinds built here are taken to have been confirmed.
"""


def decision_kind(
    name: str,
    decider: Decider = Decider.OWNER,
    parent_name: str | None = None,
    retires_parent: bool = False,
    repository: Repository = UPSTREAM,
) -> DecisionKind:
    """
    :param name: The decision kind's name.
    :param decider: Who settles a point of this kind.
    :param parent_name: The name of the decision kind it refines.
    :param retires_parent: Whether it withdraws that decision kind.
    :param repository: Where the comment it cites was written.
    :return: A decision kind citing one comment of *repository*.
    """
    return DecisionKind(
        name=name,
        evidence=(
            CommentLink.from_url(
                url=f"{repository.pull_request_url(number=1)}#discussion_r1"
            ),
        ),
        confirmed_at=CONFIRMED_AT,
        parent_name=parent_name,
        retires_parent=retires_parent,
        recognised_by="is it a choice of the owner's?",
        settled_by=decider,
    )


# %% the decision kind


def test_a_decision_kind_names_who_settles_a_point_of_it():
    """
    The file's ``settled_by`` text reads as the member that declares it.
    """
    entry = decision_kind("kind", Decider.JUDGE).to_json()

    assert entry["settled_by"] == Decider.JUDGE.value
    assert DecisionKind.from_json(data=entry).settled_by is Decider.JUDGE


def test_a_decision_kind_that_nobody_settles_is_refused():
    """
    Only the members of :class:`Decider` settle a point.
    """
    entry = decision_kind("kind").to_json() | {"settled_by": "nobody"}

    with pytest.raises(ValidationError) as raised:
        DecisionKind.from_json(data=entry)

    assert {(error["type"], error["loc"][-1]) for error in raised.value.errors()} == {
        ("enum", "settled_by")
    }


@pytest.mark.parametrize("missing", ["settled_by", "recognised_by"])
def test_a_decision_kind_without_a_key_it_needs_is_refused(missing):
    """
    No key has a default, so a partial entry never reads as settled by someone.
    """
    entry = decision_kind("kind").to_json()
    del entry[missing]

    with pytest.raises(ValidationError) as raised:
        DecisionKind.from_json(data=entry)

    assert {(error["type"], error["loc"][-1]) for error in raised.value.errors()} == {
        ("missing", missing)
    }


def test_a_decision_kind_with_a_key_it_does_not_know_is_refused():
    """
    A misspelled key never reads as a decision kind that left it out.
    """
    entry = decision_kind("kind").to_json() | {"settled": "owner"}

    with pytest.raises(ValidationError) as raised:
        DecisionKind.from_json(data=entry)

    assert {(error["type"], error["loc"][-1]) for error in raised.value.errors()} == {
        ("unexpected_keyword_argument", "settled")
    }


# %% the catalogue


def test_a_catalogue_reads_the_entries_its_generic_parameter_binds():
    """
    A catalogue declares its entry class once, as the parameter it binds.
    """

    @dataclass(frozen=True, kw_only=True)
    class BoundOnly(Catalogue[DecisionKind]):
        """
        A catalogue that declares nothing but its file.
        """

        catalogue_file = ReviewCriterionLocation.DECISION_KINDS

    assert BoundOnly.entry_type is DecisionKind


def test_a_refinement_of_a_decision_kind_takes_its_parent_s_place():
    """
    A decision kind is changed only by a refinement that retires it.
    """
    retired = decision_kind("retired")
    replacement = decision_kind(
        "replacement", Decider.JUDGE, parent_name="retired", retires_parent=True
    )

    assert DecisionKindCatalogue(
        entries=(retired, replacement)
    ).effective_entries() == (replacement,)


def test_private_evidence_never_reaches_public_notes():
    """
    A decision kind citing a private repository's comment is refused in public notes.
    """
    guard = PrivateCommentGuard(
        notes_repository=UPSTREAM,
        github=visibility_client(public=[UPSTREAM], private=[PRIVATE_REPOSITORY]),
    )
    catalogue = DecisionKindCatalogue(
        entries=(decision_kind("leaked", repository=PRIVATE_REPOSITORY),)
    )

    with pytest.raises(PrivateCommentsInPublicNotesError):
        catalogue.ensure_evidence_may_be_kept(guard=guard)


# %% reading from the notes


def test_the_catalogue_reads_from_the_notes(scratch_repository):
    """
    The decision-kinds file on the notes branch reads as its entries, in their order.
    """
    text = TextFile(path=DatasetLocation.DECISION_KINDS).read()
    branch = notes_branch_keeping(
        scratch_repository,
        {PurePosixPath(ReviewCriterionLocation.DECISION_KINDS.as_posix()): text},
    )

    catalogue = DecisionKindCatalogue.read_from(
        branch=branch,
        guard=PrivateCommentGuard(
            notes_repository=UPSTREAM, github=visibility_client(public=[UPSTREAM])
        ),
    )

    assert [(entry.name, entry.settled_by) for entry in catalogue.entries] == [
        (entry["name"], Decider(entry["settled_by"])) for entry in yaml.safe_load(text)
    ]


def test_the_criteria_file_is_not_read_as_decision_kinds(scratch_repository):
    """
    Decision kinds are read from their own file, whatever else the notes keep.
    """
    text = TextFile(path=DatasetLocation.REVIEW_CRITERIA).read()
    branch = notes_branch_keeping(
        scratch_repository,
        {PurePosixPath(ReviewCriterionLocation.CRITERIA.as_posix()): text},
    )

    assert DecisionKindCatalogue.read_from(
        branch=branch,
        guard=PrivateCommentGuard(
            notes_repository=UPSTREAM, github=visibility_client(public=[UPSTREAM])
        ),
    ) == DecisionKindCatalogue(entries=())


def test_a_notes_branch_never_fetched_is_refused(scratch_repository):
    """
    Decision kinds the clone has not fetched are never read as none.
    """
    text = TextFile(path=DatasetLocation.DECISION_KINDS).read()
    branch = notes_branch_keeping(
        scratch_repository,
        {PurePosixPath(ReviewCriterionLocation.DECISION_KINDS.as_posix()): text},
        fetched=False,
    )

    with pytest.raises(NotesBranchNotFetchedError):
        DecisionKindCatalogue.read_from(
            branch=branch,
            guard=PrivateCommentGuard(
                notes_repository=UPSTREAM, github=visibility_client(public=[UPSTREAM])
            ),
        )
