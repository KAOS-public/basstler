"""
Tests for the ``daily-page`` command: an invented person's list as the documents of
their page.
"""

from __future__ import annotations

import json
import shutil
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from basstler.directory_tree import DirectoryTree
from basstler.json_model import ValidatedJSONModel
from basstler.plan.dependencies import ItemReference
from basstler.plan_site.daily_list import DailyList, ListedQuestion
from basstler.plan_site.daily_page.entry_reasons import UnknownBasis
from basstler.plan_site.daily_page_command import write_daily_page
from basstler.plan_site.private_ranking_command import (
    PrivateRankingSettings,
    write_daily_list,
)
from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.commitments import Commitments
from basstler.recommender.counted_needs import (
    CountedNeed,
    CountedNeeds,
    NeedSource,
    ReviewCommentContent,
    ReviewedWork,
    ReviewedWorks,
    ReviewLinkCertainty,
)
from basstler.recommender.day_plan import HiddenReason
from basstler.recommender.effort_estimate import EffortEstimates, UsualEffort
from basstler.recommender.extra_work import ExtraWorks
from basstler.recommender.goals import Goals, GoalState, WorkResult
from basstler.recommender.locations import PageEditionFile, PrivateInputFile
from basstler.recommender.observations import (
    ObservationCertainty,
    Observations,
    ObservedEnd,
    ObservedWork,
)
from basstler.recommender.owner_identity import MergeCredit
from basstler.recommender.owner_settings import (
    ShareCounts,
    OwnerSettings,
    PhdScopeSetting,
    ToolsMostShare,
    SettingIdentifier,
)
from basstler.recommender.page_answers import (
    DecisionOption,
    EndingOption,
    FinishedOption,
    GoalCannotBeMetOption,
    GoalPassedOption,
    QuestionKind,
    StillWantedOption,
    WaitsForOption,
)
from basstler.recommender.held_work import HeldWork, HeldWorks
from basstler.recommender.noted_work import CountOrigin
from basstler.recommender.outside_work import OutsideWaits
from basstler.recommender.seen_pull_request import SeenPullRequest
from basstler.github.states import RestPullRequestState
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import (
    FeedbackAction,
    LinkKind,
    PageLink,
    NamedInReview,
    NeedCountDocument,
    PairDocument,
    AnswerNeed,
    QuestionDocument,
    RecommendationDocument,
    SettingDocument,
    ShownReason,
    TodayDocument,
    WeeklyFindingDocument,
    WeeksDocument,
)
from basstler.recommender.page_edition import DocumentChange, PageManifest
from basstler.recommender.page_export import (
    LIST_DOCUMENT,
    WEEKS_DOCUMENT,
    PageExport,
)
from basstler.recommender.page_words import OWN_TOOLS_WORD, PHD_WORD
from basstler.recommender.phd_problem import PhdProblem, ServedParts
from basstler.recommender.private_inputs import (
    Beneficiary,
    Correction,
    BenefitJudgement,
    BenefitJudgements,
    BenefitSize,
    Corrections,
    EvidenceBasis,
    NeedStrength,
    OccurrenceOrigin,
    Preference,
    PreferenceDirection,
    Preferences,
    Problem,
    ProblemOccurrence,
    Problems,
    SetAsideReason,
)
from basstler.recommender.snoozed_work import (
    ReturnCondition,
    ReturnEvent,
    SnoozedWork,
    SnoozedWorks,
)
from basstler.github.repository import Repository
from basstler.recommender.shown_days import ShownDay, ShownDays, ShownQuestion
from basstler.recommender.work_findings import (
    FindingBasis,
    FindingConfidence,
    WorkFinding,
    WorkFindings,
)
from basstler.recommender.work_reference import WorkReferenceText
from basstler.recommender.work_task import TaskKind
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DailyListDataset, PriorityPolicyFile
from basstler_testing.copied_page import CopiedPage

MONDAY = date(2030, 1, 21)
"""
The day of the list.
"""

MOST_NOTE_LETTERS = 90
"""
How long the list's note is at most, so that the first entry's buttons stay on a phone's
first screen.
"""

GONE = PageDocumentPath(collection=PageCollection.RECOMMENDATIONS, identifier="gone")
"""
An entry whose work is on no list any more.
"""


class PageMaking:
    """
    A private folder a list and its page are made from again and again.
    """

    def __init__(self, *, folder: Path) -> None:
        self.folder = folder
        self.private = Path(
            shutil.copytree(DailyListDataset.PRIVATE_FOLDER.value, folder / "private")
        )
        shutil.copytree(
            DailyListDataset.MORNING_INPUTS.value, self.private, dirs_exist_ok=True
        )
        self.recommendations = Path(
            shutil.copy(DailyListDataset.RECOMMENDATIONS.value, folder)
        )

    @property
    def list_file(self) -> Path:
        """
        Where the day's list is written.
        """
        return self.folder / "list.json"

    @property
    def page(self) -> Path:
        """
        Where the documents are written.
        """
        return self.folder / "page"

    @property
    def daily_list(self) -> DailyList:
        """
        The list the page was made from.
        """
        return DailyList.from_json(
            data=json.loads(TextFile(path=self.list_file).read())
        )

    def make(self, *, day: date = MONDAY, exported: Path | None = None) -> PageManifest:
        """
        :param day: The day of the list.
        :param exported: The page as it is.
        :return: What the run wrote.
        """
        write_daily_list(
            PrivateRankingSettings(
                private_folder=self.private,
                policy=PriorityPolicyFile.MORNING.value,
                day=day,
            ),
            recommendations=self.recommendations,
            output=self.list_file,
        )
        return self.make_from_list(exported=exported)

    def make_from_list(
        self, *, exported: Path | None = None, comparisons: Path | None = None
    ) -> PageManifest:
        """
        :param exported: The page as it is.
        :param comparisons: The drawn comparisons.
        :return: What a run over the list as it lies there wrote.
        """
        day = self.daily_list.day
        write_daily_page(
            daily_list=self.list_file,
            recommendations=DailyListDataset.RECOMMENDATIONS.value,
            private_folder=self.private,
            policy=PriorityPolicyFile.MORNING.value,
            output=self.page,
            exported=exported,
            comparisons=comparisons,
            made_at=datetime(day.year, day.month, day.day, 5, tzinfo=UTC),
        )
        manifest = TextFile(path=self.page / PageEditionFile.MANIFEST).read()
        return PageManifest.from_json(data=json.loads(manifest))

    def export(self, **answers: dict[str, Any]) -> Path:
        """
        :param answers: Documents of the owner by their collection, one each.
        :return: A folder holding the page as last written, and the answers.
        """
        exported = Path(
            shutil.copytree(self.page, self.folder / "exported", dirs_exist_ok=True)
        )
        for collection, content in answers.items():
            path = PageDocumentPath(
                collection=PageCollection(collection), identifier="answer"
            )
            file = exported / path.file
            file.parent.mkdir(exist_ok=True)
            TextFile(path=file).write(text=json.dumps(content))
        CopiedPage(folder=exported).state_whole()
        return exported

    def documents[Document: ValidatedJSONModel](
        self, *, collection: PageCollection, kind: type[Document]
    ) -> dict[str, Document]:
        """
        :param collection: A collection.
        :param kind: What its documents hold.
        :return: Each document written by its name.
        """
        written = PageExport.read_from(folder=self.page)
        return {
            path.identifier: kind.from_json(data=content)
            for path, content in written.documents_in(collection=collection).items()
        }

    @property
    def today(self) -> TodayDocument:
        """
        The list as a whole.
        """
        [today] = self.documents(
            collection=PageCollection.TODAY, kind=TodayDocument
        ).values()
        return today

    @property
    def weeks(self) -> WeeksDocument:
        """
        The coming weeks.
        """
        [weeks] = self.documents(
            collection=PageCollection.WEEKS, kind=WeeksDocument
        ).values()
        return weeks

    @property
    def entries(self) -> list[RecommendationDocument]:
        """
        The entries of the list in their order.
        """
        documents = self.documents(
            collection=PageCollection.RECOMMENDATIONS, kind=RecommendationDocument
        )
        return sorted(documents.values(), key=lambda entry: entry.order)


@pytest.fixture
def making(tmp_path: Path) -> PageMaking:
    """
    The dataset's morning, its page made once.
    """
    making = PageMaking(folder=tmp_path)
    making.make()
    return making


# %% the list as a whole


def test_the_counts_of_the_list_add_up(making: PageMaking):
    """
    What is shown, what had no place today, and what could not be listed.
    """
    without_place = making.daily_list.hidden.get(HiddenReason.RANKED_LOWER, 0)
    hidden = sum(counted.count for counted in making.today.hidden)

    assert making.today.total == making.today.shown + without_place + hidden
    assert making.today.shown == len(making.entries)


def test_work_held_for_an_answer_says_which_and_where_it_is_asked(making: PageMaking):
    """
    Two entries of the list are held for one answer; the page that asks for it is the
    first link, then the work.
    """
    shown = making.entries[:2]
    works = tuple(entry.work for entry in shown)
    held = HeldWork(
        works=works,
        until="you answer whether the course moves",
        asked_at="https://example.org/questions",
    )
    HeldWorks(held=(held,)).write_to(folder=making.private)
    making.make()
    [counted] = [
        counted for counted in making.today.hidden if held.until in counted.reason
    ]

    assert counted.reason == f"held until {held.until}"
    assert counted.count == len(works)
    asked_at, *held_work = counted.links
    assert (asked_at.kind, asked_at.url) == (LinkKind.PAGE, held.asked_at)
    assert held_work == [entry.links[0] for entry in shown if entry.links]
    assert not set(works) & {entry.work for entry in making.entries}


def test_reading_for_later_work_says_before_what_it_comes(making: PageMaking):
    """
    That work leads the links, and no paper is offered.
    """
    works = ExtraWorks.read_from(folder=making.private).works
    later, first = [
        entry
        for entry in making.entries
        if entry.links and entry.links[0].title == entry.title
    ][:2]
    title = later.title
    ExtraWorks(
        works=tuple(
            replace(extra, needed_by=later.work)
            if extra.task_kind is TaskKind.READ
            else extra
            for extra in works
        )
    ).write_to(folder=making.private)
    Observations(
        works=(ObservedWork(work=later.work, waits_for=(first.work,)),),
    ).write_to(folder=making.private)
    making.make()
    [counted] = [counted for counted in making.today.hidden if title in counted.reason]

    assert counted.reason == f"to read just before \u201c{title}\u201d"
    assert counted.count == 1
    assert counted.links[0].title == title


