"""
The documents of the owner's page that show the day's list: one for each entry, and one
for the list as a whole.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import date
from functools import cached_property
from typing import Any

from basstler.class_property import classproperty
from basstler.plan_site.daily_list import DailyListEntry, UnjudgedBenefit
from basstler.plan_site.daily_page.entry_reasons import EntryReasons
from basstler.plan_site.daily_page.facts import PageSection
from basstler.plan_site.daily_page.knowledge_sections import SettingsSection
from basstler.plan_site.daily_page.work_links import WorkLinks
from basstler.recommender.absence import AbsenceReason
from basstler.recommender.counted_needs import ReviewedWork
from basstler.recommender.counted_work import CountedWork
from basstler.recommender.day_plan import HiddenReason, LeftOutReason, ListingReason
from basstler.recommender.owner_settings import SettingIdentifier, ShareCounts
from basstler.recommender.held_work import HeldWork
from basstler.recommender.new_ideas import BENEFICIARY_WORDS
from basstler.recommender.noted_work import CountOrigin, CountedPiece
from basstler.recommender.open_work import OpenWork
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import (
    AreaShare,
    CountedReason,
    CountedWords,
    FactSource,
    FeedbackDocument,
    HeldBackPreference,
    LinkKind,
    NamedInReview,
    NamedWork,
    PageLink,
    RecommendationDocument,
    ShownGoal,
    ShownStart,
    TodayDocument,
)
from basstler.recommender.page_export import LIST_DOCUMENT
from basstler.recommender.page_words import (
    OWN_TOOLS_WORD,
    PHD_WORD,
    PLAIN_SIZES,
    WORDS_BY_LEFT_OUT_REASON,
)
from basstler.recommender.phd_work import NeededFirst
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitSize,
    PreferenceDirection,
)
from basstler.recommender.wording import PlainDay
from basstler.recommender.work_reference import WorkReference, WorkReferenceText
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
                self._path_of(entry=entry),
                self._document_of(entry=entry),
            )

    def _path_of(self, *, entry: DailyListEntry) -> PageDocumentPath:
        """
        :param entry: An entry of the list.
        :return: Its document: the one written by hand about the work, else its own.
        """
        written_by_hand = self.facts.knowledge.entry_id_by_work_name.get(
            WorkReferenceText().caseless_name_of(reference=entry.work)
        )
        if written_by_hand is None:
            return PageDocumentPath.of_work(collection=self.collection, work=entry.work)
        return PageDocumentPath(collection=self.collection, identifier=written_by_hand)

    @cached_property
    def _repeated_reason_texts(self) -> frozenset[str]:
        """
        What more than one entry of the list gives as a reason.
        """
        counts = Counter(
            text
            for entry in self.facts.daily_list.entries
            for text in EntryReasons(facts=self.facts, entry=entry).by_text
        )
        return frozenset(text for text, count in counts.items() if count > 1)

    def _document_of(self, *, entry: DailyListEntry) -> RecommendationDocument:
        """
        :param entry: An entry of the list.
        :return: The entry as the page shows it.
        """
        reviewed = self.facts.knowledge.reviewed_works.by_work_name.get(
            WorkReferenceText().caseless_name_of(reference=entry.work)
        )
        named = reviewed if reviewed is not None and reviewed.names_problem else None
        return RecommendationDocument(
            day=self.facts.day,
            order=entry.order,
            title=entry.title,
            area=self._area_text_of(entry=entry),
            effort=self._effort_text_of(entry=entry),
            minutes=entry.effort.minutes,
            task_kind=entry.task_kind,
            question=entry.question,
            reasons=EntryReasons(
                facts=self.facts,
                entry=entry,
                repeated_texts=self._repeated_reason_texts,
            ).shown,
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
            links=WorkLinks(facts=self.facts).links_of(work=entry.work),
            needed_first_for=tuple(self._works_waiting_for(entry=entry)),
            next_action=self._next_action_of(entry=entry),
            why_new=entry.why_new,
            state=entry.state,
            came_from=self._reviews_naming(named=named),
            problem=None if named is None else named.problem,
            days=None if named is None else named.day_count,
        )

    @staticmethod
    def _next_action_of(*, entry: DailyListEntry) -> str:
        """
        :param entry: An entry of the list.
        :return: What the owner does first, in one sentence.
        """
        if entry.first_step is not None:
            return entry.first_step
        if entry.start_command is not None:
            return "Start a session with the command under \u201cHow to start\u201d."
        return "Open it, read what it asks for and start a session on it."

    @staticmethod
    def _reviews_naming(*, named: ReviewedWork | None) -> tuple[NamedInReview, ...]:
        """
        :param named: The work whose problem reviews named, ``None`` when none did.
        :return: Each of these reviews.
        """
        if named is None:
            return ()
        return tuple(
            NamedInReview(url=url, certainty=named.certainty)
            for url in named.review_urls
        )

    def _works_waiting_for(self, *, entry: DailyListEntry) -> Iterator[NamedWork]:
        """
        :param entry: An entry of the list.
        :return: Each piece of work that cannot go on before it.
        """
        task = self.facts.task_of(work=entry.work)
        if task is None:
            return
        links = WorkLinks(facts=self.facts)
        waiting_names = dict.fromkeys(
            (
                *(
                    WorkReferenceText().caseless_name_of(reference=work)
                    for work in task.works_unblocked
                ),
                *(
                    reason.waiting_name
                    for reason in task.phd_reasons
                    if isinstance(reason, NeededFirst)
                ),
            )
        )
        for name in waiting_names:
            yield links.named(work=WorkReferenceText().read(value=name, read=None))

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
        if entry.effort.unknown_size_text is not None:
            return entry.effort.unknown_size_text
        if points == 0:
            return "one click"
        budget = self.facts.settled_policy.daily_queue.maximum_point_budget_for_the_day
        return f"about {points} of a day's {budget} points"

    def _details_of(self, *, entry: DailyListEntry) -> str | None:
        """
        :param entry: An entry of the list.
        :return: What speaks most against it and what is not known of it, ``None`` when
            nothing.
        """
        details = [
            f"Speaks against it: {reason.counter_argument}"
            for reason in entry.reasons
            if reason.counter_argument
        ][:1]
        task = self.facts.task_of(work=entry.work)
        if task is not None and task.observed_end is not None:
            details.append(f"It may be over already: {task.observed_end.proof_text}")
        benefits_only_shown = () if task is None else task.benefits_only_shown
        details.extend(
            f"It may help {BENEFICIARY_WORDS[benefit.beneficiary]} "
            f"{PLAIN_SIZES[benefit.size]}, too unsure to count here. {benefit.reason}"
            for benefit in benefits_only_shown
            if benefit.size is not BenefitSize.NONE
        )
        if entry.state is WorkState.IDEA:
            only_shown = {benefit.beneficiary for benefit in benefits_only_shown}
            unknown = [
                BENEFICIARY_WORDS[beneficiary]
                for beneficiary, size in entry.helps.items()
                if size == UnjudgedBenefit.UNKNOWN and beneficiary not in only_shown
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

    most_half_finished: int = 20
    """
    The most begun work it links.
    """

    most_left_out_links: int = 10
    """
    The most work it links for one reason that kept work off the list.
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
                    f"{self._kinds_of_the_day}This list is made anew every morning "
                    "from your plans and your answers."
                ),
                shares=tuple(self._shares()),
                share_counts=self._counted.counts,
                half_finished=self._half_finished,
                preferences_held_back=tuple(self._preferences_held_back()),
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
            CountedReason(
                reason=WORDS_BY_LEFT_OUT_REASON[reason],
                count=count,
                links=self._links_of_left_out(reason=reason),
            )
            for reason, count in self.facts.daily_list.hidden.items()
            if reason
            not in (
                HiddenReason.RANKED_LOWER,
                AbsenceReason.HELD,
                AbsenceReason.COMES_BEFORE_LATER_WORK,
            )
        ]
        hidden.extend(self._held_for_answers())
        hidden.extend(self._read_before_later_work())
        return tuple(sorted(hidden, key=lambda counted: counted.count, reverse=True))

    def _held_for_answers(self) -> Iterator[CountedReason]:
        """
        :return: The work each answer owed on another page holds, which links that page
            before the work.
        """
        works_by_answer: defaultdict[HeldWork, list[WorkReference]] = defaultdict(list)
        for task in self.facts.tasks:
            if task.left_out_reason is AbsenceReason.HELD:
                owed = self.facts.knowledge.answer_owed_about(work_name=task.work_name)
                works_by_answer[owed].append(task.work_reference)
        for owed, works in works_by_answer.items():
            asked_at = PageLink(
                kind=LinkKind.PAGE, title="Where it is decided", url=owed.asked_at
            )
            yield CountedReason(
                reason=f"held until {owed.until}",
                count=len(works),
                links=(
                    asked_at,
                    *WorkLinks(facts=self.facts).links_of_all(
                        works=works, most=self.most_left_out_links
                    ),
                ),
            )

    def _read_before_later_work(self) -> Iterator[CountedReason]:
        """
        :return: What is to be read for each piece of work that is not next yet, which
            leads the links.
        """
        readings: defaultdict[WorkReference, list[WorkReference]] = defaultdict(list)
        for task in self.facts.tasks:
            if task.left_out_reason is AbsenceReason.COMES_BEFORE_LATER_WORK:
                needed_by = task.root_persistent_entity.extra.needed_by
                readings[needed_by].append(task.work_reference)
        links = WorkLinks(facts=self.facts)
        for needed_by, works in readings.items():
            yield CountedReason(
                reason=(
                    f"to read just before \u201c{links.title_of(work=needed_by)}\u201d"
                ),
                count=len(works),
                links=links.links_of_all(
                    works=[needed_by, *works], most=self.most_left_out_links
                ),
            )

    def _links_of_left_out(self, *, reason: LeftOutReason) -> tuple[PageLink, ...]:
        """
        :param reason: Why work is not on the list.
        :return: Some of that work, none for a reason that only the day gives.
        """
        return WorkLinks(facts=self.facts).links_of_all(
            works=[
                task.work_reference
                for task in self.facts.tasks
                if task.left_out_reason == reason
                or (
                    reason is HiddenReason.HELPS_NOBODY
                    and task.is_listable
                    and task.helps_nobody
                )
            ],
            most=self.most_left_out_links,
        )

    def _preferences_held_back(self) -> Iterator[HeldBackPreference]:
        """
        :return: Each wish for more of the area with a most share while that is used
            up, and each for less of the one with a least share while that is behind.
        """
        policy = self.facts.settled_policy
        ledger = self.facts.ledger
        for preference in self.facts.knowledge.preferences_on(day=self.facts.day):
            if preference.page_answer is None:
                continue
            identifier = preference.page_answer.identifier
            capped, leading = policy.capped_target, policy.leading_target
            if (
                preference.direction is PreferenceDirection.MORE
                and capped is not None
                and capped.focus_area_name in preference.focus_area_names
                and HiddenReason.AREA_AT_MOST_SHARE in self.facts.daily_list.hidden
            ):
                most = ledger.most_points_of(area_name=capped.focus_area_name)
                yield HeldBackPreference(
                    preference=identifier,
                    text=(
                        f"Your {OWN_TOOLS_WORD} may take at most {most:g} points this "
                        "week, so more of them has no room."
                    ),
                    setting=SettingIdentifier.TOOLS_MOST_SHARE,
                )
            if (
                preference.direction is PreferenceDirection.LESS
                and leading is not None
                and leading.focus_area_name in preference.focus_area_names
                and any(
                    entry.listed_because is ListingReason.AREA_BEHIND_LEAST_SHARE
                    for entry in self.facts.daily_list.entries
                )
            ):
                least = ledger.least_points_of(area_name=leading.focus_area_name)
                yield HeldBackPreference(
                    preference=identifier,
                    text=(
                        f"Your {PHD_WORD} should take at least {least:g} points this "
                        "week and is behind, so it still comes first."
                    ),
                    setting=SettingIdentifier.PHD_LEAST_SHARE,
                )

    @property
    def _half_finished(self) -> tuple[PageLink, ...]:
        """
        The work somebody began that nothing aims, the latest changed first.
        """
        work_by_name = self.facts.knowledge.observations.work_by_name
        begun = [
            (observed and observed.last_real_change or date.min, piece.work)
            for piece in OpenWork(
                knowledge=self.facts.knowledge,
                tasks=self.facts.tasks,
                day=self.facts.day,
            ).pieces
            if piece.state is WorkState.HALF_FINISHED
            for observed in [
                work_by_name.get(
                    WorkReferenceText().caseless_name_of(reference=piece.work)
                )
            ]
        ]
        begun.sort(key=lambda dated: dated[0], reverse=True)
        return WorkLinks(facts=self.facts).links_of_all(
            works=[work for _, work in begun], most=self.most_half_finished
        )

    @property
    def _kinds_of_the_day(self) -> str:
        """
        What the list asks for by its kinds, the most common first, with a space behind;
        empty for a list of one kind.
        """
        counts = Counter(entry.task_kind for entry in self.facts.daily_list.entries)
        if len(counts) < 2:
            return ""
        kinds = ", ".join(f"{count} to {kind}" for kind, count in counts.most_common())
        return f"Today holds {kinds}. "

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
                my_time=self._points_counted(
                    counts=ShareCounts.MY_TIME, area_name=area_name
                ),
                landed_work=self._points_counted(
                    counts=ShareCounts.LANDED_WORK, area_name=area_name
                ),
                noted=self._noted_points_of(area_name=area_name),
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

    def _points_counted(self, *, counts: ShareCounts, area_name: str) -> float | None:
        """
        :param counts: A way to count.
        :param area_name: An area.
        :return: Its points this week, ``None`` when nothing was ever counted that way,
            which says that nobody looked.
        """
        if not self._counted.pieces_by(counts=counts):
            return None
        points = self._counted.points_by_area(
            counts=counts, first_day=self.facts.monday, last_day=self.facts.day
        )
        return round(points[area_name], 1)

    @property
    def _own_time_this_week(self) -> tuple[CountedPiece, ...]:
        """
        What the owner did this week, the latest first.
        """
        this_week = [
            piece
            for piece in self._counted.own_time
            if self.facts.monday <= piece.done.day <= self.facts.day
        ]
        return tuple(sorted(this_week, key=lambda piece: piece.done.day, reverse=True))

    def _noted_points_of(self, *, area_name: str) -> float:
        """
        :param area_name: An area.
        :return: The points of this week the owner noted by hand for it.
        """
        return sum(
            piece.done.points
            for piece in self._own_time_this_week
            if piece.origin is CountOrigin.NOTED
            and piece.done.focus_area_name == area_name
        )

    @property
    def _counted_words(self) -> tuple[CountedWords, ...]:
        """
        What the owner did this week, the latest first.
        """
        return tuple(
            CountedWords(
                day=piece.done.day,
                area=self.facts.areas.word_of(area_name=piece.done.focus_area_name),
                points=piece.done.points,
                origin=piece.origin,
                text=piece.text,
            )
            for piece in self._own_time_this_week
        )

    @property
    def _sources(self) -> tuple[FactSource, ...]:
        """
        Where the facts come from, the plans first, then what the list was made without.
        """
        knowledge = self.facts.knowledge
        return (
            FactSource(name="Your plans", read_at=self.facts.ranked_at),
            *(
                FactSource(name=name, read_at=None, problem=problem)
                for name, problem, is_missing in (
                    (
                        "What became of your work",
                        "Nobody looked at your pull requests and finished work, so some "
                        "of the list may be over, and the shares hold less than you did.",
                        knowledge.observations.made_at is None,
                    ),
                    (
                        "Whom your work helps",
                        "There are no judgements, so nothing says what helps most.",
                        not knowledge.benefits.judgements,
                    ),
                )
                if is_missing
            ),
            *(
                FactSource(name=source.name, read_at=source.read_at)
                for source in self.facts.knowledge.observations.sources
            ),
        )
