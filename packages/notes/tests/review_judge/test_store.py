"""
Tests for review_judge/store.py: what was learned stays with its repository, and only
what the owner confirms becomes a criterion.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from basstler.github.repository import PullRequestReference, Repository
from basstler.review_criteria.exceptions import DuplicateEntryNameError
from basstler.review_judge.exceptions import (
    EvidenceOfAnotherRepositoryError,
    StoreInsideRepositoryError,
    UnknownProposalError,
)
from basstler.review_judge.learning import LearnedProposals
from basstler.review_judge.proposals import (
    CatalogueReach,
    ConfirmationStatus,
    ReviewingHabits,
)
from basstler.review_judge.store import JudgeStore

from .samples import (
    REPOSITORY,
    criterion_proposal,
    decision_kind_proposal,
    pull_request,
)

ANOTHER_REPOSITORY = Repository("an-owner", "another-repository")
"""
A repository the samples were not written in.
"""

CONFIRMED_AT = datetime(2026, 9, 1, tzinfo=UTC)
"""
When the owner confirms what is confirmed here.
"""


@pytest.fixture
def store(tmp_path) -> JudgeStore:
    """
    :return: A store whose repository has one criterion and one decision kind proposed.
    """
    store = JudgeStore(tmp_path / "store")
    store.of_repository(REPOSITORY).replace_proposals(
        [criterion_proposal("units-are-typed")], [decision_kind_proposal("a-name")]
    )
    return store


# %% proposals


def test_a_proposal_is_read_back_marked_unconfirmed(store):
    """
    Whoever opens the file sees that the owner has not confirmed the entry.
    """
    [proposal] = store.of_repository(REPOSITORY).criterion_proposals

    assert proposal == criterion_proposal("units-are-typed")
    assert proposal.to_json()["status"] == ConfirmationStatus.UNCONFIRMED.value


def test_proposals_are_no_confirmed_criteria(store):
    """
    Proposing an entry adds nothing to what the owner confirmed, in either set.
    """
    assert store.of_repository(REPOSITORY).criteria.entries == ()
    assert store.general.criteria.entries == ()


def test_a_repositorys_proposals_are_not_another_repositorys(store):
    """
    A judge of another repository never reads what was put in this one's set.
    """
    assert store.of_repository(ANOTHER_REPOSITORY).proposals == ()


def test_a_set_refuses_what_was_learned_in_another_repository(store):
    """
    What a private repository taught cannot be written into another one's set.
    """
    with pytest.raises(EvidenceOfAnotherRepositoryError):
        store.of_repository(ANOTHER_REPOSITORY).replace_proposals(
            [criterion_proposal("units-are-typed")], []
        )


# %% confirming


@pytest.mark.parametrize("reach", CatalogueReach)
def test_a_confirmed_proposal_enters_only_the_set_the_owner_chose(store, reach):
    """
    The proposal leaves the proposals, and the other set stays as it was.
    """
    confirmed = store.confirm(REPOSITORY, "units-are-typed", reach, CONFIRMED_AT)

    repository_set = store.of_repository(REPOSITORY)
    expected = {
        CatalogueReach.GENERAL: ((confirmed,), ()),
        CatalogueReach.REPOSITORY: ((), (confirmed,)),
    }
    assert (
        store.general.criteria.entries,
        repository_set.criteria.entries,
    ) == expected[reach]
    assert confirmed.confirmed_at == CONFIRMED_AT
    assert repository_set.criterion_proposals == ()


def test_the_owners_own_wording_takes_the_place_of_the_proposed_question(store):
    """
    The owner may confirm a criterion by saying better what it asks.
    """
    confirmed = store.confirm(
        REPOSITORY,
        "units-are-typed",
        CatalogueReach.GENERAL,
        CONFIRMED_AT,
        question="Is every unit a type?",
    )

    assert confirmed.question == "Is every unit a type?"
    assert store.general.criteria.entries == (confirmed,)


def test_a_confirmed_decision_kind_enters_the_decision_kinds(store):
    """
    Decision kinds are confirmed the same way as criteria.
    """
    confirmed = store.confirm(
        REPOSITORY, "a-name", CatalogueReach.REPOSITORY, CONFIRMED_AT
    )

    repository_set = store.of_repository(REPOSITORY)
    assert repository_set.decision_kinds.entries == (confirmed,)
    assert repository_set.decision_kind_proposals == ()


def test_confirming_what_was_never_proposed_is_refused(store):
    """
    A misspelled name confirms nothing.
    """
    with pytest.raises(UnknownProposalError):
        store.confirm(REPOSITORY, "unknown", CatalogueReach.GENERAL, CONFIRMED_AT)


def test_confirming_a_name_twice_keeps_the_proposal(store):
    """
    A confirmed entry is never replaced, so the second proposal stays a proposal.
    """
    store.confirm(
        REPOSITORY, "units-are-typed", CatalogueReach.REPOSITORY, CONFIRMED_AT
    )
    again = criterion_proposal("units-are-typed")
    store.of_repository(REPOSITORY).replace_proposals([again], [])

    with pytest.raises(DuplicateEntryNameError):
        store.confirm(
            REPOSITORY, "units-are-typed", CatalogueReach.REPOSITORY, CONFIRMED_AT
        )

    assert store.of_repository(REPOSITORY).criterion_proposals == (again,)


# %% refusing


def test_a_refused_proposal_is_dropped_and_remembered(store):
    """
    The owner is not asked the same thing again.
    """
    [proposal] = store.of_repository(REPOSITORY).criterion_proposals
    refused = store.refuse(REPOSITORY, proposal.name, CONFIRMED_AT)
    assert store.of_repository(REPOSITORY).criterion_proposals == ()
    assert store.refused.read() == (refused,)
    assert store.answered_questions == {proposal.name: proposal.question}


# %% what several repositories taught


def test_what_holds_everywhere_is_kept_apart_from_what_one_repository_taught(store):
    """
    A repository's own criterion cites only that repository's comments, and what was
    proposed before is gone.
    """
    elsewhere = PullRequestReference(ANOTHER_REPOSITORY, 1).url
    links = [
        f"{elsewhere}#discussion_r1",
        f"{elsewhere}#discussion_r2",
        f"{pull_request().url}#discussion_r3",
    ]
    general = criterion_proposal("general", *links)
    of_one = criterion_proposal("of-one", *links, reach=CatalogueReach.REPOSITORY)
    store.replace_learned(
        LearnedProposals(
            (general, of_one),
            (),
            ReviewingHabits((), ConfirmationStatus.UNCONFIRMED),
        )
    )
    assert store.general.criterion_proposals == (general,)
    [kept] = store.of_repository(ANOTHER_REPOSITORY).criterion_proposals
    assert [link.web_url for link in kept.evidence] == links[:2]
    assert store.of_repository(REPOSITORY).criterion_proposals == ()


# %% where the store is


def test_a_store_inside_a_clone_is_refused(tmp_path):
    """
    Nothing learned can be committed by accident.
    """
    (tmp_path / ".git").mkdir()

    with pytest.raises(StoreInsideRepositoryError):
        JudgeStore(tmp_path / "notes" / "store")