def test_a_reading_links_its_summary_before_the_paper(making: PageMaking):
    """
    The next action is to read the summary.
    """
    [survey] = [
        extra
        for extra in ExtraWorks.read_from(folder=making.private).works
        if extra.task_kind is TaskKind.READ
    ]
    [entry] = [entry for entry in making.entries if entry.title == survey.title]

    assert [link.url for link in entry.links] == [survey.summary_url, survey.start.url]


def test_the_week_is_shown_counted_both_ways(making: PageMaking):
    """
    Each share holds the points of both ways, and names those noted by hand.
    """
    for file in DailyListDataset.COUNTED_INPUTS.value.iterdir():
        shutil.copy(file, making.private)
    making.make(day=date(2030, 1, 24))
    share_by_area = {share.area: share for share in making.today.shares}
    phd, tools = share_by_area[PHD_WORD], share_by_area[OWN_TOOLS_WORD]

    assert making.today.share_counts is ShareCounts.MY_TIME
    assert (phd.my_time, phd.landed_work, phd.done) == (12, 1, 12)
    assert (tools.my_time, tools.landed_work, tools.done) == (10.5, 6, 10.5)
    assert phd.noted + tools.noted == sum(
        piece.points
        for piece in making.today.counted
        if piece.origin is CountOrigin.NOTED
    )


def test_a_number_nobody_looked_for_is_not_shown_as_nothing(making: PageMaking):
    """
    Without any look at finished work the merged points are unknown, not 0.
    """
    assert {share.landed_work for share in making.today.shares} == {None}


def test_the_page_says_where_each_number_of_the_week_comes_from(making: PageMaking):
    """
    The latest first; a note, a paper and a review are told apart.
    """
    for file in DailyListDataset.COUNTED_INPUTS.value.iterdir():
        shutil.copy(file, making.private)
    making.make(day=date(2030, 1, 24))

    assert [(piece.origin, piece.text) for piece in making.today.counted] == [
        (CountOrigin.LOGGED, None),
        (CountOrigin.NOTED, None),
        (CountOrigin.NOTED, "Related work"),
        (CountOrigin.PAPER, "Writing on a paper"),
        (CountOrigin.NOTED, "fold the menu "),
        (CountOrigin.REVIEW, "Fold the menu"),
    ]


def test_the_list_is_copied_last(making: PageMaking):
    """
    So the page never names entries that are not there yet.
    """
    *_, last = making.make().documents

    assert last.path == LIST_DOCUMENT


def test_the_note_fits_above_the_first_entry(making: PageMaking):
    """
    Also with plans of another year.
    """
    making.make(day=date(2031, 9, 24))

    assert len(making.today.note) < MOST_NOTE_LETTERS


def test_the_page_says_which_kinds_of_work_a_day_holds(making: PageMaking):
    """
    Each kind with its count, below the list; a day of one kind says nothing.
    """
    counts = Counter(entry.task_kind for entry in making.entries)

    assert len(counts) > 1
    for kind, count in counts.items():
        assert f"{count} to {kind}" in making.today.footer
    one_kind = making.daily_list.entries[:1]
    TextFile(path=making.list_file).write(
        text=json.dumps(replace(making.daily_list, entries=one_kind).to_json())
    )
    making.make_from_list()
    assert "Today holds" not in making.today.footer


def test_at_most_three_findings_are_shown(making: PageMaking):
    """
    The most urgent ones.
    """
    assert making.today.findings == making.daily_list.plain_findings[:3]
    assert len(making.daily_list.plain_findings) > 3


def test_every_place_looked_at_is_a_source(making: PageMaking):
    """
    After the plans, with when each was last read.
    """
    _, *looked_at = making.today.sources
    observed = Observations.read_from(folder=making.private).sources

    assert [(source.name, source.read_at) for source in looked_at] == [
        (source.name, source.read_at) for source in observed
    ]


@pytest.mark.parametrize(
    ("missing", "source_name"),
    [
        (PrivateInputFile.OBSERVATIONS, "What became of your work"),
        (PrivateInputFile.BENEFITS, "Whom your work helps"),
    ],
)
def test_a_missing_file_the_list_depends_on_is_named_as_a_source_not_read(
    making: PageMaking, missing: PrivateInputFile, source_name: str
):
    """
    The list looks the same without it, so the page has to say so.
    """
    (making.private / missing.name).unlink()
    making.make_from_list()

    assert source_name in [
        source.name for source in making.today.sources if source.problem is not None
    ]


def test_every_entry_says_what_to_do_now(making: PageMaking):
    """
    One that only has a command says to start a session with it.
    """
    commands = [entry for entry in making.entries if entry.start.text is None]

    assert commands
    assert all(entry.next_action for entry in making.entries)
    assert {entry.next_action for entry in commands if entry.start.command} == {
        "Start a session with the command under \u201cHow to start\u201d."
    }


def test_only_work_of_the_day_is_planned(making: PageMaking):
    """
    The question is no work.
    """
    planned = sum(share.planned for share in making.today.shares)

    assert planned == sum(
        sum(entry.points_by_area.values())
        for entry in making.daily_list.entries
        if entry.question is None
    )


# %% the entries


def test_each_entry_stands_where_the_list_has_it(making: PageMaking):
    """
    With the work it is about, which an answer needs.
    """
    assert [(entry.order, entry.work, entry.title) for entry in making.entries] == [
        (entry.order, entry.work, entry.title) for entry in making.daily_list.entries
    ]


def test_an_entry_gives_the_reason_somebody_judged(making: PageMaking):
    """
    After the day it is needed by; what the owner merely wishes has no room.
    """
    first, *_ = making.entries
    [judged] = [
        reason
        for reason in making.daily_list.entries[0].reasons
        if reason.basis is not None
    ]

    assert [reason.basis for reason in first.reasons] == [
        EvidenceBasis.MEASURED,
        judged.basis,
    ]
    assert first.reasons[1].text == judged.explanation


def test_no_entry_says_what_another_says_or_gives_more_than_two_reasons(
    making: PageMaking,
):
    """
    Although each serves the same question of the PhD for the same reason.
    """
    [served] = ServedParts.read_from(folder=DailyListDataset.SERVING_INPUTS.value).works
    ServedParts(
        works=tuple(
            replace(served, work=entry.work) for entry in making.daily_list.entries
        )
    ).write_to(folder=making.private)

    making.make()

    texts = [reason.text for entry in making.entries for reason in entry.reasons]
    assert len(texts) == len(set(texts))
    assert max(len(entry.reasons) for entry in making.entries) == 2


def test_an_entry_gives_only_what_speaks_most_against_it(making: PageMaking):
    """
    One sentence, although each benefit has one.
    """
    first, *_ = making.daily_list.entries
    BenefitJudgements(
        judgements=tuple(
            BenefitJudgement(
                work=first.work,
                beneficiary=beneficiary,
                size=size,
                basis=EvidenceBasis.OPINION,
                reason="It is faster",
                counter_argument=f"Little for {beneficiary}.",
            )
            for beneficiary, size in (
                (Beneficiary.PHD, BenefitSize.LOT),
                (Beneficiary.TOOLS, BenefitSize.LITTLE),
            )
        )
    ).write_to(folder=making.private)

    making.make()

    [entry] = [entry for entry in making.entries if entry.work == first.work]
    assert entry.details.count("Speaks against it") == 1
    assert f"Little for {Beneficiary.PHD}." in entry.details


def test_a_size_is_shown_as_the_guess_it_is(making: PageMaking):
    """
    Plans are often wrong about it, and nothing was found to be better.
    """
    [figures] = [
        entry
        for entry in making.daily_list.entries
        if entry.title == "Draw every figure from its data"
    ]
    [shown] = [entry for entry in making.entries if entry.title == figures.title]

    assert figures.effort.points == 1
    assert shown.effort == "about 1 of a day's 6 points"


def test_a_size_nobody_wrote_down_is_said_with_what_is_usual(making: PageMaking):
    """
    The figures lose the size their plan gave them.
    """
    title = "Draw every figure from its data"
    recommendations = json.loads(TextFile(path=making.recommendations).read())
    [figures] = [task for task in recommendations["tasks"] if task["title"] == title]
    figures["size_bucket"] = None
    TextFile(path=making.recommendations).write(text=json.dumps(recommendations))
    usual_effort = UsualEffort(
        finished_count=20, points_low=1, points=2, points_high=4, mean_points=2
    )
    EffortEstimates(usual_effort=usual_effort).write_to(folder=making.private)

    making.make()

    [shown] = [entry for entry in making.entries if entry.title == title]
    assert shown.effort == f"size not known, {usual_effort.text}"


def test_an_area_only_a_plan_gives_is_said_to_be_its_label(making: PageMaking):
    """
    The judged ones stand alone.
    """
    judged_list = making.daily_list
    labelled_list = replace(
        judged_list,
        entries=tuple(
            replace(entry, is_area_judged=False, focus_area_name="thesis")
            for entry in judged_list.entries
        ),
    )
    TextFile(path=making.list_file).write(text=json.dumps(labelled_list.to_json()))

    making.make_from_list()

    assert {entry.area for entry in making.entries} == {"PhD (the plan's label)"}


def test_an_entry_names_the_question_of_the_phd_it_serves(making: PageMaking):
    """
    In the words of the problem's file.
    """
    problem = PhdProblem.read_from(folder=making.private)
    *_, last = making.daily_list.entries
    [served] = ServedParts.read_from(folder=DailyListDataset.SERVING_INPUTS.value).works
    ServedParts(works=(replace(served, work=last.work),)).write_to(
        folder=making.private
    )

    making.make()

    [entry] = [entry for entry in making.entries if entry.work == last.work]
    question = problem.part_by_identifier[served.part].question
    assert any(question in reason.text for reason in entry.reasons)


def test_an_entry_names_the_goal_it_is_a_step_of(making: PageMaking):
    """
    Or of work the goal waits for, which says so; an entry nobody aims at names none.
    """
    [goal] = [
        goal
        for goal in Goals.read_from(folder=making.private).goals
        if goal.state is GoalState.ACTIVE
    ]

    assert {
        entry.goal.title: (entry.goal.deadline, entry.goal.days_left)
        for entry in making.entries
        if entry.work in goal.works
    } == {goal.title: (goal.deadline, (goal.deadline - MONDAY).days)}
    [step_names] = OwnerKnowledge.read_from(
        folder=making.private
    ).step_names_by_goal.values()
    for entry in making.entries:
        if entry.work in goal.works:
            continue
        is_step = (
            WorkReferenceText().caseless_name_of(reference=entry.work) in step_names
        )
        assert (entry.goal is not None) is is_step
        assert is_step is any(
            "cannot start before it" in reason.text or "waits for it" in reason.text
            for reason in entry.reasons
        )


