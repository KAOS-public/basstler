"""
When a day's list may offer work nobody began and nothing aims at, and why it offers one
piece of it and not another.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.benefit_order import FeatureContribution
from basstler.recommender.owner_settings import NewWorkRule
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitSize,
    EvidenceBasis,
    SetAsideReason,
)
from basstler.recommender.wording import CountedNoun, FullDay

# %% how many

ENDED_STATES = (
    SetAsideReason.FINISHED,
    SetAsideReason.DONE_ELSEWHERE,
    SetAsideReason.SUPERSEDED,
)
"""
What becomes of work that needs nobody any more; put off or handed over is no end.
"""


@dataclass(frozen=True, kw_only=True)
class NewIdeaAllowance:
    """
    How many new ideas the owner's rule lets in.
    """

    rule: NewWorkRule
    """
    The rule.
    """

    knowledge: OwnerKnowledge
    """
    What the owner's private inputs say of ended and begun work.
    """

    @property
    def last_idea_begun_on(self) -> date | None:
        """
        The last day work was begun that nothing aims at, ``None`` when nothing says.
        """
        aims = self.knowledge.aims
        return max(
            (
                observed.started_on
                for work_name, observed in self.knowledge.observations.work_by_name.items()
                if observed.started_on is not None
                and not aims.was_ever_aimed(work_name=work_name)
            ),
            default=None,
        )

    @property
    def ended_on_by_work_name(self) -> dict[str, date]:
        """
        The day each piece of work was brought to an end: seen to be over, done by the
        owner, or closed with a sentence on what they learned.
        """
        aims = self.knowledge.aims
        return {
            **{
                work_name: end.seen_at
                for work_name in self.knowledge.observations.work_by_name
                if (end := aims.certain_end_of(work_name=work_name)) is not None
                and end.state in ENDED_STATES
            },
            **self.knowledge.done_day_by_work_name,
            **{
                work_name: verdict.given_at.date()
                for work_name, verdict in self.knowledge.verdicts.by_work_name.items()
                if verdict.text is not None
            },
        }

    @property
    def count(self) -> int | None:
        """
        How many ideas may come in, ``None`` for as many as there are.
        """
        if self.rule is NewWorkRule.FREE:
            return None
        if self.rule is NewWorkRule.GOALS_ONLY:
            return 0
        begun_on = self.last_idea_begun_on
        return sum(
            begun_on is None or ended_on >= begun_on
            for ended_on in self.ended_on_by_work_name.values()
        )


# %% why this one


class IdeaAdmission(StrEnum):
    """
    Why the list offers a new idea at all, in one sentence.
    """

    PIECE_ENDED = "You brought something to an end, which makes room for one new idea."
    FREE = "It helps more than the work that is already begun."
    ABOUT_EXISTING_WORK = "It is a decision or a review about work that exists already."
    AREA_HAS_NOTHING_ELSE = "Its area is due, and nothing of it that is aimed at or begun can be done today."
    DAY_IS_EMPTY = "Nothing you aim at and nothing you began can be done today."


BASIS_WORDS: dict[EvidenceBasis, str] = {
    EvidenceBasis.MEASURED: "this was measured",
    EvidenceBasis.REPEATED: "this was met more than once",
    EvidenceBasis.ONCE: "this was met once",
    EvidenceBasis.OPINION: "this is an opinion",
}
"""
How a sentence says what a benefit rests on.
"""

BENEFICIARY_WORDS: dict[Beneficiary, str] = {
    Beneficiary.DAILY_WORK: "your daily work",
    Beneficiary.PHD: "your PhD",
    Beneficiary.RESEARCH: "other people's research",
    Beneficiary.TOOLS: "your tools",
}
"""
How a sentence names each part of the owner's life.
"""


@dataclass(frozen=True, kw_only=True)
class NewIdeaCase:
    """
    What speaks for offering one idea rather than another.
    """

    task: AssessedTask
    """
    The idea.
    """

    admission: IdeaAdmission
    """
    Why a new idea is offered at all.
    """

    contributions: tuple[FeatureContribution, ...]
    """
    What moves it in the benefit order, furthest first.
    """

    @property
    def strongest_benefit(self) -> FeatureContribution | None:
        """
        What helps most of what it was judged to help, ``None`` without any.
        """
        return next(
            (
                contribution
                for contribution in self.contributions
                if contribution.feature in Beneficiary and contribution.amount > 0
            ),
            None,
        )

    def sentences(self) -> Iterator[str]:
        """
        :return: Why an idea at all, why this one, whom it helps, its day if it has one,
            and what nobody knows.
        """
        yield self.admission
        strongest = self.strongest_benefit
        if strongest is not None:
            yield (
                "This one comes before other ideas because of this: "
                f"{strongest.explanation.rstrip('.')} ({BASIS_WORDS[strongest.basis]})."
            )
        sizes = self.task.sizes_by_beneficiary
        helped = [
            BENEFICIARY_WORDS[beneficiary]
            for beneficiary, size in sizes.items()
            if size not in (None, BenefitSize.NONE)
        ]
        if helped:
            yield f"It helps {' and '.join(helped)}."
        if self.task.deadline is not None:
            yield f"It has to be ready by {FullDay(day=self.task.deadline).text}."
        unknown = [
            BENEFICIARY_WORDS[beneficiary]
            for beneficiary, size in sizes.items()
            if size is None
        ]
        if unknown:
            yield f"Nobody knows whether it helps {' or '.join(unknown)}."
        if not self.task.is_effort_known:
            points = CountedNoun(count=self.task.ledger_points, singular="point").text
            yield f"Nobody knows how large it is; it counts as {points}."
