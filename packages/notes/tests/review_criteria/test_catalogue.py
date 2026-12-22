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
from basstler.review_criteria.catalogue import Criterion, CriterionCatalogue
from basstler.review_criteria.evidence import CommentLink
from basstler.review_criteria.exceptions import (
    DuplicateEntryNameError,
    NotesBranchNotFetchedError,
    RefinementCycleError,
    RepeatedRetirementError,
    RetirementWithoutParentError,
    UnknownParentError,
)
from basstler.review_criteria.locations import ReviewCriterionLocation
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.github.visibility_client import visibility_client
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.upstream_reviews.recorded_rest_pull_request import UPSTREAM

PRIVATE_REPOSITORY = Repository(owner="an-owner", name="private-repository")
"""
A private repository whose comments may be evidence.
"""

CONFIRMED_AT = datetime(2026, 1, 1, tzinfo=UTC)
"""
When the criteria built here are taken to have been confirmed.
"""


def criterion(
    name: str,
    parent_name: str | None = None,
    retires_parent: bool = False,
    repository: Repository = UPSTREAM,
) -> Criterion:
    """
    :param name: The criterion's name.
    :param parent_name: The name of the criterion it refines.
    :param retires_parent: Whether it withdraws that criterion.
    :param repository: Where the comment it cites was written.
    :return: A criterion citing one comment of *repository*.
    """
    return Criterion(
        name=name,
        evidence=(
            CommentLink.from_url(
                url=f"{repository.pull_request_url(number=1)}#discussion_r1"
            ),
        ),
        confirmed_at=CONFIRMED_AT,
        parent_name=parent_name,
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
    sharper = criterion("sharper", parent_name="parent")

    assert CriterionCatalogue(entries=(parent, sharper)).effective_entries() == (
        parent,
        sharper,
    )


def test_a_retiring_refinement_takes_its_parent_s_place():
    """
    A criterion is changed only by a refinement that retires it.
    """
    retired = criterion("retired")
    replacement = criterion("replacement", parent_name="retired", retires_parent=True)
    untouched = criterion("untouched")

    assert CriterionCatalogue(
        entries=(retired, replacement, untouched)
    ).effective_entries() == (replacement, untouched)


# %% validation


@pytest.mark.parametrize(
    ("entries", "error"),
    [
        pytest.param(
            (criterion("twice"), criterion("twice")),
            DuplicateEntryNameError,
            id="two entries share a name",
        ),
        pytest.param(
            (criterion("orphan", parent_name="absent"),),
            UnknownParentError,
            id="refines an entry the catalogue lacks",
        ),
        pytest.param(
            (criterion("retiring", retires_parent=True),),
            RetirementWithoutParentError,
            id="retires without refining",
        ),
        pytest.param(
            (
                criterion("retired"),
                criterion("replacement", parent_name="retired", retires_parent=True),
                criterion("again", parent_name="retired", retires_parent=True),
            ),
            RepeatedRetirementError,
            id="retires an entry already retired",
        ),
        pytest.param(
            (
                criterion("first", parent_name="second"),
                criterion("second", parent_name="first"),
            ),
            RefinementCycleError,
            id="two entries refine each other",
        ),
        pytest.param(
            (criterion("itself", parent_name="itself"),),
            RefinementCycleError,
            id="an entry refines itself",
        ),
        pytest.param(
            (
                criterion("earlier", parent_name="parent", retires_parent=True),
                criterion("cycling", parent_name="parent", retires_parent=True),
                criterion("parent", parent_name="cycling"),
            ),
            RefinementCycleError,
            id="retires a retired entry along a cycle",
        ),
    ],
)
def test_a_catalogue_that_does_not_hold_together_is_refused(entries, error):
    """
    Every refinement names one entry of the catalogue, none leads back to itself, and no
    entry is retired twice; a cycle is named before any other contradiction of its
    entry.
    """
    with pytest.raises(error):
        CriterionCatalogue(entries=entries)


def refusals(raised: pytest.ExceptionInfo[ValidationError]) -> set[tuple[str, str]]:
    """
    :param raised: A refused entry.
    :return: Each refusal's pydantic error type, beside the key it refused.
    """
    return {(error["type"], error["loc"][-1]) for error in raised.value.errors()}


def test_a_criterion_without_evidence_is_refused():
    """
    Every criterion cites at least one comment.
    """
    entry = criterion("unfounded").to_json() | {"evidence": []}

    with pytest.raises(ValidationError) as raised:
        Criterion.from_json(data=entry)

    assert refusals(raised) == {("too_short", "evidence")}


def test_an_entry_without_a_name_is_refused():
    """
    Every entry has a name to be refined by.
    """
    entry = criterion("unnamed").to_json() | {"name": ""}

    with pytest.raises(ValidationError) as raised:
        Criterion.from_json(data=entry)

    assert refusals(raised) == {("string_too_short", "name")}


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

    with pytest.raises(ValidationError) as raised:
        Criterion.from_json(data=entry)

    assert refusals(raised) == {("unexpected_keyword_argument", *misspelling)}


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
        notes_repository=notes_repository,
        github=visibility_client(private=[UPSTREAM, PRIVATE_REPOSITORY]),
    )

    assert (
        CriterionCatalogue(entries=(criterion("private"),)).ensure_evidence_may_be_kept(
            guard=guard
        )
        is None
    )


