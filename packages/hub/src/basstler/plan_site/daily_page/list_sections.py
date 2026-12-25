"""
The documents of the owner's page that show the day's list: one for each entry, and one
for the list as a whole.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

from basstler.class_property import classproperty
from basstler.plan_site.daily_list import DailyListEntry, UnjudgedBenefit
from basstler.plan_site.daily_page.entry_reasons import EntryReasons
from basstler.plan_site.daily_page.facts import PageSection
from basstler.plan_site.daily_page.knowledge_sections import SettingsSection
from basstler.recommender.counted_work import CountedWork
from basstler.recommender.day_plan import HiddenReason
from basstler.recommender.owner_settings import ShareCounts
from basstler.recommender.new_ideas import BENEFICIARY_WORDS
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import (
    AreaShare,
    CountedReason,
    CountedWords,
    FactSource,
    FeedbackDocument,
    RecommendationDocument,
    ShareLine,
    ShownGoal,
    ShownStart,
    TodayDocument,
)
from basstler.recommender.page_export import LIST_DOCUMENT
from basstler.recommender.page_words import WORDS_BY_LEFT_OUT_REASON
from basstler.recommender.private_inputs import Beneficiary
from basstler.recommender.wording import CountedNoun, PlainDay
from basstler.recommender.work_state import WorkState

HELP_BY_BENEFICIARY: dict[Beneficiary, str] = {
    Beneficiary.DAILY_WORK: "work",
    Beneficiary.PHD: "phd",
    Beneficiary.RESEARCH: "research",
    Beneficiary.TOOLS: "tools",
}
"""
What the page calls each beneficiary.
"""

# %% the entries


@dataclass(frozen=True, kw_only=True)
class RecommendationsSection(PageSection):
    """
    The day's entries.
    """

    @classproperty
    def collection(cls) -> PageCollection:
        return PageCollection.RECOMMENDATIONS

    def kept_documents(self) -> dict[PageDocumentPath, dict[str, Any]]:
        """
        :meth:`PageSection.kept_documents`: the entries shown lately and those with an
        answer no file holds yet, which stand on no list of today any more.
        """
        unread = {
            answer.item
            for path, answer in self.facts.documents_in(
                collection=PageCollection.FEEDBACK, kind=FeedbackDocument
            ).items()
            if path not in self.facts.read_answers and not answer.undone
        }
        contents = self.facts.exported_in(collection=self.collection)
        return {
            path: (
                replace(entry, day=None).to_json()
                if entry.day == self.facts.day
                else contents[path]
            )
            for path, entry in self.facts.documents_in(
                collection=self.collection, kind=RecommendationDocument
            ).items()
            if path.identifier in unread
            or self._is_kept_since(last_day=self._last_day_of(path=path, entry=entry))
        }

    def _last_day_of(
        self, *, path: PageDocumentPath, entry: RecommendationDocument
    ) -> date:
        """
        :param path: An entry of the page.
        :param entry: What it holds.
        :return: The last day it was shown, today when nothing says.
        """
        known = self.facts.knowledge.shown.entry_by_id.get(path.identifier)
        if known is not None:
            return max(known.last_day, entry.day or known.last_day)
        return entry.day or self.facts.day

    def made_documents(
        self,
    ) -> Iterator[tuple[PageDocumentPath, RecommendationDocument]]:
        for entry in self.facts.daily_list.entries:
            yield (
                PageDocumentPath.of_work(collection=self.collection, work=entry.work),
                self._document_of(entry=entry),
            )

    def _document_of(self, *, entry: DailyListEntry) -> RecommendationDocument:
        """
        :param entry: An entry of the list.
        :return: The entry as the page shows it.
        """
        return RecommendationDocument(
            day=self.facts.day,
            order=entry.order,
            title=entry.title,
            area=self._area_text_of(entry=entry),
            effort=self._effort_text_of(entry=entry),
            minutes=entry.effort.minutes,
            task_kind=entry.task_kind,
            reasons=EntryReasons(facts=self.facts, entry=entry).shown,
            helps={
                HELP_BY_BENEFICIARY[beneficiary]: size
                for beneficiary, size in entry.helps.items()
            },
            start=ShownStart(
                url=self.shown_url(url=entry.page_url),
                command=entry.start_command,
                text=entry.first_step,
            ),
            details=self._details_of(entry=entry),
            goal=self._goal_of(entry=entry),
            work=entry.work,
            points_by_area=entry.points_by_area,
        )

    @staticmethod
    def _goal_of(*, entry: DailyListEntry) -> ShownGoal | None:
        """
        :param entry: An entry of the list.
        :return: What it is a step of, ``None`` when the owner aims at nothing with it.
        """
        if entry.goal is None:
            return None
        return ShownGoal(
            title=entry.goal.title,
            deadline=entry.goal.deadline,
            days_left=entry.goal.days_left,
            fits=entry.goal.fits,
        )

    def _area_text_of(self, *, entry: DailyListEntry) -> str:
        """
        :param entry: An entry of the list.
        :return: Its area, and whether only its plan gives it.
        """
        word = self.facts.areas.word_of(area_name=entry.focus_area_name)
        if entry.focus_area_name is None or entry.is_area_judged:
            return word
        return f"{word} (the plan's label)"

    def _effort_text_of(self, *, entry: DailyListEntry) -> str:
        """
        :param entry: An entry of the list.
        :return: How much of a day it takes, empty when its minutes say it.
        """
        points = entry.effort.points
        if entry.effort.minutes is not None:
            return ""
        if points is None:
            return "size not known"
        if points == 0:
            return "one click"
        budget = self.facts.settled_policy.daily_queue.maximum_point_budget_for_the_day
        return f"about {points} of a day's {budget} points"

    def _details_of(self, *, entry: DailyListEntry) -> str | None:
        """
        :param entry: An entry of the list.
        :return: What speaks against it and what is not known of it, ``None`` when
            nothing.
        """
        details = [
            f"Speaks against it: {reason.counter_argument}"
            for reason in entry.reasons
            if reason.counter_argument
        ]
        if entry.effort.points is None:
            details.append(
                "Nobody wrote down how big it is, so it counts as a piece of middle size."
            )
        task = self.facts.task_of(work=entry.work)
        if task is not None and task.observed_end is not None:
            details.append(f"It may be over already: {task.observed_end.proof_text}")
        if entry.state is WorkState.IDEA:
            unknown = [
                BENEFICIARY_WORDS[beneficiary]
                for beneficiary, size in entry.helps.items()
                if size == UnjudgedBenefit.UNKNOWN
            ]
            if unknown:
                details.append(f"Nobody knows whether it helps {' or '.join(unknown)}.")
        return " ".join(dict.fromkeys(details)) or None


# %% the list as a whole


@dataclass(frozen=True, kw_only=True)
class TodaySection(PageSection):
    """
    What the list leaves out, and what it was made from.
    """

    most_findings: int = 3
    """
    The most findings the page shows.
    """

    @classproperty
    def collection(cls) -> PageCollection:
        return PageCollection.TODAY

    def made_documents(self) -> Iterator[tuple[PageDocumentPath, TodayDocument]]:
        daily_list = self.facts.daily_list
        yield (
            LIST_DOCUMENT,
            TodayDocument(
                made_at=self.facts.made_at,
                day=self.facts.day,
                shown=daily_list.shown,
                total=daily_list.ready_or_waiting,
                hidden=self._hidden_reasons,
                note=self._note,
                footer=(
                    "This list is made anew every morning from your plans and your "
                    "answers."
                ),
                shares=tuple(self._shares()),
                share_counts=self._counted.counts,
                share_lines=tuple(self._share_lines()),
                counted=self._counted_words,
                sources=self._sources,
                findings=daily_list.plain_findings[: self.most_findings],
                states=daily_list.states,
            ),
        )

    @property
    def _hidden_reasons(self) -> tuple[CountedReason, ...]:
        """
        How much work could not be listed, the most common reason first; the page counts
        what only had no place today itself.
        """
        hidden = [
            CountedReason(reason=WORDS_BY_LEFT_OUT_REASON[reason], count=count)
            for reason, count in self.facts.daily_list.hidden.items()
            if reason is not HiddenReason.RANKED_LOWER
        ]
        return tuple(sorted(hidden, key=lambda counted: counted.count, reverse=True))

    @property
    def _note(self) -> str:
        """
        How old the plans are and how much the owner still has to confirm, short enough
        for the page's first lines.
        """
        ranked_on = PlainDay(
            named_day=self.facts.ranked_at.date(), day=self.facts.day
        ).text
        confirmation_note = SettingsSection(facts=self.facts).confirmation_note
        return f"Made from your plans as of {ranked_on}. {confirmation_note}".strip()

    def _shares(self) -> Iterator[AreaShare]:
        """
        :return: The points of the week of each area that has a share to keep or took
            some, today's still to come.
        """
        ledger = self.facts.ledger
        for area_name in self.facts.settled_policy.focus_area_names:
            done_points = ledger.points_of(area_name=area_name)
            planned_points = sum(
                entry.points_by_area.get(area_name, 0)
                for entry in self.facts.daily_list.entries
                if entry.question is None
            )
            target = ledger.target_of(area_name=area_name)
            if target is None and done_points + planned_points == 0:
                continue
            yield AreaShare(
                area=self.facts.areas.word_of(area_name=area_name),
                done=done_points,
                planned=planned_points,
                least=ledger.least_points_of(area_name=area_name) or None,
                most=ledger.most_points_of(area_name=area_name),
            )

    @property
    def _counted(self) -> CountedWork:
        """
        The work of every week, counted both ways.
        """
        return self.facts.goal_review.counted

    def _share_lines(self) -> Iterator[ShareLine]:
        """
        :return: The week counted each way, the way the limits use first; that of the
            merged work names what was left out of it.
        """
        titles = {
            ShareCounts.MY_TIME: "What you did yourself this week",
            ShareCounts.LANDED_WORK: "Merged this week, also by sessions alone",
        }
        left_out_count = self.facts.goal_review.finished.merges_of_others_since(
            first_day=self.facts.monday
        )
        for counts in sorted(titles, key=lambda counts: counts != self._counted.counts):
            points = self._counted.points_by_area(
                counts=counts, first_day=self.facts.monday, last_day=self.facts.day
            )
            amounts = ", ".join(
                f"{CountedNoun(count=round(amount, 1), singular='point').text} for "
                f"{self.facts.areas.word_of(area_name=area_name)}"
                for area_name, amount in points.most_common()
            )
            sentences = [f"{titles[counts]}: {amounts or 'nothing known yet'}."]
            if counts is ShareCounts.LANDED_WORK and left_out_count > 0:
                left_out = CountedNoun(
                    count=left_out_count, singular="merged pull request"
                ).text
                sentences.append(f"Not in it: {left_out} without a commit of yours.")
            if counts is self._counted.counts:
                sentences.append("The limits use this number.")
            yield ShareLine(counts=counts, text=" ".join(sentences))

    @property
    def _counted_words(self) -> tuple[CountedWords, ...]:
        """
        What the owner did this week, the latest first.
        """
        this_week = [
            piece
            for piece in self._counted.own_time
            if self.facts.monday <= piece.done.day <= self.facts.day
        ]
        return tuple(
            CountedWords(
                day=piece.done.day,
                area=self.facts.areas.word_of(area_name=piece.done.focus_area_name),
                points=piece.done.points,
                origin=piece.origin,
                text=piece.text,
            )
            for piece in sorted(
                this_week, key=lambda piece: piece.done.day, reverse=True
            )
        )

    @property
    def _sources(self) -> tuple[FactSource, ...]:
        """
        Where the facts come from, the plans first.
        """
        return (
            FactSource(name="Your plans", read_at=self.facts.ranked_at),
            *(
                FactSource(name=source.name, read_at=source.read_at)
                for source in self.facts.knowledge.observations.sources
            ),
        )