def test_a_day_only_a_sentence_names_is_shown_and_moves_nothing(making: PageMaking):
    """
    Nobody knows whether it is a real one.
    """
    before = [entry.work for entry in making.daily_list.entries]
    [dated] = [
        work
        for work in Observations.read_from(folder=making.private).works
        if work.dates
    ]
    [named] = dated.dates
    Observations(works=(replace(dated, work=before[-1], end=None),)).write_to(
        folder=making.private
    )

    making.make()

    assert [entry.work for entry in making.daily_list.entries] == before
    assert [
        reason for reason in making.entries[-1].reasons if named.text in reason.text
    ] == [
        ShownReason(
            text=f"The plan names 10 February: \u201c{named.text}\u201d",
            basis=UnknownBasis.UNKNOWN,
        )
    ]


def test_a_new_idea_says_whom_it_helps_most_and_what_nobody_knows(making: PageMaking):
    """
    Work begun already needs no such words.
    """
    [survey] = [
        extra
        for extra in ExtraWorks.read_from(folder=making.private).works
        if extra.identifier == "read-survey"
    ]
    [idea] = [entry for entry in making.entries if entry.title == survey.title]

    assert (
        "A new idea, chosen because it helps your PhD a little. "
        f"{survey.benefits[Beneficiary.PHD].reason}"
    ) in [reason.text for reason in idea.reasons]
    assert (
        "Nobody knows whether it helps your daily work or other people's research or "
        "your tools."
    ) in idea.details


def test_an_end_nobody_confirmed_is_said(making: PageMaking):
    """
    So the owner does not do again what is done, once it is offered without an answer.
    """
    [ended] = [
        work for work in Observations.read_from(folder=making.private).works if work.end
    ]
    first, *_ = making.daily_list.entries
    Observations(works=(replace(ended, work=first.work),)).write_to(
        folder=making.private
    )
    asked_on = MONDAY - timedelta(days=3)
    ShownDays(
        questions=(
            ShownQuestion(
                identifier="asked",
                last_day=asked_on,
                document=QuestionDocument(
                    day=asked_on,
                    order=1,
                    kind=QuestionKind.FINISHED,
                    title=first.title,
                    text="Is this finished?",
                    options=(),
                    work=first.work,
                ),
            ),
        )
    ).write_to(folder=making.private)

    making.make()

    assert ended.end.proof_text in making.entries[0].details


# %% the coming weeks


def test_every_goal_gone_after_and_every_commitment_is_in_the_weeks(making: PageMaking):
    """
    The earliest first; one nobody decided on is only named.
    """
    goals = Goals.read_from(folder=making.private).goals
    [active] = [goal for goal in goals if goal.state is GoalState.ACTIVE]
    [undecided] = [goal for goal in goals if goal.state is GoalState.UNDECIDED]
    [commitment] = Commitments.read_from(folder=making.private).works
    weeks = making.weeks

    assert [(goal.title, goal.deadline) for goal in weeks.goals] == [
        (commitment.result_text, commitment.day),
        (active.title, active.deadline),
    ]
    assert undecided.title in weeks.note


def test_the_weeks_hold_the_open_work_of_the_goals(making: PageMaking):
    """
    All of it when it fits, at no more a week than the area's least share.
    """
    weeks = making.weeks
    [thesis] = [goal for goal in weeks.goals if goal.area == PHD_WORD]
    points = [
        area.points
        for week in weeks.weeks
        for area in week.areas
        if area.area == PHD_WORD
    ]
    [share] = [share for share in making.today.shares if share.area == PHD_WORD]

    assert sum(points) == thesis.open_points
    assert max(points) <= share.least


def test_the_weeks_hold_the_work_of_a_goal_that_cannot_be_met(making: PageMaking):
    """
    It is still aimed at, although it comes before nothing any more.
    """
    [goal, *_] = Goals.read_from(folder=making.private).goals
    [chapter, figures] = goal.works
    late = replace(goal, works=(chapter,), deadline=MONDAY)
    in_time = replace(goal, identifier="talk", works=(figures,))
    Goals(goals=(late, in_time)).write_to(folder=making.private)

    making.make()

    weeks = making.weeks
    planned = [
        area.points
        for week in weeks.weeks
        for area in week.areas
        if area.area == PHD_WORD
    ]
    assert sum(planned) == sum(
        planned_goal.open_points
        for planned_goal in weeks.goals
        if planned_goal.area == PHD_WORD
    )


def test_the_first_week_holds_only_the_days_left_of_it(making: PageMaking):
    """
    On a Friday, one of the five days the area's share is spread over.
    """
    making.make(day=MONDAY + timedelta(days=4))
    first_week, *_ = making.weeks.weeks
    [points] = [area.points for area in first_week.areas if area.area == PHD_WORD]
    [share] = [share for share in making.today.shares if share.area == PHD_WORD]

    assert points == pytest.approx(share.least / 5, abs=0.05)


def test_a_goal_of_an_area_that_finished_nothing_lately_is_not_said_to_fit(
    making: PageMaking,
):
    """
    Its note says that the pace is not known, in the words of the list's finding; the
    list has no other goal, since a day names one.
    """
    Commitments().write_to(folder=making.private)
    making.make()
    [goal, *_] = Goals.read_from(folder=making.private).goals
    [planned] = [one for one in making.weeks.goals if one.identifier == goal.identifier]
    [finding] = [
        finding
        for finding in making.daily_list.plain_findings
        if goal.title in finding.text
    ]

    assert planned.fits is None
    assert planned.note.startswith(finding.text)
    assert "The pace of your last weeks is not known yet." in making.weeks.note


def test_the_weeks_say_how_much_the_last_weeks_really_finished(making: PageMaking):
    """
    Beside the shares the bars are drawn with, which only say what is planned.
    """
    finish_every_week(private=making.private, area_name="thesis", size="S")

    making.make()

    pace = making.daily_list.pace_of_all_areas
    assert f"Your last weeks finished {pace.text}." in making.weeks.note


def test_the_weeks_say_whose_merges_are_counted(making: PageMaking):
    """
    One of somebody else is left out, two an assistant wrote alone are counted.
    """
    finish_every_week(private=making.private, area_name="thesis", size="S")
    observed = Observations.read_from(folder=making.private)
    merge_credits = (
        MergeCredit.SOMEBODY_ELSE,
        MergeCredit.SESSION_COMMITS,
        MergeCredit.SESSION_COMMITS,
    )
    *others, first, second, third = observed.works
    merged = tuple(
        replace(
            work,
            pull_request=SeenPullRequest(
                repository="owner/repo",
                number=number,
                state=RestPullRequestState.CLOSED,
                read_at=observed.made_at,
                was_merged=True,
                merged_on=MONDAY - timedelta(days=7),
                merge_credit=credit,
            ),
        )
        for number, (work, credit) in enumerate(
            zip((first, second, third), merge_credits, strict=True)
        )
    )
    replace(observed, works=(*others, *merged)).write_to(folder=making.private)

    making.make()

    assert "Left out: 1 merged pull request that somebody else made." in (
        making.weeks.note
    )
    assert (
        "Counted as yours: 2 merged pull requests you opened, although an assistant "
        "wrote every commit." in making.weeks.note
    )


def test_a_goal_without_work_says_that_nothing_is_planned(making: PageMaking):
    """
    Rather than that it fits.
    """
    [goal, *_] = Goals.read_from(folder=making.private).goals
    Goals(goals=(replace(goal, works=()),)).write_to(folder=making.private)

    making.make()

    [planned] = [one for one in making.weeks.goals if one.identifier == goal.identifier]
    assert (planned.open_points, planned.fits) == (None, None)
    assert planned.note == "Nothing is planned for it yet."


def test_nothing_aimed_at_leaves_no_weeks(making: PageMaking):
    """
    The page then says that there is no plan.
    """
    exported = making.export()
    Goals().write_to(folder=making.private)
    Commitments().write_to(folder=making.private)
    Corrections().write_to(folder=making.private)

    manifest = making.make(exported=exported)

    assert WEEKS_DOCUMENT in [
        document.path
        for document in manifest.documents
        if document.change is DocumentChange.DELETE
    ]


# %% questions


def raised(kind: QuestionKind, name: str, **fields: Any) -> ListedQuestion:
    """
    :param kind: What the question settles.
    :param name: The work, or the goal by its short name.
    :param fields: What else the list says of it.
    :return: A question the day's list raises.
    """
    is_about_goal = ":" not in name
    blank = {"day": None, "proof_text": None, "proof_url": None}
    return ListedQuestion(
        kind=kind,
        title=name,
        work=None if is_about_goal else WorkReferenceText().read(value=name, read=None),
        goal_identifier=name if is_about_goal else None,
        **(blank | fields),
    )


GOAL_DECISION = raised(QuestionKind.DECISION, "second-course", day=date(2030, 9, 30))
"""
Whether the owner goes after a goal.
"""

LIKELY_END = raised(
    QuestionKind.FINISHED,
    "owner/repo:toolbox/old-importer",
    proof_text="The new importer reads every file.",
    proof_url="https://github.com/owner/repo/pull/9",
)
"""
Whether work with a sign of an end is over.
"""

NAMED_DAY = raised(
    QuestionKind.REAL_DATE,
    "owner/repo:teaching/course-page",
    day=date(2030, 2, 10),
    proof_text="The term opens on 10 February.",
)
"""
Whether a day a plan names is real.
"""

PASSED_GOAL = raised(QuestionKind.GOAL_PASSED, "defence", day=date(2030, 1, 18))
"""
What becomes of a goal whose last day passed.
"""

PASSED_RESULT = raised(
    QuestionKind.GOAL_PASSED, "owner/repo:toolbox/faster-build", day=date(2030, 1, 18)
)
"""
What becomes of a result wanted by a day that passed.
"""

GOAL_OUT_OF_REACH = raised(
    QuestionKind.GOAL_CANNOT_BE_MET,
    "defence",
    day=date(2030, 3, 29),
    proof_text="16 points are open, and 8 fit.",
)
"""
What gives way of a goal that takes longer than its time.
"""

BEGUN_WORK = raised(
    QuestionKind.FINISH_OR_CLOSE, "owner/repo:thesis/evaluation-chapter"
)
"""
How begun work ends.
"""

AWAITED_WORK = raised(
    QuestionKind.WAITS_FOR,
    "owner/repo:thesis/evaluation-chapter",
    proof_text="after the build",
    returns_after=ReturnCondition(
        work=ItemReference(
            plan_id="toolbox",
            item_identifier="faster-build",
            notes_repository=Repository(owner="owner", name="repo"),
        ),
        pull_request_number=41,
        event=ReturnEvent.MERGED,
    ),
)
"""
Which work the chapter waits for, with the one that fits.
"""

