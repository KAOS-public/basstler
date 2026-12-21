"""
Tests for review_judge/gates.py: a gate is proposed for a criterion the judge knows.
"""

from __future__ import annotations

import pytest

from basstler.review_judge.backtest import brief_without_learning
from basstler.review_judge.exceptions import UnknownAnswerReferenceError
from basstler.review_judge.gates import (
    GateForm,
    GateProposal,
    GateProposals,
    GateProposer,
)

from .scripted_model import ScriptedModel

BRIEF = brief_without_learning()
"""
A brief with one criterion.
"""


def gate(criterion: str) -> GateProposal:
    """
    :param criterion: The criterion it asks.
    :return: A gate proposed for it.
    """
    return GateProposal(
        criterion=criterion,
        form=GateForm.RULE,
        detects="a field named after a unit",
        leaves_to_the_judge="nothing",
        before="seconds: int",
        after="wait: timedelta",
        already_checked_by=None,
    )


def test_the_gates_are_proposed_with_the_projects_rules_in_view():
    """
    What a script checks already is told to the model, so it can say so.
    """
    proposed = gate(BRIEF.criteria[0].name)
    model = ScriptedModel([GateProposals((proposed,))])

    assert GateProposer(model).propose(BRIEF, "Use timedelta") == (proposed,)
    assert "Use timedelta" in model.questions[0].material


def test_a_gate_for_an_unknown_criterion_is_refused():
    """
    Every gate says which of the owner's criteria it asks.
    """
    model = ScriptedModel([GateProposals((gate("invented"),))])

    with pytest.raises(UnknownAnswerReferenceError):
        GateProposer(model).propose(BRIEF, "")
