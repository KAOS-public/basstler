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
from basstler.recommender.new_ideas import BENEFICIARY_WORDS, IdeaAdmission
from basstler.recommender.page_documents import ShownReason
from basstler.recommender.page_words import PLAIN_SIZES
from basstler.recommender.counted_needs import ReviewLinkCertainty
from basstler.recommender.phd_work import BelongsToGoal, NeededFirst
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitSize,
    EvidenceBasis,
    NeedStrength,
)
from basstler.recommender.wording import CountedNoun, DueDay, PlainDay, QuotedWords
from basstler.recommender.work_reference import WorkReferenceText
from basstler.recommender.work_state import WorkState


class UnknownBasis(StrEnum):
    """
    What stands where a reason rests on nothing known.
    """

    UNKNOWN = "unknown"
    """
    The page then says that nobody knows how sure it is.
    """


TEXT_BY_LISTING_REASON: dict[ListingReason, str] = {
    ListingReason.NEXT_GOAL: "One place a day keeps the goal after the first moving.",
    ListingReason.HALF_FINISHED: "You began it, and this brings it closer to its end.",
    ListingReason.IDEA_ADMITTED: IdeaAdmission.PIECE_ENDED,
    ListingReason.ABOUT_EXISTING_WORK: IdeaAdmission.ABOUT_EXISTING_WORK,
    ListingReason.IDEAS_ONLY: IdeaAdmission.DAY_IS_EMPTY,
}
"""
Why the list took an entry, where the reason needs no number.
"""

