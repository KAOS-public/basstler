"""
Proposing checks, tests and fixes that ask a criterion without a judge.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from pydantic import ConfigDict

from basstler.json_model import ValidatedJSONModel
from basstler.review_judge.exceptions import UnknownAnswerReferenceError
from basstler.review_judge.judging import JudgeBrief
from basstler.review_judge.language_model import LanguageModel, ModelQuestion
from basstler.review_judge.prompts import JudgeTemplate


class GateForm(StrEnum):
    """
    What asks a criterion in place of a judge.
    """

    RULE = "rule"
    """
    A check of the source that reports the place.
    """

    TEST = "test"
    """
    A test that runs the code.
    """

    FIX = "fix"
    """
    A check whose every report has one correct replacement a script makes.
    """


class GateProposal(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    A check, test or fix proposed for one criterion; the owner decides whether it is
    built.
    """

    criterion: str
    """
    The criterion's name.
    """

    form: GateForm
    """
    What asks it.
    """

    detects: str
    """
    What it reports.
    """

    leaves_to_the_judge: str
    """
    The part of the criterion it does not decide.
    """

    before: str
    """
    An example it reports.
    """

    after: str
    """
    The example once corrected.
    """

    already_checked_by: str | None
    """
    The project's rule that covers part of it already, ``None`` when none does.
    """


class GateProposals(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    Every gate proposed.
    """

    gates: tuple[GateProposal, ...]
    """
    The gates, those that would have spared the owner most comments first.
    """


@dataclass(frozen=True)
class GateProposer:
    """
    Looks for the criteria a script could ask.
    """

    model: LanguageModel
    """
    Drafts the gates.
    """

    def propose(self, brief: JudgeBrief, rules: str) -> tuple[GateProposal, ...]:
        """
        :param brief: The criteria to look at.
        :param rules: The project's written rules, empty when it has none.
        :return: The gates it proposes.
        :raises UnknownAnswerReferenceError: If a gate names no criterion of *brief*.
        """
        proposed = self.model.answer(
            ModelQuestion(
                f"proposing gates for {len(brief.criteria)} criteria",
                JudgeTemplate.GATE_INSTRUCTIONS.render(),
                JudgeTemplate.GATE_MATERIAL.render(brief=brief, rules=rules),
                GateProposals,
            )
        ).gates
        known = {criterion.name for criterion in brief.criteria}
        for gate in proposed:
            if gate.criterion not in known:
                raise UnknownAnswerReferenceError(gate.criterion, "criterion")
        return proposed