OTHER_BEGUN_WORK = raised(
    QuestionKind.FINISH_OR_CLOSE, "owner/repo:toolbox/old-importer"
)
"""
How other begun work ends.
"""


class AskingMornings:
    """
    Mornings whose lists raise questions, each seeing the page the last one left and the
    answers since.
    """

    def __init__(self, *, making: PageMaking) -> None:
        self.making = making
        self.answers: dict[str, dict[str, Any]] = {}
        self.manifest: PageManifest | None = None

    def ask(self, *questions: ListedQuestion, day: date) -> dict[str, QuestionDocument]:
        """
        :param questions: What the day's list raises.
        :param day: The day.
        :return: The day's questions on the page by their names, in their order.
        """
        raising = replace(self.making.daily_list, day=day, questions=questions)
        TextFile(path=self.making.list_file).write(text=json.dumps(raising.to_json()))
        exported = self.making.folder / "exported"
        if exported.exists():
            DirectoryTree(root=exported).remove()
        self.making.export()
        for identifier, content in self.answers.items():
            path = PageDocumentPath(
                collection=PageCollection.QUESTION_ANSWERS, identifier=identifier
            )
            file = exported / path.file
            file.parent.mkdir(exist_ok=True)
            TextFile(path=file).write(text=json.dumps(content))
        CopiedPage(folder=exported).state_whole()
        self.manifest = self.making.make_from_list(exported=exported)
        documents = self.making.documents(
            collection=PageCollection.QUESTIONS, kind=QuestionDocument
        )
        return dict(
            sorted(
                (
                    (identifier, document)
                    for identifier, document in documents.items()
                    if document.day == day
                ),
                key=lambda pair: pair[1].order,
            )
        )

    def answer(
        self,
        *,
        identifier: str,
        option: str,
        day: date,
        chosen_day: date | None = None,
        note: str | None = None,
    ) -> None:
        """
        :param identifier: A question of the page.
        :param option: The key of the option chosen.
        :param day: The day it is chosen on.
        :param chosen_day: The day chosen with it, ``None`` for none.
        :param note: What is written with it, ``None`` for nothing.
        """
        self.answers[identifier] = {
            "option": option,
            "at": f"{day}T08:00:00Z",
            "day": None if chosen_day is None else chosen_day.isoformat(),
            "note": note,
        }


def finish_every_week(*, private: Path, area_name: str, size: str) -> None:
    """
    Say that one piece was finished on the Friday of each of the last eight weeks.

    :param private: The private folder.
    :param area_name: The area each was for.
    :param size: The size the plan gave each.
    """
    observed = Observations.read_from(folder=private)
    finished = tuple(
        ObservedWork(
            work=f"owner/repo:finished/piece-{weeks_ago}",
            focus_area_name=area_name,
            size=size,
            end=ObservedEnd(
                state=SetAsideReason.FINISHED,
                certainty=ObservationCertainty.CERTAIN,
                proof_text="Its plan says so.",
                seen_at=MONDAY - timedelta(weeks=weeks_ago) + timedelta(days=4),
            ),
        )
        for weeks_ago in range(1, 9)
    )
    replace(observed, works=(*observed.works, *finished)).write_to(folder=private)


@pytest.fixture
def mornings(making: PageMaking) -> AskingMornings:
    """
    Mornings after one whose page asks nothing.
    """
    DirectoryTree(root=making.page / PageCollection.QUESTIONS).remove()
    return AskingMornings(making=making)


def kinds_of(questions: dict[str, QuestionDocument]) -> list[QuestionKind]:
    """
    :param questions: A day's questions.
    :return: What each settles.
    """
    return [question.kind for question in questions.values()]


def test_two_questions_a_day_the_one_about_begun_work_first(mornings: AskingMornings):
    """
    Then in the order of the list.
    """
    questions = mornings.ask(
        GOAL_DECISION, LIKELY_END, NAMED_DAY, BEGUN_WORK, day=MONDAY
    )

    assert kinds_of(questions) == [QuestionKind.FINISH_OR_CLOSE, QuestionKind.DECISION]
    assert [question.order for question in questions.values()] == [1, 2]


def test_whether_what_would_be_listed_is_finished_is_asked_before_other_questions(
    mornings: AskingMornings,
):
    """
    Its answer decides at once whether the work is offered.
    """
    held_off = replace(LIKELY_END, holds_off_entry=True)

    questions = mornings.ask(GOAL_DECISION, NAMED_DAY, held_off, day=MONDAY)

    assert [question.work for question in questions.values()][:1] == [held_off.work]


def test_a_question_that_keeps_work_off_the_list_is_asked_again_before_others(
    mornings: AskingMornings,
):
    """
    Until it is answered, even when other work would fill the list by now.
    """
    held_off = replace(LIKELY_END, holds_off_entry=True)
    mornings.ask(GOAL_DECISION, BEGUN_WORK, day=MONDAY)
    mornings.ask(GOAL_DECISION, held_off, BEGUN_WORK, day=MONDAY + timedelta(days=1))

    questions = mornings.ask(
        GOAL_DECISION, LIKELY_END, BEGUN_WORK, day=MONDAY + timedelta(days=2)
    )

    assert kinds_of(questions) == [QuestionKind.FINISH_OR_CLOSE, QuestionKind.FINISHED]


def test_an_open_question_stands_beside_the_next_list_too(mornings: AskingMornings):
    """
    Under its name and before a new one, while there is still reason to ask it.
    """
    first = mornings.ask(LIKELY_END, NAMED_DAY, day=MONDAY)
    second = mornings.ask(
        GOAL_DECISION, NAMED_DAY, LIKELY_END, day=MONDAY + timedelta(days=1)
    )
    third = mornings.ask(GOAL_DECISION, day=MONDAY + timedelta(days=2))

    assert set(second) == set(first)
    assert {question.asked_on for question in second.values()} == {MONDAY}
    assert kinds_of(third) == [QuestionKind.DECISION]


@pytest.mark.parametrize(("days_later", "is_kept"), [(14, True), (15, False)])
def test_a_question_nobody_asks_any_more_stays_two_weeks(
    mornings: AskingMornings, days_later: int, is_kept: bool
):
    """
    So that an answer given late still finds it.
    """
    first = mornings.ask(LIKELY_END, day=MONDAY)
    mornings.ask(GOAL_DECISION, day=MONDAY + timedelta(days=days_later))

    assert {
        document.change
        for document in mornings.manifest.documents
        if document.path.identifier in first
    } == {DocumentChange.UNCHANGED if is_kept else DocumentChange.DELETE}


def test_a_question_another_run_of_the_day_drops_is_asked_no_more(
    mornings: AskingMornings,
):
    """
    Its document stays all the same.
    """
    [(identifier, _)] = mornings.ask(LIKELY_END, day=MONDAY).items()
    again = mornings.ask(GOAL_DECISION, day=MONDAY)

    assert identifier not in again
    assert (mornings.making.page / f"questions/{identifier}.json").exists()


def test_a_question_answered_today_leaves_room_for_one_more(mornings: AskingMornings):
    """
    It stays as it was, so that the answer can be changed, and counts as one of the two.
    """
    everything = (LIKELY_END, NAMED_DAY, GOAL_DECISION)
    answered, still_open = mornings.ask(*everything, day=MONDAY).items()
    mornings.answer(identifier=answered[0], option=FinishedOption.NO, day=MONDAY)
    again = mornings.ask(*everything, day=MONDAY)

    assert list(again.items()) == [answered, still_open]
    assert {
        document.change
        for document in mornings.manifest.documents
        if document.path.collection is PageCollection.QUESTIONS
    } == {DocumentChange.UNCHANGED}


@pytest.mark.parametrize(
    ("days_later", "is_asked"), [(1, False), (27, False), (28, True)]
)
def test_what_was_answered_is_not_asked_again_for_four_weeks(
    mornings: AskingMornings, days_later: int, is_asked: bool
):
    """
    Although a goal put off stays undecided; then it is a new question, and the old one
    stays with its answer.
    """
    [(identifier, _)] = mornings.ask(GOAL_DECISION, day=MONDAY).items()
    mornings.answer(identifier=identifier, option=DecisionOption.LATER, day=MONDAY)

    later = mornings.ask(GOAL_DECISION, day=MONDAY + timedelta(days=days_later))

    assert bool(later) is is_asked
    assert identifier not in later
    assert (mornings.making.page / f"questions/{identifier}.json").exists()


@pytest.mark.parametrize("is_answered", [True, False])
def test_begun_work_is_asked_about_once_a_week(
    mornings: AskingMornings, is_answered: bool
):
    """
    The question of the week stays while it is open, whatever begun work helps most
    since; once answered, no other follows until a week has passed.
    """
    [(identifier, asked)] = mornings.ask(BEGUN_WORK, day=MONDAY).items()
    if is_answered:
        mornings.answer(identifier=identifier, option=EndingOption.CLOSE, day=MONDAY)

    sixth_day = mornings.ask(OTHER_BEGUN_WORK, day=MONDAY + timedelta(days=6))
    next_week = mornings.ask(OTHER_BEGUN_WORK, day=MONDAY + timedelta(days=7))

    assert [question.work for question in sixth_day.values()] == (
        [] if is_answered else [asked.work]
    )
    assert [question.work for question in next_week.values()] == [OTHER_BEGUN_WORK.work]


def test_finishing_names_a_day_and_whom_it_helps(mornings: AskingMornings):
    """
    The Friday a week after its points fit into the shares, and what was judged.
    """
    [question] = mornings.ask(BEGUN_WORK, day=MONDAY).values()
    finish, *_ = question.options

    assert question.proposed_day == date(2030, 2, 1)
    assert finish.key == EndingOption.FINISH
    assert finish.text == "Finish it by 1 February: it helps your PhD a lot"
    assert question.result is WorkResult.TOOL


def test_the_day_to_finish_by_keeps_to_the_pace_of_the_last_weeks(
    mornings: AskingMornings,
):
    """
    Its four points take four weeks at one a week, and then there is a week to spare.
    """
    finish_every_week(private=mornings.making.private, area_name="thesis", size="S")

    [question] = mornings.ask(BEGUN_WORK, day=MONDAY).values()

    assert question.proposed_day == date(2030, 2, 22)


def test_nobody_is_told_that_unjudged_work_helps(mornings: AskingMornings):
    """
    Its question says that nobody knows.
    """
    [question] = mornings.ask(OTHER_BEGUN_WORK, day=MONDAY).values()
    finish, *_ = question.options

    assert finish.text.endswith("nobody knows yet whom it helps")


