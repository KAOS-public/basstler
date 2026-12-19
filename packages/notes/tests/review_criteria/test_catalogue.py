"""
Tests for review_criteria/catalogue.py: the confirmed review criteria a repository's
notes keep, validated, read through their refinements and guarded for privacy.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import PurePosixPath

import pytest
import yaml
from pydantic import ValidationError

from basstler.git.commands import GitCommandRunner
from basstler.github.repository import Repository
from basstler.personal_notes.branch import PersonalNotesBranch, PersonalNotesLocation
from basstler.review_comments.exceptions import PrivateCommentsInPublicNotesError
from basstler.review_comments.notes import PrivateCommentGuard
from basstler.review_criteria.catalogue import (
    CatalogueFault,
    Criterion,
    CriterionCatalogue,
)
from basstler.review_criteria.evidence import CommentLink
from basstler.review_criteria.exceptions import InconsistentCatalogueError
from basstler.review_criteria.locations import ReviewCriterionLocation
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.github.visibility_client import visibility_client
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.upstream_reviews.recorded_rest_pull_request import UPSTREAM

PRIVATE_REPOSITORY = Repository("an-owner", "private-repository")
"""
A private repository whose comments may be evidence.
"""

CONFIRMED_AT = datetime(2026, 1, 1, tzinfo=UTC)
"""
When the criteria built here are taken to have been confirmed.
"""


def criterion(
    slug: str,
    parent_slug: str | None = None,
    retires_parent: bool = False,
    repository: Repository = UPSTREAM,
) -> Criterion:
    """
    :param slug: The criterion's slug.
    :param parent_slug: The slug of the criterion it refines.
    :param retires_parent: Whether it withdraws that criterion.
    :param repository: Where the comment it cites was written.
    :return: A criterion citing one comment of *repository*.
    """
    return Criterion(
        slug=slug,
        evidence=(
            CommentLink.from_url(f"{repository.pull_request_url(1)}#discussion_r1"),
        ),
        confirmed_at=CONFIRMED_AT,
        parent_slug=parent_slug,
        retires_parent=retires_parent,
        question="Does it hold?",
        passes_when="the line that makes it hold is shown",
        applies_when="always",
    )


# %% refinement


def test_a_refinement_stands_beside_the_criterion_it_sharpens():
    """
    A refinement that does not retire its parent adds to it.
    """
    parent = criterion("parent")
    sharper = criterion("sharper", parent_slug="parent")

    assert CriterionCatalogue((parent, sharper)).effective_entries() == (
        parent,
        sharper,
    )


def test_a_retiring_refinement_takes_its_parent_s_place():
    """
    A criterion is changed only by a refinement that retires it.
    """
    retired = criterion("retired")
    replacement = criterion("replacement", parent_slug="retired", retires_parent=True)
    untouched = criterion("untouched")

    assert CriterionCatalogue(
        (retired, replacement, untouched)
    ).effective_entries() == (replacement, untouched)


# %% validation


@pytest.mark.parametrize(
    ("entries", "fault"),
    [
        pytest.param(
            (criterion("twice"), criterion("twice")),
            CatalogueFault.DUPLICATE_SLUG,
            id="two entries share a slug",
        ),
        pytest.param(
            (criterion("orphan", parent_slug="absent"),),
            CatalogueFault.UNKNOWN_PARENT,
            id="refines an entry the catalogue lacks",
        ),
        pytest.param(
            (criterion("retiring", retires_parent=True),),
            CatalogueFault.RETIREMENT_WITHOUT_PARENT,
            id="retires without refining",
        ),
        pytest.param(
            (
                criterion("first", parent_slug="second"),
                criterion("second", parent_slug="first"),
            ),
            CatalogueFault.REFINEMENT_CYCLE,
            id="two entries refine each other",
        ),
        pytest.param(
            (criterion("itself", parent_slug="itself"),),
            CatalogueFault.REFINEMENT_CYCLE,
            id="an entry refines itself",
        ),
    ],
)
def test_a_catalogue_that_does_not_hold_together_is_refused(entries, fault):
    """
    Every refinement names one entry of the catalogue, and none leads back to itself.
    """
    with pytest.raises(InconsistentCatalogueError) as raised:
        CriterionCatalogue(entries)

    assert raised.value.fault is fault


def test_a_criterion_without_evidence_is_refused():
    """
    Every criterion cites at least one comment.
    """
    entry = criterion("unfounded").to_json() | {"evidence": []}

    with pytest.raises(ValidationError):
        Criterion.from_json(entry)


def test_an_entry_without_a_slug_is_refused():
    """
    Every entry has a slug to be refined by.
    """
    entry = criterion("unnamed").to_json() | {"id": ""}

    with pytest.raises(ValidationError):
        Criterion.from_json(entry)


@pytest.mark.parametrize(
    "misspelling",
    [
        pytest.param({"refine": "parent"}, id="refines misspelled"),
        pytest.param({"retire": True}, id="retires misspelled"),
    ],
)
def test_an_entry_with_a_key_it_does_not_know_is_refused(misspelling):
    """
    A misspelled refinement never reads as an entry of its own.
    """
    entry = criterion("misspelled").to_json() | misspelling

    with pytest.raises(ValidationError):
        Criterion.from_json(entry)


# %% the privacy guard


@pytest.mark.parametrize(
    "notes_repository",
    [
        pytest.param(UPSTREAM, id="the private repository's own notes"),
        pytest.param(PRIVATE_REPOSITORY, id="notes of another private repository"),
    ],
)
def test_private_evidence_may_be_kept_in_private_notes(notes_repository):
    """
    Evidence reaches notes no less private than the comment.
    """
    guard = PrivateCommentGuard(
        notes_repository,
        visibility_client(private=[UPSTREAM, PRIVATE_REPOSITORY]),
    )

    assert (
        CriterionCatalogue((criterion("private"),)).ensure_evidence_may_be_kept(guard)
        is None
    )


def test_private_evidence_never_reaches_public_notes():
    """
    A criterion citing a private repository's comment is refused in public notes.
    """
    guard = PrivateCommentGuard(
        UPSTREAM, visibility_client(public=[UPSTREAM], private=[PRIVATE_REPOSITORY])
    )
    catalogue = CriterionCatalogue(
        (criterion("public"), criterion("leaked", repository=PRIVATE_REPOSITORY))
    )

    with pytest.raises(PrivateCommentsInPublicNotesError):
        catalogue.ensure_evidence_may_be_kept(guard)


# %% reading from the notes


def notes_branch_keeping(
    scratch_repository: ScratchRepository, files: dict[PurePosixPath, str]
) -> PersonalNotesBranch:
    """
    :param scratch_repository: A scratch clone.
    :param files: What its personal-notes branch keeps.
    :return: That branch, fetched.
    """
    scratch_repository.write("README.md", "scratch repo\n")
    scratch_repository.commit_everything("initial commit")
    scratch_repository.publish_notes_branch(files)
    scratch_repository.resolve_notes_remote_to()
    branch = PersonalNotesBranch(
        PersonalNotesLocation.resolve(scratch_repository.project_root, {}),
        GitCommandRunner(scratch_repository.project_root),
    )
    branch.fetch()
    return branch


def test_the_catalogue_reads_from_the_notes(scratch_repository):
    """
    The criteria file on the notes branch reads as its entries, in their order.
    """
    text = TextFile(DatasetLocation.REVIEW_CRITERIA).read()
    branch = notes_branch_keeping(
        scratch_repository,
        {PurePosixPath(ReviewCriterionLocation.CRITERIA.as_posix()): text},
    )

    catalogue = CriterionCatalogue.read_from(
        branch, PrivateCommentGuard(UPSTREAM, visibility_client(public=[UPSTREAM]))
    )

    assert [entry.slug for entry in catalogue.entries] == [
        entry["id"] for entry in yaml.safe_load(text)
    ]


def test_notes_without_criteria_read_as_an_empty_catalogue(scratch_repository):
    """
    A repository none of whose criteria the owner confirmed has none.
    """
    branch = notes_branch_keeping(
        scratch_repository, {PurePosixPath(".claude/personal/notes.md"): "- a rule\n"}
    )

    assert CriterionCatalogue.read_from(
        branch, PrivateCommentGuard(UPSTREAM, visibility_client(public=[UPSTREAM]))
    ) == CriterionCatalogue(())