def test_private_evidence_never_reaches_public_notes():
    """
    A criterion citing a private repository's comment is refused in public notes.
    """
    guard = PrivateCommentGuard(
        notes_repository=UPSTREAM,
        github=visibility_client(public=[UPSTREAM], private=[PRIVATE_REPOSITORY]),
    )
    catalogue = CriterionCatalogue(
        entries=(
            criterion("public"),
            criterion("leaked", repository=PRIVATE_REPOSITORY),
        )
    )

    with pytest.raises(PrivateCommentsInPublicNotesError):
        catalogue.ensure_evidence_may_be_kept(guard=guard)


# %% reading from the notes


def notes_branch_keeping(
    scratch_repository: ScratchRepository,
    files: dict[PurePosixPath, str],
    fetched: bool = True,
) -> PersonalNotesBranch:
    """
    :param scratch_repository: A scratch clone.
    :param files: What its personal-notes branch keeps.
    :param fetched: Whether the clone has fetched that branch.
    :return: That branch.
    """
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(files=files)
    scratch_repository.resolve_notes_remote_to()
    branch = PersonalNotesBranch(
        location=PersonalNotesLocation.resolve(
            project_root=scratch_repository.project_root, environment={}
        ),
        git=GitCommandRunner(working_directory=scratch_repository.project_root),
    )
    if fetched:
        branch.fetch()
    return branch


def test_the_catalogue_reads_from_the_notes(scratch_repository):
    """
    The criteria file on the notes branch reads as its entries, in their order.
    """
    text = TextFile(path=DatasetLocation.REVIEW_CRITERIA).read()
    branch = notes_branch_keeping(
        scratch_repository,
        {PurePosixPath(ReviewCriterionLocation.CRITERIA.as_posix()): text},
    )

    catalogue = CriterionCatalogue.read_from(
        branch=branch,
        guard=PrivateCommentGuard(
            notes_repository=UPSTREAM, github=visibility_client(public=[UPSTREAM])
        ),
    )

    assert [entry.name for entry in catalogue.entries] == [
        entry["name"] for entry in yaml.safe_load(text)
    ]


def test_notes_without_criteria_read_as_an_empty_catalogue(scratch_repository):
    """
    A repository none of whose criteria the owner confirmed has none.
    """
    branch = notes_branch_keeping(
        scratch_repository, {PurePosixPath(".claude/personal/notes.md"): "- a rule\n"}
    )

    assert CriterionCatalogue.read_from(
        branch=branch,
        guard=PrivateCommentGuard(
            notes_repository=UPSTREAM, github=visibility_client(public=[UPSTREAM])
        ),
    ) == CriterionCatalogue(entries=())


def test_a_notes_branch_never_fetched_is_refused(scratch_repository):
    """
    Criteria the clone has not fetched are never read as none.
    """
    text = TextFile(path=DatasetLocation.REVIEW_CRITERIA).read()
    branch = notes_branch_keeping(
        scratch_repository,
        {PurePosixPath(ReviewCriterionLocation.CRITERIA.as_posix()): text},
        fetched=False,
    )

    with pytest.raises(NotesBranchNotFetchedError):
        CriterionCatalogue.read_from(
            branch=branch,
            guard=PrivateCommentGuard(
                notes_repository=UPSTREAM, github=visibility_client(public=[UPSTREAM])
            ),
        )
