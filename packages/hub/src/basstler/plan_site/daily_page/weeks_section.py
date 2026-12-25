"""
The document of the owner's page that shows the coming weeks and what the owner aims at
in them.
"""

from __future__ import annotations

from collections.abc import Iterator
from collections import Counter
from dataclasses import dataclass
from datetime import timedelta

from basstler.class_property import classproperty
from basstler.plan_site.daily_page.facts import PageSection
from basstler.plan_site.daily_page.work_links import WorkLinks
from basstler.recommender.goal_outlook import GoalOutlook
from basstler.recommender.goals import GoalFit, GoalState
from basstler.recommender.owner_identity import MergeCredit
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import (
    AreaPoints,
    PlannedGoal,
    PlannedWeek,
    ShownPace,
    WeeksDocument,
)
from basstler.recommender.page_export import WEEKS_DOCUMENT
from basstler.recommender.plain_findings import FindingWords
from basstler.recommender.wording import CountedNoun
from basstler.recommender.work_reference import WorkReferenceText


@dataclass(frozen=True, kw_only=True)
class WeeksSection(PageSection):
    """
    The goals and commitments, and when their open work has room; nothing while the
    owner aims at nothing.
    """

    most_weeks: int = 12
    """
    The most weeks drawn.
    """

    most_goal_links: int = 8
    """
    The most open pieces of one goal it links.
    """

    @classproperty
    def collection(cls) -> PageCollection:
        return PageCollection.WEEKS

    def made_documents(self) -> Iterator[tuple[PageDocumentPath, WeeksDocument]]:
        outlooks = self.facts.goal_review.outlooks
        if not outlooks:
            return
        yield (
            WEEKS_DOCUMENT,
            WeeksDocument(
                made_at=self.facts.made_at,
                first_day=self.facts.monday,
                weeks=tuple(self._weeks()),
                goals=tuple(self._goal_of(outlook=outlook) for outlook in outlooks),
                note=self._note,
                paces=tuple(
                    ShownPace(
                        area=self.facts.areas.word_of(area_name=pace.focus_area_name),
                        planned=round(pace.planned_week, 1),
                        finished=pace.measured_week,
                    )
                    for pace in self.facts.goal_review.paces
                ),
                pace_of_all_areas=ShownPace(
                    finished=self.facts.goal_review.finished.pace
                ),
            ),
        )

    # %% the weeks

    @property
    def _open_points_by_area(self) -> dict[str | None, float]:
        """
        The open points of all aims of each area, work of several aims counted once.
        """
        points_by_piece = {
            (outlook.aim.focus_area_name, piece.work_name): piece.points or 0
            for outlook in self.facts.goal_review.outlooks
            for piece in outlook.pieces
        }
        open_points: Counter[str | None] = Counter()
        for (area_name, _), points in points_by_piece.items():
            open_points[area_name] += points
        return dict(open_points)

    def _weeks(self) -> Iterator[PlannedWeek]:
        """
        :return: Each week until the last aim is due, its areas' open work at the points
            a working day their shares plan for it, the first from today on.
        """
        ledger = self.facts.ledger
        outlooks = self.facts.goal_review.outlooks
        points_a_day = {
            outlook.aim.focus_area_name: outlook.pace.planned for outlook in outlooks
        }
        days_left = ledger.rhythm.count_working_days(
            after=self.facts.day - timedelta(days=1),
            until=self.facts.monday + timedelta(days=6),
        )
        open_points = self._open_points_by_area
        last_day = max(outlook.aim.deadline for outlook in outlooks)
        for place in range(self.most_weeks):
            monday = self.facts.monday + timedelta(weeks=place)
            if place > 0 and monday > last_day:
                return
            areas = []
            working_days = (
                days_left if place == 0 else ledger.rhythm.working_days_per_week
            )
            for area_name, points in open_points.items():
                planned = min(points, points_a_day[area_name] * working_days)
                if planned > 0:
                    areas.append(
                        AreaPoints(
                            area=self.facts.areas.word_of(area_name=area_name),
                            points=round(planned, 1),
                        )
                    )
                open_points[area_name] = points - planned
            yield PlannedWeek(
                monday=monday,
                capacity=ledger.planned_points_of_the_week,
                areas=tuple(areas),
            )

    @property
    def _note(self) -> str:
        """
        What the picture holds and what it leaves out.
        """
        undecided = [
            f"\u201c{goal.title}\u201d waits for your decision and is not drawn."
            for goal in self.facts.knowledge.goals.goals
            if goal.state is GoalState.UNDECIDED
        ]
        pace = self.facts.goal_review.finished.pace
        pace_note = (
            "The pace of your last weeks is not known yet."
            if pace is None
            else f"Your last weeks finished {pace.text}."
        )
        finished = self.facts.goal_review.finished
        sentences_by_credit = {
            MergeCredit.SOMEBODY_ELSE: "Left out: {merges} that somebody else made.",
            MergeCredit.SESSION_COMMITS: (
                "Counted as yours: {merges} you opened, although an assistant wrote "
                "every commit."
            ),
        }
        doubts = [
            *(
                sentence.format(
                    merges=CountedNoun(count=count, singular="merged pull request").text
                )
                for credit, sentence in sentences_by_credit.items()
                if (
                    count := finished.merge_count_since(
                        credit=credit, first_day=finished.first_counted_day
                    )
                )
            ),
            *(
                f"\u201c{title}\u201d may have served your PhD and is not counted for "
                "it."
                for title in finished.unsure_titles
            ),
        ]
        return " ".join(
            (
                "The bars hold only the open work of your goals, as many points a week "
                "as your shares plan for it.",
                pace_note,
                "It holds what was merged and what you noted; reading, writing and "
                "experiments that nobody noted are not in it.",
                *doubts,
                *undecided,
            )
        )

    # %% the goals

    def _goal_of(self, *, outlook: GoalOutlook) -> PlannedGoal:
        """
        :param outlook: What is left of an aim.
        :return: The aim as the page shows it.
        """
        aim = outlook.aim
        return PlannedGoal(
            identifier=aim.goal.identifier if aim.goal else aim.work_names[0],
            title=aim.title,
            area=self.facts.areas.word_of(area_name=aim.focus_area_name),
            deadline=aim.deadline,
            start_by=outlook.start_by,
            open_points=outlook.open_points if aim.work_names else None,
            ready_points=outlook.ready_points if aim.work_names else None,
            fits=outlook.fits if aim.work_names else None,
            fits_as_planned=(
                None
                if not aim.work_names or outlook.not_found_count > 0
                else GoalFit.YES
                if outlook.fits_as_planned
                else GoalFit.NO
            ),
            links=WorkLinks(facts=self.facts).links_of_all(
                works=[
                    WorkReferenceText().read(value=piece.work_name, read=None)
                    for piece in outlook.pieces
                ],
                most=self.most_goal_links,
            ),
            note=" ".join(self._goal_notes(outlook=outlook)) or None,
        )

    def _goal_notes(self, *, outlook: GoalOutlook) -> Iterator[str]:
        """
        :param outlook: What is left of an aim.
        :return: What else to know of it, each in a sentence.
        """
        if not outlook.aim.work_names:
            yield "Nothing is planned for it yet."
        words = FindingWords(areas=self.facts.areas)
        for finding in outlook.findings():
            yield words.words_of(finding).text
        if outlook.unsized_count > 0:
            pieces = CountedNoun(count=outlook.unsized_count, singular="piece").text
            yield f"The size of {pieces} is a guess."