def test_a_question_shows_what_was_seen(mornings: AskingMornings):
    """
    The sentence that names a day or proves an end, with its page where it has one.
    """
    end, named_day = mornings.ask(LIKELY_END, NAMED_DAY, day=MONDAY).values()

    assert (end.proof.text, end.proof.url) == (
        LIKELY_END.proof_text,
        LIKELY_END.proof_url,
    )
    assert named_day.text == "The plan names 10 February: is that a real date?"
    assert (named_day.about_day, named_day.proof.text) == (
        NAMED_DAY.day,
        NAMED_DAY.proof_text,
    )


@pytest.mark.parametrize(
    ("question", "needs"),
    [
        (
            PASSED_GOAL,
            {
                GoalPassedOption.NEW_DAY: AnswerNeed.DAY,
                GoalPassedOption.ENDED: AnswerNeed.SENTENCE,
                GoalPassedOption.DROPPED: AnswerNeed.SENTENCE,
            },
        ),
        (
            GOAL_OUT_OF_REACH,
            {
                GoalCannotBeMetOption.LEAVE_OUT: AnswerNeed.SENTENCE,
                GoalCannotBeMetOption.OTHER_DAY: AnswerNeed.DAY,
            },
        ),
        (
            BEGUN_WORK,
            {
                EndingOption.FINISH: AnswerNeed.DAY,
                EndingOption.CLOSE: AnswerNeed.SENTENCE,
                EndingOption.LATER: None,
            },
        ),
        (
            AWAITED_WORK,
            {
                WaitsForOption.YES: None,
                WaitsForOption.ANOTHER: AnswerNeed.SENTENCE,
                WaitsForOption.DAY: AnswerNeed.DAY,
            },
        ),
    ],
)
def test_an_option_says_what_has_to_be_given_with_it(
    mornings: AskingMornings,
    question: ListedQuestion,
    needs: dict[str, AnswerNeed | None],
):
    """
    A day in a date field, a sentence, or nothing.
    """
    [asked] = mornings.ask(question, day=MONDAY).values()

    assert {option.key: option.needs for option in asked.options} == needs


def test_a_goal_that_passed_again_is_asked_about_again(mornings: AskingMornings):
    """
    Another last day makes it another question, although the first was answered.
    """
    [(identifier, asked)] = mornings.ask(PASSED_GOAL, day=MONDAY).items()
    mornings.answer(
        identifier=identifier,
        option=GoalPassedOption.NEW_DAY,
        day=MONDAY,
        chosen_day=date(2030, 5, 10),
    )
    next_day = MONDAY + timedelta(days=1)

    assert asked.about_day == PASSED_GOAL.day
    assert mornings.ask(PASSED_GOAL, day=next_day) == {}
    assert len(mornings.ask(replace(PASSED_GOAL, day=MONDAY), day=next_day)) == 1


@pytest.mark.parametrize(
    ("question", "option"),
    [
        (PASSED_GOAL, GoalPassedOption.NEW_DAY),
        (PASSED_GOAL, GoalPassedOption.DROPPED),
        (BEGUN_WORK, EndingOption.FINISH),
    ],
    ids=["a new day", "a goal without a sentence", "work to finish"],
)
def test_an_answer_that_lacks_something_is_asked_for_again_the_next_day(
    mornings: AskingMornings, question: ListedQuestion, option: str
):
    """
    Not on the same day, and beside the answer it has, which stays with its question.
    """
    [identifier] = mornings.ask(question, day=MONDAY)
    note = None if option == GoalPassedOption.DROPPED else "By 1 March."
    mornings.answer(identifier=identifier, option=option, day=MONDAY, note=note)
    same_day = mornings.ask(question, day=MONDAY)
    next_day = mornings.ask(question, day=MONDAY + timedelta(days=1))

    assert list(same_day) == [identifier]
    assert kinds_of(next_day) == [question.kind]
    assert identifier not in next_day
    assert identifier in mornings.making.documents(
        collection=PageCollection.QUESTIONS, kind=QuestionDocument
    )


def test_yes_is_recommended_only_where_the_whole_landed(mornings: AskingMornings):
    """
    Not where a part did, or where only the owner's word says so.
    """

    def recommended_of(question: ListedQuestion) -> list[str]:
        """
        :param question: Whether work is finished.
        :return: The answers the page recommends.
        """
        [asked] = mornings.ask(question, day=MONDAY).values()
        return [option.key for option in asked.options if option.recommended]

    assert recommended_of(LIKELY_END) == []
    assert recommended_of(replace(LIKELY_END, is_landing_proven=True)) == [
        FinishedOption.YES
    ]


def test_a_result_that_passed_keeps_what_it_leaves_behind(mornings: AskingMornings):
    """
    So that a new day does not lose it.
    """
    [asked] = mornings.ask(PASSED_RESULT, day=MONDAY).values()

    assert asked.result is WorkResult.TOOL


def test_the_list_says_how_much_is_begun_and_how_much_an_idea(making: PageMaking):
    """
    As the engine counted it.
    """
    assert making.today.states == making.daily_list.states


# %% what was passed over


def test_what_the_page_showed_is_noted_once_for_each_day(
    making: PageMaking, mornings: AskingMornings
):
    """
    A second run of a day takes the place of the first; a question keeps its name.
    """
    mornings.ask(LIKELY_END, day=MONDAY)
    mornings.ask(GOAL_DECISION, day=MONDAY)
    next_day = MONDAY + timedelta(days=1)
    mornings.ask(GOAL_DECISION, day=next_day)

    first, second = ShownDays.read_from(folder=making.private).days
    assert (first.day, second.day) == (MONDAY, next_day)
    assert first.works == tuple(entry.work for entry in making.daily_list.entries)
    assert first.questions == second.questions
    assert len(first.questions) == 1


def test_the_page_notes_what_its_list_gave_to_do(making: PageMaking):
    """
    With the points of each area, so that it can count once it is finished; work that is
    only asked about counts for nothing.
    """
    making.make()

    [shown] = ShownDays.read_from(folder=making.private).days
    assert {task.work: task.points_by_area for task in shown.tasks} == {
        entry.work: entry.points_by_area
        for entry in making.daily_list.entries
        if entry.question is None
    }
    assert 0 < len(shown.tasks) < len(shown.works)


@pytest.mark.parametrize(
    ("days_later", "is_asked"),
    [(3, False), (9, False), (10, True)],
    ids=["the next day", "a week after the third day", "the day after that"],
)
@pytest.mark.parametrize("question", [GOAL_DECISION, BEGUN_WORK])
def test_a_question_without_an_answer_rests_for_a_week(
    mornings: AskingMornings, question: ListedQuestion, days_later: int, is_asked: bool
):
    """
    After three working days; then it is asked again.
    """
    for day_count in range(3):
        assert mornings.ask(question, day=MONDAY + timedelta(days=day_count))

    later = mornings.ask(question, day=MONDAY + timedelta(days=days_later))

    assert bool(later) == is_asked


def test_work_that_returns_after_a_rest_says_so(making: PageMaking):
    """
    With the days it was shown on.
    """
    returned, *_ = making.daily_list.entries
    ShownDays(
        days=tuple(
            ShownDay(day=MONDAY - timedelta(days=before), works=(returned.work,))
            for before in (12, 11, 10)
        )
    ).write_to(folder=making.private)

    making.make_from_list()

    reason = "It is back: it was shown on 3 days without an answer from you."
    assert [
        entry.work
        for entry in making.entries
        if reason in [shown.text for shown in entry.reasons]
    ] == [returned.work]


# %% what stays and what goes


def test_a_second_run_changes_nothing(making: PageMaking):
    """
    Every document is there already.
    """
    manifest = making.make(exported=making.export())

    assert {document.change for document in manifest.documents} == {
        DocumentChange.UNCHANGED
    }


@pytest.fixture
def page_with_gone_entry(making: PageMaking) -> Path:
    """
    The exported page, which also holds :data:`GONE`.
    """
    exported = making.export()
    any_entry, *_ = making.entries
    left = replace(any_entry, day=MONDAY - timedelta(days=15))
    TextFile(path=exported / GONE.file).write(text=json.dumps(left.to_json()))
    CopiedPage(folder=exported).state_whole()
    return exported


def test_an_entry_that_left_the_list_long_ago_leaves_the_page(
    making: PageMaking, page_with_gone_entry: Path
):
    """
    What it was about is still known.
    """
    manifest = making.make(exported=page_with_gone_entry)

    assert [
        document.change for document in manifest.documents if document.path == GONE
    ] == [DocumentChange.DELETE]
    shown = ShownDays.read_from(folder=making.private).entry_by_id
    assert shown[GONE.identifier].work == making.entries[0].work


def test_work_with_a_plain_title_is_linked_by_that_title_alone(making: PageMaking):
    """
    Its pull request keeps its number and loses the title only its plan's readers know.
    """
    work, seen = next(
        (entry.work, entry.links[1])
        for entry in making.entries
        if [link.kind for link in entry.links]
        == [LinkKind.PLAN_ITEM, LinkKind.PULL_REQUEST]
    )
    number_text, _, _ = seen.title.partition(":")
    plain_title = "Doors that stay open"
    others = [
        known
        for known in Corrections.read_from(folder=making.private).corrections
        if known.work != work
    ]
    Corrections(
        corrections=(*others, Correction(work=work, plain_title=plain_title))
    ).write_to(folder=making.private)

    making.make_from_list()

    [entry] = [entry for entry in making.entries if entry.work == work]
    assert [link.title for link in entry.links] == [plain_title, number_text]


def test_an_entry_takes_the_place_of_the_one_written_by_hand(making: PageMaking):
    """
    So an answer given there is seen as given.
    """
    first = making.daily_list.entries[0]
    known = Corrections.read_from(folder=making.private).corrections
    own = [given for given in known if given.work == first.work]
    named = replace(
        own[0] if own else Correction(work=first.work), entry_id="older-entry"
    )
    Corrections(
        corrections=(*(given for given in known if given.work != first.work), named)
    ).write_to(folder=making.private)

    making.make_from_list()

    entries = making.documents(
        collection=PageCollection.RECOMMENDATIONS, kind=RecommendationDocument
    )
    assert entries["older-entry"].work == first.work
    assert [entry.work for entry in entries.values()].count(first.work) == 1