TEXT_BY_NEED_STRENGTH: dict[NeedStrength, str] = {
    NeedStrength.BLOCKED: "you could not go on without it",
    NeedStrength.WOULD_HAVE_HELPED: "it would have helped",
}
"""
How the owner's answer that they needed an entry reads, for the answers that say so.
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

    repeated_texts: frozenset[str] = frozenset()
    """
    What other entries of the list say too.
    """

    most_reasons: int = 2
    """
    How many reasons an entry shows.
    """

    most_told_words: int = 30
    """
    How many words of an answer about needing the entry are quoted.
    """

    @property
    def shown(self) -> tuple[ShownReason, ...]:
        """
        The reasons that set the entry apart, one other entries give too only where it
        has no other.
        """
        reasons = self.by_text
        own = [
            reason
            for text, reason in reasons.items()
            if text not in self.repeated_texts
        ]
        if own:
            return tuple(own[: self.most_reasons])
        if reasons:
            return tuple(reasons.values())[:1]
        return (
            ShownReason(
                text="Nothing says yet why it matters.", basis=UnknownBasis.UNKNOWN
            ),
        )

    @property
    def by_text(self) -> dict[str, ShownReason]:
        """
        Every reason once by what it says, the one that says most of this entry first.
        """
        return {
            reason.text: reason
            for reason in (
                *self._priority_reasons(),
                *self._told_reasons(),
                *self._waiting_reasons(),
                *self._find_out_reasons(),
                *self._return_reasons(),
                *self._deadline_reasons(),
                *self._goal_work_reasons(),
                *self._need_reasons(),
                *self._benefit_reasons(),
                *self._phd_reasons(),
                *self._named_day_reasons(),
                *self._review_reasons(),
                *self._preference_reasons(),
                *self._listing_reasons(),
            )
        }

    @property
    def _task(self) -> AssessedTask | None:
        """
        What is known of the entry's work, ``None`` when no plan, issue or file has it.
        """
        return self.facts.task_of(work=self.entry.work)

    def _priority_reasons(self) -> Iterator[ShownReason]:
        """
        :return: Whose issue it is, where that goes before all other work.
        """
        if self._task is not None and self._task.priority_issue is not None:
            yield ShownReason(
                text=self._task.priority_issue.reason,
                basis=EvidenceBasis.MEASURED,
            )

    def _told_reasons(self) -> Iterator[ShownReason]:
        """
        :return: What the owner last answered about needing it, in their own words.
        """
        for need in () if self._task is None else self._task.needs_told[:1]:
            words = need.instead or need.doing
            if words and need.strength in TEXT_BY_NEED_STRENGTH:
                told_day = PlainDay(named_day=need.day, day=self.facts.day).text
                quoted = QuotedWords(words=words, most_words=self.most_told_words)
                yield ShownReason(
                    text=(
                        f"You said on {told_day} that "
                        f"{TEXT_BY_NEED_STRENGTH[need.strength]}: "
                        f"{quoted.text}"
                    ),
                    basis=EvidenceBasis.ONCE,
                )

    def _waiting_reasons(self) -> Iterator[ShownReason]:
        """
        :return: The work the owner put off until this is over.
        """
        for title in () if self._task is None else self._task.titles_waiting:
            yield ShownReason(
                text=f"You said \u201c{title}\u201d waits for it.",
                basis=EvidenceBasis.OPINION,
            )

    def _find_out_reasons(self) -> Iterator[ShownReason]:
        """
        :return: Why an entry asks its question.
        """
        if self.entry.question is not None:
            yield ShownReason(
                text="Nobody knows yet whom it helps.",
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

    def _goal_work_reasons(self) -> Iterator[ShownReason]:
        """
        :return: The work of a goal that cannot start before it, unless its day is told or
            the owner put it off until this is over.
        """
        if (
            self._task is not None
            and self._task.goal_work_waiting is not None
            and self._task.freed_work is None
            and self._task.goal_work_waiting not in self._task.titles_waiting
        ):
            yield ShownReason(
                text=(
                    f"\u201c{self._task.goal_work_waiting}\u201d cannot start before it."
                ),
                basis=EvidenceBasis.MEASURED,
            )

    def _named_day_reasons(self) -> Iterator[ShownReason]:
        """
        :return: The next day a sentence of its plan names, which nobody confirmed.
        """
        observed = self.facts.knowledge.observations.work_by_name.get(
            WorkReferenceText().caseless_name_of(reference=self.entry.work)
        )
        if observed is None:
            return
        for named in observed.dates:
            if named.day >= self.facts.day:
                day_text = PlainDay(named_day=named.day, day=self.facts.day).text
                yield ShownReason(
                    text=f"The plan names {day_text}: \u201c{named.text}\u201d",
                    basis=UnknownBasis.UNKNOWN,
                    url=PageSection.shown_url(url=named.url),
                )
                return

    def _benefit_reasons(self) -> Iterator[ShownReason]:
        """
        :return: What was judged of its use, the greatest first and naming whom it helps
            when the work is a new idea; a decision or a review about work that exists
            is none.
        """
        is_new_idea = self.entry.state is WorkState.IDEA and not (
            self._task is not None and self._task.is_about_existing_work
        )
        benefits = [
            reason
            for reason in self.entry.reasons
            if isinstance(reason.feature, Beneficiary)
            and self.entry.helps[reason.feature] != BenefitSize.NONE
        ]
        for place, reason in enumerate(benefits):
            introduction = ""
            if is_new_idea and place == 0:
                introduction = (
                    "A new idea, chosen because it helps "
                    f"{BENEFICIARY_WORDS[reason.feature]} "
                    f"{PLAIN_SIZES[self.entry.helps[reason.feature]]}. "
                )
            yield ShownReason(
                text=f"{introduction}{reason.explanation}",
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

    def _review_reasons(self) -> Iterator[ShownReason]:
        """
        :return: That the owner wrote it down in a review as an idea, which is no sign
            of a problem.
        """
        reviewed = self.facts.knowledge.reviewed_works.by_work_name.get(
            WorkReferenceText().caseless_name_of(reference=self.entry.work)
        )
        if reviewed is None or not reviewed.is_noted_idea:
            return
        is_sure = reviewed.certainty is ReviewLinkCertainty.SURE
        yield ShownReason(
            text=(
                f"{'It' if is_sure else 'Maybe it'} began as an idea you wrote in a "
                "review, not as a problem you met."
            ),
            basis=EvidenceBasis.ONCE if is_sure else UnknownBasis.UNKNOWN,
            url=PageSection.shown_url(url=reviewed.comment_urls[0]),
        )

    def _phd_reasons(self) -> Iterator[ShownReason]:
        """
        :return: Why it counts for the PhD, without what the entry says of its goal.
        """
        if self._task is None:
            return
        problem = self.facts.knowledge.phd_problem
        for reason in self._task.phd_reasons:
            if isinstance(reason, BelongsToGoal) or (
                isinstance(reason, NeededFirst)
                and reason.waiting_title == self._task.goal_work_waiting
            ):
                continue
            yield ShownReason(
                text=reason.plain_text(problem=problem), basis=reason.basis
            )

    def _listing_reasons(self) -> Iterator[ShownReason]:
        """
        :return: What made the list take it before work that helps more, if anything; the
            shares of the week are shown on their own.
        """
        area_name = self.entry.focus_area_name
        text = TEXT_BY_LISTING_REASON.get(self.entry.listed_because)
        if self.entry.listed_because is ListingReason.AREA_WAITED_LONGEST:
            waited = CountedNoun(
                count=self.facts.ledger.days_waited_by(area_name=area_name),
                singular="day",
            ).text
            word = self.facts.areas.word_of(area_name=area_name)
            text = f"Nothing was finished for {word} in {waited}."
        if text is not None:
            yield ShownReason(text=text, basis=EvidenceBasis.MEASURED)

    def _return_reasons(self) -> Iterator[ShownReason]:
        """
        :return: That it stands on the list again after a rest.
        """
        rest = self.facts.knowledge.last_rest_of(
            work_name=WorkReferenceText().caseless_name_of(reference=self.entry.work),
            day=self.facts.day,
        )
        if rest is None:
            return
        days = CountedNoun(count=rest.shown_day_count, singular="day").text
        yield ShownReason(
            text=f"It is back: it was shown on {days} without an answer from you.",
            basis=EvidenceBasis.MEASURED,
        )

    def _preference_reasons(self) -> Iterator[ShownReason]:
        """
        :return: That the owner asked for more or less of it.
        """
        for reason in self.entry.reasons:
            if reason.feature is WorkFeature.PREFERENCE:
                yield ShownReason(text=reason.explanation, basis=EvidenceBasis.OPINION)
