"""
Why an entry is on the day's list, as its owner reads it: what was judged and what was
met, never praise made up for it.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum

from basstler.plan_site.daily_list import DailyListEntry
from basstler.plan_site.daily_page.facts import PageFacts, PageSection
from basstler.recommender.assessed_task import AssessedTask
from basstler.recommender.benefit_order import WorkFeature
from basstler.recommender.day_plan import ListingReason
from basstler.recommender.page_documents import ShownReason
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitSize,
    EvidenceBasis,
)
from basstler.recommender.wording import CountedNoun, DueDay, PlainDay


class UnknownBasis(StrEnum):
    """
    What stands where a reason rests on nothing known.
    """

    UNKNOWN = "unknown"
    """
    The page then says that nobody knows how sure it is.
    """


@dataclass(frozen=True, kw_only=True)
class EntryReasons:
    """
    The reasons of one entry.
    """

    facts: PageFacts
    """
    What the morning knows.
    """

    entry: DailyListEntry
    """
    The entry.
    """

    @property
    def shown(self) -> tuple[ShownReason, ...]:
        """
        Each reason once, the one the page shows unfolded first.
        """
        reasons = {
            reason.text: reason
            for reason in (
                *self._find_out_reasons(),
                *self._deadline_reasons(),
                *self._benefit_reasons(),
                *self._need_reasons(),
                *self._phd_reasons(),
                *self._listing_reasons(),
                *self._preference_reasons(),
            )
        }
        if reasons:
            return tuple(reasons.values())
        return (
            ShownReason(
                text="Nothing says yet why it matters.", basis=UnknownBasis.UNKNOWN
            ),
        )

    @property
    def _task(self) -> AssessedTask | None:
        """
        What is known of the entry's work, ``None`` when no plan, issue or file has it.
        """
        return self.facts.task_of(work=self.entry.work)

    def _find_out_reasons(self) -> Iterator[ShownReason]:
        """
        :return: The question that settles whether the work is worth doing, for an entry
            listed to find that out.
        """
        if self.entry.question is not None:
            yield ShownReason(
                text=f"Nobody knows yet whom it helps. {self.entry.question}",
                basis=UnknownBasis.UNKNOWN,
            )

    def _deadline_reasons(self) -> Iterator[ShownReason]:
        """
        :return: A day that is near, its own or that of work waiting for it.
        """
        if self._task is None:
            return
        own_deadline = self._task.own_deadline
        if own_deadline is not None:
            due = DueDay(deadline=own_deadline, day=self.facts.day).plain_text
            yield ShownReason(text=f"It {due}.", basis=EvidenceBasis.MEASURED)
        freed_work = self._task.freed_work
        if freed_work is not None:
            due = DueDay(deadline=freed_work.deadline, day=self.facts.day).plain_text
            yield ShownReason(
                text=f"\u201c{freed_work.title}\u201d waits for it and {due}.",
                basis=EvidenceBasis.MEASURED,
            )

    def _benefit_reasons(self) -> Iterator[ShownReason]:
        """
        :return: What was judged of its use, the greatest first.
        """
        for reason in self.entry.reasons:
            is_benefit = isinstance(reason.feature, Beneficiary)
            if is_benefit and self.entry.helps[reason.feature] != BenefitSize.NONE:
                yield ShownReason(
                    text=reason.explanation,
                    basis=reason.basis,
                    url=PageSection.shown_url(url=reason.evidence_url),
                )

    def _need_reasons(self) -> Iterator[ShownReason]:
        """
        :return: On how many days what it solves stopped the owner's work.
        """
        if self._task is None or not self._task.blocked_days:
            return
        last_day, *_ = days = tuple(self._task.blocked_days)
        last_day_text = PlainDay(named_day=last_day, day=self.facts.day).text
        if len(days) == 1:
            text = f"What it solves stopped your work on {last_day_text}."
            basis = EvidenceBasis.ONCE
        else:
            text = (
                f"What it solves stopped your work on {len(days)} days, last on "
                f"{last_day_text}."
            )
            basis = EvidenceBasis.REPEATED
        yield ShownReason(text=text, basis=basis)

    def _phd_reasons(self) -> Iterator[ShownReason]:
        """
        :return: Each question of the PhD it serves, and why.
        """
        if self._task is None:
            return
        parts = self.facts.knowledge.phd_problem.part_by_identifier
        for served in self._task.served_parts:
            if served.part in parts:
                yield ShownReason(
                    text=(
                        "It serves this question of your PhD: "
                        f"\u201c{parts[served.part].question}\u201d {served.reason}"
                    ),
                    basis=served.basis,
                )

    def _listing_reasons(self) -> Iterator[ShownReason]:
        """
        :return: What made the list take it before work that helps more, if anything.
        """
        area_name = self.entry.focus_area_name
        ledger = self.facts.ledger
        word = self.facts.areas.word_of(area_name=area_name)
        text = None
        if self.entry.listed_because is ListingReason.AREA_BEHIND_LEAST_SHARE:
            text = (
                f"{word} has {ledger.points_of(area_name=area_name):g} of the "
                f"{ledger.least_points_of(area_name=area_name):g} points it should have "
                "this week."
            )
        if self.entry.listed_because is ListingReason.AREA_WAITED_LONGEST:
            waited = CountedNoun(
                count=ledger.days_waited_by(area_name=area_name), singular="day"
            ).text
            text = f"Nothing was finished for {word} in {waited}."
        if text is not None:
            yield ShownReason(text=text, basis=EvidenceBasis.MEASURED)

    def _preference_reasons(self) -> Iterator[ShownReason]:
        """
        :return: That the owner asked for more or less of it.
        """
        for reason in self.entry.reasons:
            if reason.feature is WorkFeature.PREFERENCE:
                yield ShownReason(text=reason.explanation, basis=EvidenceBasis.OPINION)