@pytest.mark.parametrize(
    ("undone", "change"),
    [(False, DocumentChange.UNCHANGED), (True, DocumentChange.DELETE)],
    ids=["an answer", "an answer taken back"],
)
def test_an_entry_with_an_answer_nobody_read_stays(
    making: PageMaking,
    page_with_gone_entry: Path,
    undone: bool,
    change: DocumentChange,
):
    """
    However long ago it was listed, unless the answer was taken back.
    """
    making.export(
        feedback={
            "item": GONE.identifier,
            "day": "2030-01-06",
            "action": FeedbackAction.NEEDED,
            "at": "2030-01-21T08:00:00Z",
            "undone": undone,
        }
    )

    manifest = making.make(exported=page_with_gone_entry)

    assert [
        document.change for document in manifest.documents if document.path == GONE
    ] == [change]


@pytest.mark.parametrize(("days_later", "is_kept"), [(14, True), (15, False)])
def test_an_entry_another_run_of_the_day_drops_stays_two_weeks(
    making: PageMaking, days_later: int, is_kept: bool
):
    """
    On no day's list, so that an answer given while the list was made anew finds it.
    """
    dropped, *kept_entries = making.daily_list.entries
    name = PageDocumentPath.of_work(
        collection=PageCollection.RECOMMENDATIONS, work=dropped.work
    ).identifier

    for day in (MONDAY, MONDAY + timedelta(days=days_later)):
        shorter = replace(making.daily_list, day=day, entries=tuple(kept_entries))
        TextFile(path=making.list_file).write(text=json.dumps(shorter.to_json()))
        exported = making.export()
        making.make_from_list(exported=exported)
        DirectoryTree(root=exported).remove()

    entries = making.documents(
        collection=PageCollection.RECOMMENDATIONS, kind=RecommendationDocument
    )
    assert (name in entries) is is_kept
    if is_kept:
        assert entries[name].day is None


def test_no_answer_is_ever_written(making: PageMaking):
    """
    Nor deleted, whatever the page holds.
    """
    exported = making.export(
        needs={"problem": "No tea", "at": "2030-01-21T08:00:00Z"}, setting_answers={}
    )

    manifest = making.make(exported=exported)

    assert all(
        document.path.collection.is_made_for_page for document in manifest.documents
    )


# %% settings


def settings_shown(making: PageMaking) -> dict[str, SettingDocument]:
    """
    :param making: A page.
    :return: Each setting it shows by its name.
    """
    return making.documents(collection=PageCollection.SETTINGS, kind=SettingDocument)


def test_every_setting_is_shown_with_the_value_that_holds(making: PageMaking):
    """
    One nobody chose is not confirmed, and says what is recommended.
    """
    documents = settings_shown(making)
    tools = documents[ToolsMostShare.known_identifier]

    assert len(documents) == len(OwnerSettings.every_kind)
    assert not tools.confirmed
    assert [option.value for option in tools.options if option.recommended] == [
        ToolsMostShare.recommended_value
    ]


def test_the_phd_setting_says_what_the_count_rests_on(making: PageMaking):
    """
    A judgement while nobody wrote down what serves the problem, then the draft of it.
    """

    def text() -> str:
        """
        What the page says under the setting.
        """
        return settings_shown(making)[PhdScopeSetting.known_identifier].text

    judged_text = text()
    shutil.copytree(
        DailyListDataset.SERVING_INPUTS.value, making.private, dirs_exist_ok=True
    )
    problem = PhdProblem.read_from(folder=making.private)
    replace(problem, confirmed=False).write_to(folder=making.private)
    making.make()
    draft_text = text()
    replace(problem, confirmed=True).write_to(folder=making.private)
    making.make()

    assert text() == PhdScopeSetting.explanation
    assert "judgement" in judged_text.removeprefix(text())
    assert "draft" in draft_text.removeprefix(text())


# %% what was noticed


def noticed(*identifiers: str) -> WorkFindings:
    """
    :param identifiers: The names of findings, the best first.
    :return: The findings.
    """
    return WorkFindings(
        findings=tuple(
            WorkFinding(
                identifier=identifier,
                week=date(2030, 1, 14),
                title="Mornings",
                text="You finish more before lunch.",
                evidence="Two weeks of work.",
                basis=FindingBasis.MEASURED,
                confidence=FindingConfidence.LOW,
                try_this="Write before lunch.",
            )
            for identifier in identifiers
        )
    )


def test_a_finding_links_the_work_to_try_it_on(making: PageMaking):
    """
    As the look that noticed it wrote the links.
    """
    link = PageLink(
        kind=LinkKind.PULL_REQUEST,
        title="Fold the menu",
        url="https://github.com/owner/repo/pull/41",
        state="open, marked ready",
    )
    [finding] = noticed("mornings").findings
    WorkFindings(findings=(replace(finding, links=(link,)),)).write_to(
        folder=making.private
    )
    making.make()
    [shown] = making.documents(
        collection=PageCollection.FINDINGS, kind=WeeklyFindingDocument
    ).values()

    assert shown.links == (link,)


def test_one_new_finding_is_shown_a_week(making: PageMaking):
    """
    The best that was not shown yet; the earlier ones stay.
    """
    noticed("first", "second").write_to(folder=making.private)

    def shown_weeks(*, day: date) -> dict[str, date]:
        """
        The week each finding was new in, after making the page once more.
        """
        making.make(day=day, exported=making.export())
        documents = making.documents(
            collection=PageCollection.FINDINGS, kind=WeeklyFindingDocument
        )
        return {name: finding.week for name, finding in documents.items()}

    assert shown_weeks(day=MONDAY) == {"first": MONDAY}
    assert shown_weeks(day=date(2030, 1, 23)) == {"first": MONDAY}
    assert shown_weeks(day=date(2030, 1, 29)) == {
        "first": MONDAY,
        "second": date(2030, 1, 28),
    }


# %% needs


def met(day: date, strength: NeedStrength, **details: Any) -> ProblemOccurrence:
    """
    :param day: When a problem was met.
    :param strength: How much it was needed solved.
    :param details: Further fields.
    :return: The occurrence.
    """
    return ProblemOccurrence(
        day=day, strength=strength, origin=OccurrenceOrigin.REAL, **details
    )


@pytest.fixture
def count_need(making: PageMaking) -> Callable[..., NeedCountDocument]:
    """
    How the page counts a problem met as given.
    """

    def count(*occurrences: ProblemOccurrence) -> NeedCountDocument:
        """
        Its document, once the page is made with it.
        """
        problem = Problem(
            identifier="lost-key",
            statement="The key was not where it belongs.",
            occurrences=occurrences,
        )
        Problems(problems=(problem,)).write_to(folder=making.private)
        making.make()
        return making.documents(
            collection=PageCollection.NEED_COUNTS, kind=NeedCountDocument
        )[problem.identifier]

    return count


def test_a_need_counts_days_and_not_how_often_it_was_said(
    count_need: Callable[..., NeedCountDocument],
):
    """
    A day that stopped the work counts as nothing less as well, and a solution the owner
    names is no open work for it.
    """
    earlier = date(2030, 1, 8)
    later = date(2030, 1, 10)

    count = count_need(
        met(earlier, NeedStrength.BLOCKED, words="Where is it?"),
        met(earlier, NeedStrength.BLOCKED),
        met(earlier, NeedStrength.WOULD_HAVE_HELPED),
        met(later, NeedStrength.WOULD_HAVE_HELPED, named_solution="A hook."),
    )

    assert (count.days, count.stopped, count.helped) == (2, 1, 1)
    assert (count.first_at, count.last_at) == (earlier, later)
    assert (count.named_solution, count.words_shown) == (1, "Where is it?")
    assert count.open_work == ()


def test_a_need_met_only_for_own_tools_says_so(
    count_need: Callable[..., NeedCountDocument],
):
    """
    Once met elsewhere it no longer does.
    """
    for_tools = met(MONDAY, NeedStrength.BLOCKED, focus_area_name="tooling")
    for_thesis = met(MONDAY, NeedStrength.BLOCKED, focus_area_name="thesis")

    assert "your own tools" in count_need(for_tools).title
    assert "your own tools" not in count_need(for_tools, for_thesis).title


def test_what_the_page_and_the_chats_say_of_a_problem_is_never_added(
    making: PageMaking,
):
    """
    Each has a count of its own that names where it comes from.
    """
    asked = PageDocumentPath(collection=PageCollection.NEEDS, identifier="asked")
    problem = Problem(
        identifier="lost-key",
        statement="The key was not where it belongs.",
        occurrences=(
            met(date(2030, 1, 8), NeedStrength.BLOCKED),
            met(date(2030, 1, 9), NeedStrength.WOULD_HAVE_HELPED),
            met(date(2030, 1, 9), NeedStrength.BLOCKED, page_answer=asked),
        ),
    )
    Problems(problems=(problem,)).write_to(folder=making.private)
    making.make()
    counts = making.documents(
        collection=PageCollection.NEED_COUNTS, kind=NeedCountDocument
    ).values()

    assert {count.source: count.days for count in counts} == {
        NeedSource.CHATS: 2,
        NeedSource.PAGE: 1,
    }


def test_a_problem_counted_in_reviews_says_how_many_were_read(making: PageMaking):
    """
    What a source does not tell, such as whether it stopped the work, is left out.
    """
    Problems().write_to(folder=making.private)
    CountedNeeds(
        needs=(
            CountedNeed(
                need="Know that a door is locked",
                source=NeedSource.REVIEWS,
                day_count=5,
                pull_request_count=4,
                pull_requests_read=20,
            ),
        )
    ).write_to(folder=making.private)
    making.make()
    [count] = making.documents(
        collection=PageCollection.NEED_COUNTS, kind=NeedCountDocument
    ).values()

    assert count == NeedCountDocument(
        order=1,
        title="Know that a door is locked (in 4 of 20 pull requests read)",
        source=NeedSource.REVIEWS,
        days=5,
    )


def test_two_problems_alike_but_for_their_marks_are_both_counted(making: PageMaking):
    """
    Each has a document of its own, under a name the page's database accepts.
    """
    needs = ("Is the door locked?", "Is the door locked")
    Problems().write_to(folder=making.private)
    CountedNeeds(
        needs=tuple(
            CountedNeed(need=need, source=NeedSource.CHATS, day_count=1)
            for need in needs
        )
    ).write_to(folder=making.private)
    making.make()
    counts = making.documents(
        collection=PageCollection.NEED_COUNTS, kind=NeedCountDocument
    ).values()

    assert {count.title for count in counts} == set(needs)


# %% work that came from reviews


