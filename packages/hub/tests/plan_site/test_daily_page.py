"""
Tests for the ``daily-page`` command: an invented person's list as the documents of
their page.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest

from basstler.json_model import ValidatedJSONModel
from basstler.plan_site.daily_list import DailyList
from basstler.plan_site.daily_page_command import write_daily_page
from basstler.plan_site.private_ranking_command import (
    PrivateRankingSettings,
    write_daily_list,
)
from basstler.recommender.day_plan import HiddenReason
from basstler.recommender.locations import PageEditionFile
from basstler.recommender.owner_settings import (
    OwnerSettings,
    PhdScopeSetting,
    ToolsMostShare,
)
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import (
    FeedbackAction,
    NeedCountDocument,
    RecommendationDocument,
    SettingDocument,
    TodayDocument,
    WeeklyFindingDocument,
)
from basstler.recommender.page_edition import DocumentChange, PageManifest
from basstler.recommender.page_export import LIST_DOCUMENT, PageExport
from basstler.recommender.phd_problem import PhdProblem, ServedParts
from basstler.recommender.private_inputs import (
    EvidenceBasis,
    NeedStrength,
    OccurrenceOrigin,
    Problem,
    ProblemOccurrence,
    Problems,
)
from basstler.recommender.work_findings import (
    FindingBasis,
    FindingConfidence,
    WorkFinding,
    WorkFindings,
)
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DailyListDataset, PriorityPolicyFile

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
            recommendations=DailyListDataset.RECOMMENDATIONS.value,
            output=self.list_file,
        )
        return self.make_from_list(exported=exported)

    def make_from_list(self, *, exported: Path | None = None) -> PageManifest:
        """
        :param exported: The page as it is.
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
    without_place = making.daily_list.hidden[HiddenReason.RANKED_LOWER]
    hidden = sum(counted.count for counted in making.today.hidden)

    assert making.today.total == making.today.shown + without_place + hidden
    assert making.today.shown == len(making.entries)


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


def test_at_most_three_findings_are_shown(making: PageMaking):
    """
    The most urgent ones.
    """
    assert making.today.findings == making.daily_list.plain_findings[:3]
    assert len(making.daily_list.plain_findings) > 3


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
    After the day it is needed by, and before what the owner merely wishes.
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
        EvidenceBasis.OPINION,
    ]
    assert first.reasons[1].text == judged.explanation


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
    first, *_ = making.daily_list.entries
    [served] = ServedParts.read_from(folder=DailyListDataset.SERVING_INPUTS.value).works
    ServedParts(works=(replace(served, work=first.work),)).write_to(
        folder=making.private
    )

    making.make()

    [entry] = [entry for entry in making.entries if entry.work == first.work]
    question = problem.part_by_identifier[served.part].question
    assert any(question in reason.text for reason in entry.reasons)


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
    any_entry, *_ = (exported / PageCollection.RECOMMENDATIONS).iterdir()
    shutil.copy(any_entry, exported / GONE.file)
    return exported


def test_an_entry_that_left_the_list_leaves_the_page(
    making: PageMaking, page_with_gone_entry: Path
):
    """
    Nothing shows it any more.
    """
    manifest = making.make(exported=page_with_gone_entry)

    assert [
        document.change for document in manifest.documents if document.path == GONE
    ] == [DocumentChange.DELETE]


@pytest.mark.parametrize(
    ("answered_on", "is_kept"), [("2030-01-07", True), ("2030-01-06", False)]
)
def test_an_entry_answered_lately_stays(
    making: PageMaking, page_with_gone_entry: Path, answered_on: str, is_kept: bool
):
    """
    On no day's list, so that its answer can still be changed for two weeks.
    """
    making.export(
        feedback={
            "item": GONE.identifier,
            "day": answered_on,
            "action": FeedbackAction.NEEDED,
            "at": f"{answered_on}T08:00:00Z",
        }
    )

    making.make(exported=page_with_gone_entry)

    entries = making.documents(
        collection=PageCollection.RECOMMENDATIONS, kind=RecommendationDocument
    )
    assert (GONE.identifier in entries) is is_kept
    if is_kept:
        assert entries[GONE.identifier].day is None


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
