"""
Tests for review_judge/learning.py: every proposal is unconfirmed and cites comments the
owner wrote.
"""

from __future__ import annotations

import pytest

from basstler.review_criteria.decision_kinds import Decider
from basstler.review_criteria.exceptions import DuplicateEntryNameError
from basstler.review_judge.exceptions import UnknownAnswerReferenceError
from basstler.review_judge.learning import (
    CatalogueDraft,
    CatalogueLearner,
    CriterionDraft,
    DecisionKindDraft,
)
from basstler.review_judge.owner_comments import OwnerCommentReader
from basstler.review_judge.proposals import CatalogueReach, ConfirmationStatus

from .samples import OWNER, record, thread
from .scripted_model import ScriptedModel

COMMENTS = OwnerCommentReader(OWNER).comments_of(
    record(
        thread(10, (OWNER, "timedelta?"), (OWNER, "as longest_wait does")),
        thread(20, (OWNER, "why is this public?")),
    )
)
"""
Two points the owner raised.
"""


def criterion_draft(name: str, *numbers: int) -> CriterionDraft:
    """
    :param name: The criterion's name.
    :param numbers: The comments it cites.
    :return: A criterion as a model drafts it.
    """
    return CriterionDraft(
        name=name,
        proposed_reach=CatalogueReach.GENERAL,
        comment_numbers=numbers,
        question="Does a duration have a type of its own?",
        passes_when="no number stands for a duration",
        applies_when="the change adds a field",
    )


def test_each_draft_becomes_a_proposal_citing_the_comments_it_names():
    """
    The numbers the model gives become links, each comment cited once.
    """
    model = ScriptedModel(
        [
            CatalogueDraft(
                criteria=(criterion_draft("typed-durations", 1, 1),),
                decision_kinds=(
                    DecisionKindDraft(
                        name="public-interface",
                        proposed_reach=CatalogueReach.REPOSITORY,
                        comment_numbers=(2,),
                        recognised_by="does a user come to depend on it?",
                    ),
                ),
                habits=("Marks every place.",),
            )
        ]
    )

    learned = CatalogueLearner(model).learn(COMMENTS)

    [criterion] = learned.criteria
    [kind] = learned.decision_kinds
    assert criterion.evidence == (COMMENTS[0].link,)
    assert kind.evidence == (COMMENTS[1].link,)
    assert kind.settled_by is Decider.OWNER
    assert learned.habits.statements == ("Marks every place.",)
    assert {criterion.status, kind.status, learned.habits.status} == {
        ConfirmationStatus.UNCONFIRMED
    }


def test_a_comment_nothing_was_learned_from_is_listed():
    """
    A concern the model left out is shown to the owner rather than lost.
    """
    model = ScriptedModel(
        [
            CatalogueDraft(
                criteria=(criterion_draft("typed-durations", 1),),
                decision_kinds=(),
                habits=(),
            )
        ]
    )

    learned = CatalogueLearner(model).learn(COMMENTS)

    assert learned.without_lesson(COMMENTS) == [COMMENTS[1].link]


def test_the_model_reads_the_owners_words_and_the_confirmed_names():
    """
    What the owner wrote is material, and what the owner confirmed is not asked again.
    """
    model = ScriptedModel([CatalogueDraft(criteria=(), decision_kinds=(), habits=())])

    CatalogueLearner(model).learn(COMMENTS, ["default-falls-safe"])

    [question] = model.questions
    for text in ("timedelta?", "as longest_wait does", "why is this public?"):
        assert text in question.material
        assert text not in question.instructions
    assert "default-falls-safe" in question.instructions


@pytest.mark.parametrize("number", [0, 3])
def test_a_draft_citing_a_comment_it_was_not_shown_is_refused(number):
    """
    Evidence is never invented.
    """
    model = ScriptedModel(
        [
            CatalogueDraft(
                criteria=(criterion_draft("typed-durations", number),),
                decision_kinds=(),
                habits=(),
            )
        ]
    )

    with pytest.raises(UnknownAnswerReferenceError):
        CatalogueLearner(model).learn(COMMENTS)


def test_two_drafts_of_one_name_are_refused():
    """
    A prediction names its criterion, so a name must tell which one.
    """
    model = ScriptedModel(
        [
            CatalogueDraft(
                criteria=(
                    criterion_draft("typed-durations", 1),
                    criterion_draft("typed-durations", 2),
                ),
                decision_kinds=(),
                habits=(),
            )
        ]
    )

    with pytest.raises(DuplicateEntryNameError):
        CatalogueLearner(model).learn(COMMENTS)
