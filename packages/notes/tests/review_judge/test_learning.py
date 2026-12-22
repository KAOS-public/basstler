"""
Tests for review_judge/learning.py: every proposal is unconfirmed and cites comments the
owner wrote.
"""

from __future__ import annotations

import pytest

from basstler.review_criteria.decision_kinds import Decider
from basstler.review_criteria.evidence import CommentLink
from basstler.review_criteria.exceptions import DuplicateEntryNameError
from basstler.review_judge.exceptions import UnknownAnswerReferenceError
from basstler.review_judge.learning import (
    CatalogueDraft,
    CatalogueLearner,
    CriterionDraft,
    DecisionKindDraft,
)
from basstler.review_judge.proposals import CatalogueReach, ConfirmationStatus

from .samples import concern, pull_request
from .scripted_model import ScriptedModel

CONCERNS = [
    concern(CommentLink.from_url(f"{pull_request().url}#discussion_r{number}"), text)
    for number, text in (
        (5, None),
        (10, "A duration has a type."),
        (20, "Nothing is public without a reason."),
    )
]
"""
One comment holding no concern, and two that hold one.
"""

STATED = CONCERNS[1:]
"""
The concerns a model is shown, numbered from one.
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
        concern_numbers=numbers,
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
                        concern_numbers=(2,),
                        recognised_by="does a user come to depend on it?",
                    ),
                ),
                habits=("Marks every place.",),
            )
        ]
    )

    learned = CatalogueLearner(model).learn(CONCERNS)

    [criterion] = learned.criteria
    [kind] = learned.decision_kinds
    assert criterion.evidence == (STATED[0].comment,)
    assert kind.evidence == (STATED[1].comment,)
    assert kind.settled_by is Decider.OWNER
    assert learned.habits.statements == ("Marks every place.",)
    assert {criterion.status, kind.status, learned.habits.status} == {
        ConfirmationStatus.UNCONFIRMED
    }


def test_the_model_reads_the_concerns_and_the_questions_already_answered():
    """
    What the owner wrote is material, and what the owner answered is not asked again.
    """
    model = ScriptedModel([CatalogueDraft(criteria=(), decision_kinds=(), habits=())])
    CatalogueLearner(model).learn(CONCERNS, {"default-falls-safe": "Is it safe?"})
    [question] = model.questions
    for stated in STATED:
        assert stated.concern in question.material
        assert stated.concern not in question.instructions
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
        CatalogueLearner(model).learn(CONCERNS)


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
        CatalogueLearner(model).learn(CONCERNS)