def entry_reviewed(
    making: PageMaking,
    *,
    content: ReviewCommentContent,
    certainty: ReviewLinkCertainty,
    comment_urls: tuple[str, ...],
) -> RecommendationDocument:
    """
    :param making: The morning.
    :param content: What the owner wrote in the comments.
    :param certainty: Whether the first plan item of the list came from them.
    :param comment_urls: Their pages.
    :return: Its entry.
    """
    ReviewedWorks(
        works=(
            ReviewedWork(
                work=seen_entry(making).work,
                problem="Nobody finds the key.",
                content=content,
                certainty=certainty,
                comment_urls=comment_urls,
                day_count=2,
            ),
        )
    ).write_to(folder=making.private)
    making.make_from_list()
    return seen_entry(making)


REVIEW_COMMENTS = (
    "https://github.com/owner/repo/pull/3#discussion_r1",
    "https://github.com/owner/repo/pull/3#discussion_r2",
    "https://github.com/owner/repo/pull/4#discussion_r3",
)
"""
The pages of three review comments, two of them on one pull request.
"""


@pytest.mark.parametrize("certainty", ReviewLinkCertainty)
def test_an_entry_says_in_which_reviews_its_problem_was_named(
    making: PageMaking, certainty: ReviewLinkCertainty
):
    """
    One link for each pull request, marked where the link itself is a guess.
    """
    entry = entry_reviewed(
        making,
        content=ReviewCommentContent.SOLUTION,
        certainty=certainty,
        comment_urls=REVIEW_COMMENTS,
    )

    assert entry.came_from == tuple(
        NamedInReview(url=url, certainty=certainty)
        for url in (REVIEW_COMMENTS[0], REVIEW_COMMENTS[2])
    )
    assert (entry.problem, entry.days) == ("Nobody finds the key.", 2)


def test_an_idea_written_in_a_review_is_not_called_a_problem(making: PageMaking):
    """
    The entry says that it is one, with a link to the comment.
    """
    entry = entry_reviewed(
        making,
        content=ReviewCommentContent.IDEA,
        certainty=ReviewLinkCertainty.SURE,
        comment_urls=REVIEW_COMMENTS,
    )

    assert (entry.came_from, entry.problem, entry.days) == ((), None, None)
    assert REVIEW_COMMENTS[0] in [reason.url for reason in entry.reasons]


@pytest.mark.parametrize("content", ReviewCommentContent)
def test_work_only_like_what_reviews_named_claims_no_review(
    making: PageMaking, content: ReviewCommentContent
):
    """
    Without a comment of its own nothing is said of any.
    """
    without_reviews = seen_entry(making)

    assert (
        entry_reviewed(
            making,
            content=content,
            certainty=ReviewLinkCertainty.LIKELY,
            comment_urls=(),
        )
        == without_reviews
    )


# %% links


def seen_work(making: PageMaking, **observed: Any) -> None:
    """
    :param making: The morning.
    :param observed: What the last look saw of the first plan item of the list, besides
        its name; the page is made again from it.
    """
    entry = next(
        entry
        for entry in making.daily_list.entries
        if isinstance(entry.work, ItemReference)
    )
    name = WorkReferenceText().write(owned=entry.work)
    file = making.private / PrivateInputFile.OBSERVATIONS.value
    observations = Observations.read_from(folder=making.private)
    seen = ObservedWork.from_json(
        data={"work": name, "page_url": "https://example.org/plans/#item-1", **observed}
    )
    others = [work for work in observations.works if work.work_name != seen.work_name]
    TextFile(path=file).write(
        text=json.dumps(replace(observations, works=(seen, *others)).to_json())
    )
    making.make_from_list()


def seen_entry(making: PageMaking) -> RecommendationDocument:
    """
    :param making: The morning.
    :return: The entry of the first plan item of the list.
    """
    return next(
        entry for entry in making.entries if isinstance(entry.work, ItemReference)
    )


OPEN_PULL_REQUEST: dict[str, Any] = {
    "repository": "owner/repo",
    "number": 41,
    "state": "open",
    "read_at": "2030-01-20T18:00:00Z",
    "title": "Fold the menu",
    "is_draft": True,
    "checks": "success",
}
"""
A pull request as the last look read it.
"""


def test_an_entry_links_its_plan_item_and_its_pull_request(making: PageMaking):
    """
    Each with how it stands, and when that was read.
    """
    seen_work(
        making,
        is_started=True,
        started_on="2030-01-07",
        pull_request=OPEN_PULL_REQUEST,
    )
    entry = seen_entry(making)
    item, pull_request = entry.links

    assert (item.kind, item.url) == (
        LinkKind.PLAN_ITEM,
        "https://example.org/plans/#item-1",
    )
    assert item.state == "begun on 7 January"
    assert item.title == entry.title
    assert pull_request == PageLink(
        kind=LinkKind.PULL_REQUEST,
        title="Pull request #41: Fold the menu",
        url="https://github.com/owner/repo/pull/41",
        state="open, a draft, checks passed",
        read_at=datetime(2030, 1, 20, 18, tzinfo=UTC),
    )


@pytest.mark.parametrize(
    ("observed", "state"),
    [
        ({}, "not begun"),
        ({"is_started": True}, "begun"),
        (
            {
                "end": {
                    "state": "finished",
                    "certainty": "likely",
                    "proof_text": "Its branch is gone.",
                    "seen_at": "2030-01-19",
                }
            },
            "maybe finished",
        ),
    ],
)
def test_a_link_says_only_what_was_read(
    making: PageMaking, observed: dict[str, Any], state: str
):
    """
    A likely end is said to be one.
    """
    seen_work(making, **observed)

    assert seen_entry(making).links[0].state == state


def test_a_state_nobody_read_is_left_out(making: PageMaking):
    """
    The link of work no look saw has no state.
    """
    seen_names = Observations.read_from(folder=making.private).work_by_name
    unseen = [
        link
        for entry in making.entries
        if WorkReferenceText().caseless_name_of(reference=entry.work) not in seen_names
        for link in entry.links
    ]

    assert unseen
    assert {link.state for link in unseen} == {None}


def test_begun_work_is_linked_the_latest_changed_first(making: PageMaking):
    """
    What the list counts as half finished can be opened.
    """
    names = ["older", "newer"]
    observations = Observations.read_from(folder=making.private)
    begun = tuple(
        ObservedWork.from_json(
            data={
                "work": f"owner/repo:garden/{name}",
                "title": name,
                "page_url": f"https://example.org/plans/#{name}",
                "is_started": True,
                "last_real_change": f"2030-01-{day}",
            }
        )
        for name, day in zip(names, (11, 12), strict=True)
    )
    TextFile(path=making.private / PrivateInputFile.OBSERVATIONS.value).write(
        text=json.dumps(replace(observations, works=begun).to_json())
    )
    making.make()

    assert [
        link.title for link in making.today.half_finished if link.title in names
    ] == ["newer", "older"]


# %% work of repositories no ranking covers


@pytest.fixture
def outside_making(making: PageMaking) -> PageMaking:
    """
    The dataset's morning for an owner who also works in a repository no ranking covers,
    and wants what waits for them there done today.
    """
    shutil.copytree(
        DailyListDataset.OUTSIDE_INPUTS.value, making.private, dirs_exist_ok=True
    )
    [outside_work] = OutsideWaits.read_from(folder=making.private).waits
    [commitment] = Commitments.read_from(folder=making.private).works
    Commitments(
        works=(replace(commitment, work=outside_work.work, day=MONDAY),)
    ).write_to(folder=making.private)
    making.make()
    return making


def test_work_that_helps_nobody_is_linked_as_free_to_start(outside_making: PageMaking):
    """
    Below every entry that helps someone.
    """
    [group] = [
        hidden for hidden in outside_making.today.hidden if "nobody" in hidden.reason
    ]

    assert [link.url for link in group.links] == [
        "https://github.com/example/kitchen/issues/21"
    ]


def test_an_entry_outside_the_ranking_links_what_was_read_of_it(
    outside_making: PageMaking,
):
    """
    A benefit too unsure to rank by is told and said not to count.
    """
    [entry] = [
        entry
        for entry in outside_making.entries
        if "oven" in entry.title and entry.minutes == 60
    ]

    assert [link.url for link in entry.links] == [
        "https://github.com/example/kitchen/pull/7",
        "https://github.com/example/kitchen/pull/8",
    ]
    assert entry.task_kind is TaskKind.ANSWER
    assert entry.next_action == "one choice of words; then it lands with #8"
    assert (
        "It may help other people's research somewhat, too unsure to count here."
    ) in entry.details


def test_a_question_about_work_links_it(mornings: AskingMornings):
    """
    The owner can look before they answer.
    """
    [question] = mornings.ask(LIKELY_END, day=MONDAY).values()

    assert [link.kind for link in question.links] == [LinkKind.PLAN_ITEM]


def test_an_entry_says_what_to_do_first_and_what_waits_for_it(making: PageMaking):
    """
    The decision the chapter waits for names the chapter.
    """
    entry_by_title = {entry.title: entry for entry in making.entries}
    decision = entry_by_title["Choose the experiments the evaluation chapter reports"]

    assert decision.next_action == "Write down the three questions the chapter answers."
    assert [waiting.title for waiting in decision.needed_first_for] == [
        "Write the evaluation chapter"
    ]


# %% work put off until something else happened


def test_the_owner_is_shown_which_work_they_seem_to_wait_for(mornings: AskingMornings):
    """
    Their own words, the work proposed as the first link, and the condition itself.
    """
    [asked] = mornings.ask(AWAITED_WORK, day=MONDAY).values()

    assert AWAITED_WORK.proof_text in asked.text
    assert asked.proof is None
    assert asked.returns_after == AWAITED_WORK.returns_after
    assert asked.links[0].title == "Cache the simulator's build"
    assert [option.key for option in asked.options if option.recommended] == [
        WaitsForOption.YES
    ]


def test_without_a_match_the_owner_says_when_it_is_time(mornings: AskingMornings):
    """
    Nothing is recommended, because nothing was seen.
    """
    unknown = replace(
        AWAITED_WORK, returns_after=ReturnCondition(event=ReturnEvent.ASKED)
    )
    [asked] = mornings.ask(unknown, day=MONDAY).values()

    assert [option.key for option in asked.options] == [
        WaitsForOption.YES,
        WaitsForOption.LATER,
        WaitsForOption.ANOTHER,
        WaitsForOption.DAY,
    ]
    assert not any(option.recommended for option in asked.options)


def test_work_that_waits_for_each_other_is_asked_about_after_an_answer(
    mornings: AskingMornings,
):
    """
    That the right work was found is what made them wait for each other.
    """
    [identifier] = mornings.ask(AWAITED_WORK, day=MONDAY)
    mornings.answer(identifier=identifier, option=WaitsForOption.YES, day=MONDAY)
    circle = replace(
        AWAITED_WORK,
        proof_text=None,
        returns_after=replace(AWAITED_WORK.returns_after, event=ReturnEvent.ASKED),
    )

    [asked] = mornings.ask(circle, day=MONDAY + timedelta(days=1)).values()

    assert asked.returns_after == circle.returns_after
    assert asked.links[0].title == "Cache the simulator's build"
    assert [option.key for option in asked.options] == [
        WaitsForOption.YES,
        WaitsForOption.LATER,
        WaitsForOption.ANOTHER,
        WaitsForOption.DAY,
    ]


def test_an_entry_other_work_waits_for_says_so_first(making: PageMaking):
    """
    With the title of the work the owner put off.
    """
    awaited = next(
        entry
        for entry in making.daily_list.entries
        if isinstance(entry.work, ItemReference)
    )
    SnoozedWorks(
        works=(
            SnoozedWork(
                work=AWAITED_WORK.work,
                until=None,
                reason="not now",
                waits_for="after that",
                returns_after=ReturnCondition(
                    work=awaited.work, event=ReturnEvent.DONE
                ),
            ),
        )
    ).write_to(folder=making.private)
    making.make()
    entry = next(entry for entry in making.entries if entry.work == awaited.work)

    assert entry.reasons[0] == ShownReason(
        text="You said “Write the evaluation chapter” waits for it.",
        basis=EvidenceBasis.OPINION,
    )


@pytest.mark.parametrize(
    ("strength", "introduction"),
    [
        (NeedStrength.BLOCKED, "You said on 20 January that you could not go on"),
        (NeedStrength.WOULD_HAVE_HELPED, "You said on 20 January that it would"),
        (NeedStrength.WAS_THERE, None),
    ],
)
def test_what_the_owner_said_of_needing_an_entry_is_quoted(
    making: PageMaking, strength: NeedStrength, introduction: str | None
):
    """
    With enough of a long answer to hold its point, and not when they could do without
    it.
    """
    work = making.daily_list.entries[0].work
    words = (
        "It decides what the plan is for, and I would have started the plan as it "
        "stood without checking it"
    )
    problem = Problem(
        identifier=Problem.identifier_of_work(work=work),
        statement="What it would have solved",
        occurrences=(met(date(2030, 1, 20), strength, instead=words),),
    )
    Problems(problems=(problem,)).write_to(folder=making.private)
    making.make()
    entry = next(entry for entry in making.entries if entry.work == work)

    assert [
        (reason.text.startswith(introduction or "You said on"), reason.basis)
        for reason in entry.reasons
        if words in reason.text
    ] == ([] if introduction is None else [(True, EvidenceBasis.ONCE)])


def test_work_the_owner_put_off_for_an_entry_is_named_once(making: PageMaking):
    """
    Not again as work of the goal that cannot start before it.
    """
    awaited = next(
        entry.work
        for entry in making.daily_list.entries
        if isinstance(entry.work, ItemReference)
    )
    [goal, *_] = Goals.read_from(folder=making.private).goals
    Goals(
        goals=(replace(goal, works=(AWAITED_WORK.work,), state=GoalState.ACTIVE),)
    ).write_to(folder=making.private)
    Observations(
        works=(ObservedWork(work=AWAITED_WORK.work, waits_for=(awaited,)),)
    ).write_to(folder=making.private)

    def reasons_naming_the_chapter() -> list[str]:
        """
        What the awaited entry says of the chapter.
        """
        making.make()
        [entry] = [entry for entry in making.entries if entry.work == awaited]
        return [reason.text for reason in entry.reasons if "chapter" in reason.text]

    before = reasons_naming_the_chapter()
    SnoozedWorks(
        works=(
            SnoozedWork(
                work=AWAITED_WORK.work,
                until=None,
                reason="not now",
                waits_for="after that",
                returns_after=ReturnCondition(work=awaited, event=ReturnEvent.DONE),
            ),
        )
    ).write_to(folder=making.private)

    assert [before, reasons_naming_the_chapter()] == [
        ["“Write the evaluation chapter” cannot start before it."],
        ["You said “Write the evaluation chapter” waits for it."],
    ]


# %% wishes


@pytest.mark.parametrize(
    ("direction", "area_name", "setting"),
    [
        (PreferenceDirection.LESS, "thesis", SettingIdentifier.PHD_LEAST_SHARE),
        (PreferenceDirection.MORE, "tooling", SettingIdentifier.TOOLS_MOST_SHARE),
        (PreferenceDirection.MORE, "thesis", None),
        (PreferenceDirection.LESS, "tooling", None),
    ],
)
def test_a_wish_a_share_holds_back_names_the_setting(
    making: PageMaking,
    direction: PreferenceDirection,
    area_name: str,
    setting: SettingIdentifier | None,
):
    """
    The PhD is behind its least share, and the own tools have used up their most.
    """
    for file in DailyListDataset.COUNTED_INPUTS.value.iterdir():
        shutil.copy(file, making.private)
    SnoozedWorks().write_to(folder=making.private)
    path = PageDocumentPath(collection=PageCollection.PREFERENCES, identifier="wish")
    Preferences(
        preferences=(
            Preference(
                text="A wish.",
                direction=direction,
                focus_area_names=(area_name,),
                stated_on=MONDAY,
                last_day=None,
                page_answer=path,
            ),
        )
    ).write_to(folder=making.private)
    making.make(day=date(2030, 1, 24))

    assert [
        (held.preference, held.setting) for held in making.today.preferences_held_back
    ] == ([] if setting is None else [(path.identifier, setting)])


def test_a_wish_without_an_end_is_asked_about_on_the_page(mornings: AskingMornings):
    """
    An answer once given is not asked for again.
    """
    question = replace(
        raised(QuestionKind.STILL_WANTED, "More teaching"),
        goal_identifier=None,
        preference_identifier="more-teaching",
        proof_text="You said so on 26 November 2029.",
    )
    [(identifier, asked)] = mornings.ask(question, day=MONDAY).items()
    mornings.answer(identifier=identifier, option=StillWantedOption.KEEP, day=MONDAY)

    assert asked.preference == "more-teaching"
    assert [option.key for option in asked.options] == [
        StillWantedOption.KEEP,
        StillWantedOption.DROP,
    ]
    assert mornings.ask(question, day=MONDAY + timedelta(days=1)) == {}


# %% comparisons


@dataclass(kw_only=True)
class ComparisonMornings:
    """
    Mornings whose page asks the comparisons drawn once.
    """

    making: PageMaking
    """
    The morning's inputs.
    """

    drawn: list[str]
    """
    The names of the drawn comparisons, in the order to ask them.
    """

    page: dict[str, dict[str, Any]] = field(default_factory=dict)
    """
    The comparisons and their answers on the page.
    """

    def make(self) -> dict[str, list[str]]:
        """
        Copy the page, make it anew and copy it back.

        :return: The comparisons on it by their set, both in the page's order.
        """
        drawn = [
            {
                "path": f"pairs/{name}",
                "data": {
                    "set": "all of them",
                    "order": 1,
                    "question": "Which one?",
                    "left": {"title": f"{name} on the left", "text": "It is one."},
                    "right": {"title": f"{name} on the right", "text": "It is too."},
                },
            }
            for name in self.drawn
        ]
        file = self.making.folder / "drawn.json"
        TextFile(path=file).write(text=json.dumps(drawn))
        exported = self.making.folder / "exported"
        CopiedPage(folder=exported).hold_only(documents=self.page)
        manifest = self.making.make_from_list(exported=exported, comparisons=file)
        pairs = self.making.documents(
            collection=PageCollection.PAIRS, kind=PairDocument
        )
        assert DocumentChange.CHANGED not in {
            listed.change
            for listed in manifest.documents
            if listed.path.collection is PageCollection.PAIRS
        }
        self.page |= {f"pairs/{name}": pair.to_json() for name, pair in pairs.items()}
        names_by_set: dict[str, list[str]] = {}
        for name in sorted(pairs, key=lambda name: pairs[name].order):
            names_by_set.setdefault(pairs[name].set, []).append(name)
        return names_by_set

    def answer(self, *names: str) -> None:
        """
        :param names: The comparisons the owner answers.
        """
        for name in names:
            self.page[f"pair_answers/{name}"] = {
                "answer": "left",
                "ms": 900,
                "at": "2030-01-21T08:00:00Z",
            }


@pytest.fixture
def comparing(making: PageMaking) -> ComparisonMornings:
    """
    Thirty comparisons drawn and none on the page.
    """
    return ComparisonMornings(
        making=making, drawn=[f"p{number:03}" for number in range(1, 31)]
    )


def test_the_next_comparisons_are_there_before_the_last_begun_set_is_used_up(
    comparing: ComparisonMornings,
):
    """
    A set of twelve, one more once the first is begun, the rest after that.
    """
    first, second, rest = (
        comparing.drawn[:12],
        comparing.drawn[12:24],
        comparing.drawn[24:],
    )

    assert comparing.make() == {"2030-01-21-1": first}
    comparing.answer(first[0])
    two_sets = comparing.make()
    assert two_sets == {"2030-01-21-1": first, "2030-01-21-2": second}
    comparing.answer(*first[1:])
    assert comparing.make() == two_sets
    comparing.answer(second[0])
    assert comparing.make() == two_sets | {"2030-01-21-3": rest}
    comparing.answer(rest[0])
    assert comparing.make() == two_sets | {"2030-01-21-3": rest}


@pytest.mark.parametrize(
    ("last", "following"),
    [
        ("2030-01-20-9", "2030-01-21-1"),
        ("2030-01-21-9", "2030-01-21-10"),
        ("2030-02-01-1", "2030-02-01-2"),
        ("trial", "trial-2"),
    ],
)
def test_the_next_set_sorts_after_the_last(
    comparing: ComparisonMornings, last: str, following: str
):
    """
    Whatever the last was called, and a number counts as one.
    """
    asked, *_ = comparing.drawn
    side = {"title": "One of them", "text": "It is one."}
    comparing.page[f"pairs/{asked}"] = {
        "left": side,
        "right": side,
        "question": "Which one?",
        "set": last,
        "order": 1,
    }
    comparing.answer(asked)

    assert list(comparing.make()) == [last, following]


def test_without_a_copy_of_the_page_no_comparison_is_written(making: PageMaking):
    """
    Nothing says which were asked already.
    """
    file = making.folder / "drawn.json"
    side = {"title": "One of them"}
    TextFile(path=file).write(
        text=json.dumps([{"path": "pairs/p1", "data": {"left": side, "right": side}}])
    )
    manifest = making.make_from_list(comparisons=file)

    assert PageCollection.PAIRS not in {
        listed.path.collection for listed in manifest.documents
    }
