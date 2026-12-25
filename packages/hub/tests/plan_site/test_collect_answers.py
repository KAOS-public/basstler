"""
Tests for the ``collect-answers`` command over an invented person's page.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, tzinfo
from pathlib import Path
from typing import Any

import pytest

from basstler.plan_site import daily_page_command
from basstler.plan_site.daily_page_command import collect_answers
from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.extra_work import ExtraWork, ExtraWorks
from basstler.recommender.exceptions import (
    PageExportIncomplete,
    PageExportMissing,
    PageExportUnreadable,
)
from basstler.recommender.goals import GoalState, WorkResult
from basstler.recommender.locations import PageExportFile
from basstler.recommender.new_ideas import NewIdeaAllowance
from basstler.recommender.noted_work import (
    NotedArea,
    NotedKind,
    NotedLength,
    WorkNote,
    WorkNotes,
)
from basstler.recommender.observations import Observations, ObservedWork
from basstler.recommender.owner_settings import (
    EntriesADay,
    NewWorkRule,
    OwnerSettings,
    ToolsMostShare,
)
from basstler.recommender.page_answers import (
    FindingVerdict,
    QuestionKind,
    RightPlace,
)
from basstler.recommender.page_document import (
    PageCollection,
    PageDocumentPath,
    PageDocumentPathText,
)
from basstler.recommender.page_documents import QuestionDocument
from basstler.recommender.page_export import StatedCollection
from basstler.recommender.private_files import AnsweredFiles
from basstler.recommender.private_inputs import (
    Correction,
    Corrections,
    EvidenceBasis,
    LostTime,
    NeedStrength,
    PreferenceDirection,
    Problem,
    Problems,
    SetAsideReason,
    UndecidedVerdict,
    WorkComparison,
    WorkStep,
)
from basstler.recommender.shown_days import (
    ShownDays,
    ShownEntry,
    ShownQuestion,
)
from basstler.recommender.work_reference import (
    ExtraWorkReference,
    WorkReference,
    WorkReferenceText,
)
from basstler.recommender.work_task import TaskKind
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DailyListDataset, PriorityPolicyFile
from basstler_testing.copied_page import CopiedPage

MONDAY = date(2030, 1, 21)
"""
The day the answers are collected.
"""

DOCUMENTS: dict[str, dict[str, Any]] = json.loads(
    TextFile(path=DailyListDataset.EXPORTED_PAGE.value).read()
)
"""
The dataset's page.
"""


def path_named(name: str) -> PageDocumentPath:
    """
    :param name: A document, as the database names it.
    :return: The document.
    """
    return PageDocumentPathText().read(value=name, read=None)


def work_named(name: str) -> WorkReference:
    """
    :param name: A piece of work, as a file names it.
    :return: The work.
    """
    return WorkReferenceText().read(value=name, read=None)


class PageFolder:
    """
    A folder a page is exported to again and again, beside a private folder.
    """

    def __init__(self, *, folder: Path) -> None:
        self.exported = folder / "exported"
        self.copied = CopiedPage(folder=self.exported)
        self.private = Path(
            shutil.copytree(DailyListDataset.PRIVATE_FOLDER.value, folder / "private")
        )

    def collect(
        self, documents: dict[str, Any], *, day: date | None = MONDAY
    ) -> AnsweredFiles:
        """
        :param documents: The page's documents by their paths.
        :param day: The day of the run, ``None`` to leave it to the clock.
        :return: The private files after collecting them.
        """
        self.copied.hold_only(documents=documents)
        return self.collect_copied(day=day)

    def collect_copied(self, *, day: date | None = MONDAY) -> AnsweredFiles:
        """
        :param day: The day of the run, ``None`` to leave it to the clock.
        :return: The private files after collecting what the folder holds.
        """
        collect_answers(
            private_folder=self.private,
            policy=PriorityPolicyFile.MORNING.value,
            exported=self.exported,
            pair_key=DailyListDataset.PAIR_KEY.value,
            time_zone="Europe/Berlin",
            day=day,
        )
        return AnsweredFiles.read_from(folder=self.private)

    @property
    def texts(self) -> dict[str, str]:
        """
        The text of each private file.
        """
        return {
            file.name: TextFile(path=file).read() for file in self.private.iterdir()
        }


@pytest.fixture
def page(tmp_path: Path) -> PageFolder:
    """
    Nothing exported yet.
    """
    return PageFolder(folder=tmp_path)


@pytest.fixture
def collected(page: PageFolder) -> AnsweredFiles:
    """
    The private files with the dataset's answers.
    """
    return page.collect(DOCUMENTS)


def problem_named(files: AnsweredFiles, identifier: str) -> Problem:
    """
    :param files: The private files.
    :param identifier: A problem.
    :return: The problem.
    """
    [problem] = [
        problem
        for problem in files.problems.problems
        if problem.identifier == identifier
    ]
    return problem


# %% needs


def test_a_need_becomes_a_problem_of_its_own_on_the_owners_day(
    collected: AnsweredFiles,
):
    """
    Written at half past eleven at night in UTC, which is the next day in Berlin; the
    solution it names is only kept.
    """
    need = DOCUMENTS["needs/lost-experiment"]
    problem = problem_named(collected, "need-lost-experiment")
    [occurrence] = problem.occurrences

    assert problem.statement == need["problem"]
    assert occurrence.day == MONDAY
    assert occurrence.strength is NeedStrength.BLOCKED
    assert occurrence.lost_time is LostTime.DAY_OR_MORE
    assert occurrence.named_solution == need["solution"]


def test_a_need_says_by_when_it_has_to_be_ready(page: PageFolder):
    """
    The day reaches the problem the need makes.
    """
    need = DOCUMENTS["needs/lost-experiment"] | {"readyBy": "2030-02-22"}
    files = page.collect({"needs/lost-experiment": need})

    assert problem_named(files, "need-lost-experiment").ready_by == date(2030, 2, 22)


def test_a_strength_nobody_knows_is_not_stated(collected: AnsweredFiles):
    """
    And the need still counts.
    """
    [occurrence] = problem_named(collected, "need-odd-words").occurrences

    assert occurrence.strength is NeedStrength.NOT_STATED


def test_a_likely_match_is_proposed_and_not_merged(
    page: PageFolder, caplog: pytest.LogCaptureFixture
):
    """
    Both problems are about rebuilding and an experiment.
    """
    files = page.collect(DOCUMENTS)
    proposals = [line for line in caplog.messages if line.startswith("may be the same")]

    assert len(proposals) == 1
    assert "'need-lost-experiment'" in proposals[0]
    assert "'slow-build'" in proposals[0]
    assert problem_named(files, "need-lost-experiment").occurrences


def test_a_need_a_reader_moved_to_another_problem_stays_there(page: PageFolder):
    """
    With the area the reader gave it, and the words changed on the page since.
    """
    files = page.collect(DOCUMENTS)
    own = problem_named(files, "need-lost-experiment")
    [moved] = own.occurrences
    problems = files.problems.to_json()
    for problem in problems["problems"]:
        if problem["id"] == own.identifier:
            problem["occurrences"] = []
        if problem["id"] == "slow-build":
            problem["occurrences"].append(
                {**moved.to_json(), "focus_area_name": "tooling"}
            )
    Problems.from_json(data=problems).write_to(folder=page.private)
    need = {**DOCUMENTS["needs/lost-experiment"], "instead": "I read a paper."}
    again = page.collect({**DOCUMENTS, "needs/lost-experiment": need})

    assert own.identifier not in [
        problem.identifier for problem in again.problems.problems
    ]
    assert [
        (occurrence.focus_area_name, occurrence.instead)
        for occurrence in problem_named(again, "slow-build").occurrences
        if occurrence.page_answer == moved.page_answer
    ] == [("tooling", "I read a paper.")]


# %% the buttons


def test_needing_an_entry_counts_for_the_problem_it_solves(collected: AnsweredFiles):
    """
    The cached build is judged to solve the slow build, so that problem was met; the
    entry's title is only the named solution.
    """
    last = problem_named(collected, "slow-build").occurrences[-1]

    assert last.page_answer == path_named("feedback/build-needed")
    assert last.named_solution == DOCUMENTS["recommendations/faster-build"]["title"]


def test_needing_an_entry_that_solves_no_known_problem_makes_one(
    collected: AnsweredFiles,
):
    """
    One for the work, however often it is needed.
    """
    problem = problem_named(collected, "need-owner--repo--thesis--figure-script")

    assert [occurrence.page_answer for occurrence in problem.occurrences] == [
        path_named("feedback/figures-needed")
    ]


def test_not_now_puts_work_off(collected: AnsweredFiles):
    """
    Until the day given, for good, and for the setting's seven days without a day.
    """
    until_by_answer = {
        snoozed.page_answer.identifier: (snoozed.until, snoozed.reason)
        for snoozed in collected.snoozed.works
    }

    assert until_by_answer["figures-not-now"] == (
        date(2030, 1, 28),
        "after: the data is in; no hurry",
    )
    assert until_by_answer["timetable-not-now"][0] is None
    assert until_by_answer["build-not-now"][0] == date(2030, 1, 28)


FIGURES_WORK = work_named("owner/repo:thesis/figure-script")
"""
The work an answer puts off.
"""


def not_now(**detail: Any) -> dict[str, dict[str, Any]]:
    """
    :param detail: Until when the figures are put off.
    :return: The page with that one answer.
    """
    answer = DOCUMENTS["feedback/figures-not-now"] | {"detail": detail}
    return {
        "recommendations/figure-script": DOCUMENTS["recommendations/figure-script"],
        "feedback/figures-not-now": answer,
    }


def test_work_put_off_until_something_happened_gets_no_guessed_day(page: PageFolder):
    """
    The words are kept to be asked about.
    """
    [put_off] = page.collect(
        not_now(until="after", after="The menu is merged.")
    ).snoozed.works

    assert (put_off.work, put_off.until) == (FIGURES_WORK, None)
    assert put_off.waits_for == "The menu is merged."
    assert put_off.returns_after is None


def test_work_is_put_off_until_the_day_chosen(page: PageFolder):
    """
    Any day of the date field.
    """
    [put_off] = page.collect(not_now(until="day", untilDay="2030-03-05")).snoozed.works

    assert put_off.until == date(2030, 3, 5)


MENU_MERGED = {
    "work": "owner/repo:toolbox/menu",
    "pull_request_number": 41,
    "event": "merged",
}
"""
The end of other work, as a question proposes it.
"""


def waiting_question(**fields: Any) -> dict[str, dict[str, Any]]:
    """
    :param fields: What the question proposes.
    :return: The question which work the figures wait for.
    """
    return {
        "questions/waits": {
            "day": "2030-01-21",
            "order": 1,
            "kind": "waits_for",
            "title": "Draw the figures",
            "text": "Right?",
            "options": [
                {"key": key, "text": key} for key in ("yes", "another", "day", "later")
            ],
            "note_allowed": True,
            "work": "owner/repo:thesis/figure-script",
            "asked_on": "2030-01-21",
            **fields,
        }
    }


@pytest.mark.parametrize(
    ("proposal", "option", "fields", "held"),
    [
        (MENU_MERGED, "yes", {}, {"returns_after": MENU_MERGED}),
        ({"event": "asked"}, "yes", {}, {"until": "2030-01-21"}),
        (MENU_MERGED, "day", {"day": "2030-02-04"}, {"until": "2030-02-04"}),
        (
            MENU_MERGED,
            "another",
            {"note": "The colours."},
            {"waits_for": "The colours."},
        ),
    ],
    ids=["the right work", "it happened", "a day instead", "other work"],
)
def test_the_owner_says_what_put_off_work_waits_for(
    page: PageFolder,
    proposal: dict[str, Any],
    option: str,
    fields: dict[str, Any],
    held: dict[str, Any],
):
    """
    Their last word on it holds, whatever they wrote with the button.
    """
    files = page.collect(
        not_now(until="after", after="The menu is merged.")
        | waiting_question(returns_after=proposal)
        | answered("waits", option, hour=9, **fields)
    )
    last = files.snoozed.last_about(
        work_name=WorkReferenceText().caseless_name_of(reference=FIGURES_WORK)
    ).to_json()
    nothing = {"until": None}

    assert {
        key: last[key] for key in ("until", "waits_for", "returns_after") if key in last
    } == nothing | held


@pytest.mark.parametrize("option", ["another", "day"])
def test_an_answer_that_names_nothing_leaves_work_put_off(
    page: PageFolder, option: str
):
    """
    Other work without its name, and a day without one, change nothing.
    """
    documents = not_now(until="after", after="The menu is merged.") | waiting_question(
        returns_after=MENU_MERGED
    )
    before = page.collect(documents).snoozed

    assert page.collect(documents | answered("waits", option)).snoozed == before


@pytest.mark.parametrize(
    ("detail", "is_not_needed"),
    [
        ({"strength": "was_there", "instead": "It is only a convenience."}, True),
        ({"strength": "was_there", "note": "I didn\u2019t need it."}, True),
        ({"strength": "was_there", "instead": "I looked at the old one."}, False),
        ({"strength": "blocked", "instead": "I went on without it."}, False),
        ({"strength": "would_have_helped", "note": "It is not needed."}, False),
    ],
)
def test_work_used_only_because_it_was_there_is_said_to_be_little_needed(
    page: PageFolder, detail: dict[str, Any], is_not_needed: bool
):
    """
    Only where the owner's words say so, and never when it stopped them.
    """
    answer = DOCUMENTS["feedback/figures-not-now"] | {
        "action": "needed",
        "detail": detail,
    }
    files = page.collect(not_now() | {"feedback/figures-needed": answer})

    assert [given.work for given in files.page_answers.not_needed] == (
        [FIGURES_WORK] if is_not_needed else []
    )


def about_figures(*, task_kind: TaskKind, **answer: Any) -> dict[str, dict[str, Any]]:
    """
    :param task_kind: What the entry about the figures asks of the owner.
    :param answer: What they answered, by its fields.
    :return: The page with that entry and only that answer.
    """
    entry = DOCUMENTS["recommendations/figure-script"]
    return not_now() | {
        "recommendations/figure-script": entry
        | {"task_kind": task_kind, "question": "Who would miss it?"},
        "feedback/figures-not-now": DOCUMENTS["feedback/figures-not-now"]
        | {"detail": {}}
        | answer,
    }


def test_a_sentence_answers_the_question_of_its_entry(page: PageFolder):
    """
    It says nothing about whether the work is done.
    """
    files = page.collect(
        about_figures(
            task_kind=TaskKind.ANSWER,
            action="answer",
            detail={"note": " My supervisor would. "},
        )
    )

    [answer] = files.page_answers.sentences
    assert (answer.work, answer.question, answer.words) == (
        FIGURES_WORK,
        "Who would miss it?",
        "My supervisor would.",
    )
    assert answer.work_name not in files.work_log.days_by_work_name


def test_an_answer_without_a_sentence_answers_nothing(page: PageFolder):
    """
    The question stays open.
    """
    documents = about_figures(
        task_kind=TaskKind.ANSWER, action="answer", detail={"note": " "}
    )

    assert page.collect(documents).page_answers.sentences == ()


@pytest.mark.parametrize(
    ("task_kind", "is_finished"),
    [
        (TaskKind.REVIEW, False),
        (TaskKind.ANSWER, False),
        (TaskKind.DECIDE, False),
        (TaskKind.READ, False),
        (TaskKind.BUILD, True),
    ],
)
def test_a_step_that_was_done_does_not_finish_its_work(
    page: PageFolder, task_kind: TaskKind, is_finished: bool
):
    """
    What was reviewed, answered, decided or read goes on, and the step is remembered.
    """
    files = page.collect(about_figures(task_kind=task_kind, action="done"))

    name = WorkReferenceText().caseless_name_of(reference=FIGURES_WORK)
    log = files.work_log
    assert (name in log.finished_day_by_work_name) is is_finished
    assert log.last_day_by_step[WorkStep(work_name=name, task_kind=task_kind)] == MONDAY


def test_done_work_goes_into_the_work_log_for_each_of_its_areas(
    collected: AnsweredFiles,
):
    """
    As many points as the entry said it counts for each; the log's own entries stay.
    """
    done = [
        (work.page_answer.identifier, work.focus_area_name, work.points, work.day)
        for work in collected.work_log.work_done
        if work.page_answer is not None
    ]

    assert done == [
        ("build-done", "tooling", 1, MONDAY),
        ("build-done", "startup", 1, MONDAY),
        ("chapter-done", "thesis", 4, MONDAY),
    ]
    assert len(collected.work_log.work_done) == len(done) + 4
    assert collected.work_log.work_done[-1].task_kind is TaskKind.BUILD


def test_done_work_of_no_known_area_is_done_and_counts_for_no_share(
    collected: AnsweredFiles,
):
    """
    Nothing says which share it belongs to, and it is no more open for that.
    """
    [done] = collected.work_log.without_area

    assert done.page_answer == path_named("feedback/timetable-done")
    assert collected.work_log.last_day_by_work_name[done.work_name] == MONDAY
    assert done.page_answer not in {
        snoozed.page_answer for snoozed in collected.snoozed.works
    }


def test_a_wrong_rank_is_kept_as_said(collected: AnsweredFiles):
    """
    With the owner's words.
    """
    [place] = collected.page_answers.places

    assert (place.right_place, place.note, place.day) == (
        RightPlace.LOWER,
        "After the figures.",
        MONDAY,
    )


# %% the rest of the page


def test_a_wish_for_an_area_of_the_page_names_the_policys(collected: AnsweredFiles):
    """
    The page's PhD is the policy's one area with a least share.

    A wish ended today had its last effect yesterday.
    """
    wishes = {
        wish.page_answer.identifier: (
            wish.focus_area_names,
            wish.direction,
            wish.last_day,
        )
        for wish in collected.preferences.preferences
        if wish.page_answer is not None
    }

    assert wishes == {
        "more-thesis": (("thesis",), PreferenceDirection.MORE, date(2030, 2, 28)),
        "ended-early": (("teaching",), PreferenceDirection.LESS, date(2030, 1, 20)),
    }


@pytest.mark.parametrize("until", [{}, {"until": None}, {"until": ""}])
def test_a_wish_without_an_end_holds_until_it_is_changed(
    page: PageFolder, until: dict[str, Any]
):
    """
    Whichever way the page leaves the last day out.
    """
    wish = {
        key: given
        for key, given in DOCUMENTS["preferences/more-thesis"].items()
        if key != "until"
    }
    files = page.collect({"preferences/more-thesis": wish | until})
    [held] = [
        preference
        for preference in files.preferences.in_effect_on(day=date(2035, 1, 1))
        if preference.page_answer is not None
    ]

    assert (held.last_day, held.stated_on) == (None, MONDAY)


def test_a_wish_for_no_area_waits_for_a_reader(collected: AnsweredFiles):
    """
    It moves nothing until then.
    """
    [wish] = collected.preferences.unplaced

    assert wish.text == DOCUMENTS["preferences/fewer-emails"]["text"]


def test_comparisons_are_written_as_orders_are_scored(collected: AnsweredFiles):
    """
    Undecided ones apart, the pair asked twice only once.
    """
    [comparison] = [
        comparison
        for comparison in collected.comparisons.comparisons
        if comparison.page_answer is not None
    ]

    assert comparison == WorkComparison(
        preferred=work_named("owner/repo:thesis/evaluation-chapter"),
        other=work_named("owner/repo#4"),
        page_answer=path_named("pair_answers/p1"),
    )
    assert [undecided.verdict for undecided in collected.comparisons.undecided] == [
        UndecidedVerdict.CANNOT_TELL,
        UndecidedVerdict.SAME,
    ]


def test_an_answer_to_a_question_corrects_its_work(collected: AnsweredFiles):
    """
    Work still wanted is open as of that day; finished work is set aside, with the size
    its correction already gave it.
    """
    correction_by_work = {
        correction.work: correction for correction in collected.corrections.corrections
    }
    figures = correction_by_work[work_named("owner/repo:thesis/figure-script")]
    theme = correction_by_work[work_named("owner/repo:toolbox/new-theme")]

    assert (figures.still_open_on, figures.set_aside) == (MONDAY, None)
    assert (theme.set_aside.reason, theme.size_bucket_name) == (
        SetAsideReason.DONE_ELSEWHERE,
        "L",
    )
    assert sorted(answer.kind for answer in collected.page_answers.questions) == [
        QuestionKind.FINISHED,
        QuestionKind.STILL_WANTED,
    ]


def test_an_answer_to_a_finding_is_kept(collected: AnsweredFiles):
    """
    With its note.
    """
    [answer] = collected.page_answers.findings

    assert (answer.verdict, answer.note) == (FindingVerdict.TRY_IT, "From next week.")


def test_only_a_value_the_page_offers_sets_a_setting(collected: AnsweredFiles):
    """
    Three entries a day are offered, 35 percent for the own tools are not.
    """
    assert collected.settings.in_effect(kind=EntriesADay) == EntriesADay(
        value=3,
        confirmed=True,
        changed_at=datetime(2030, 1, 21, 8, tzinfo=UTC),
        page_answer=path_named("setting_answers/entries_a_day"),
    )
    assert collected.settings.written(kind=ToolsMostShare) is None


def entries_chosen(*, value: int, hour: int) -> dict[str, dict[str, Any]]:
    """
    :param value: How many entries a day.
    :param hour: The hour of the day it was chosen in.
    :return: The choice as the page stores it, by its path.
    """
    moment = datetime(2030, 1, 21, hour, tzinfo=UTC).isoformat()
    return {
        "setting_answers/entries_a_day": {
            "value": value,
            "at": moment,
            "changedAt": moment,
        }
    }


def write_entries(*, private: Path, hour: int | None) -> None:
    """
    Say in the settings file that the owner wants seven entries a day.

    :param private: The private folder.
    :param hour: The hour of the day they chose it in, ``None`` when nothing says.
    """
    changed_at = None if hour is None else datetime(2030, 1, 21, hour, tzinfo=UTC)
    written = EntriesADay(value=7, confirmed=True, changed_at=changed_at)
    OwnerSettings(settings=(written,)).write_to(folder=private)


@pytest.mark.parametrize(
    ("file_hour", "value"),
    [(None, 3), (7, 3), (8, 7), (9, 7)],
    ids=["nobody knows when", "before", "at once", "after"],
)
def test_the_newest_choice_of_a_setting_holds(
    page: PageFolder,
    caplog: pytest.LogCaptureFixture,
    file_hour: int | None,
    value: int,
):
    """
    Whether it was made on the page or in the file, which is named when it is newer.
    """
    write_entries(private=page.private, hour=file_hour)
    files = page.collect(entries_chosen(value=3, hour=8))
    is_refused = any("settings.json is newer" in line for line in caplog.messages)

    assert files.settings.in_effect(kind=EntriesADay).value == value
    assert is_refused == (value == 7)


@pytest.mark.parametrize("is_in_file", [True, False])
def test_an_undone_choice_of_a_setting_gives_back_what_held_before(
    page: PageFolder, caplog: pytest.LogCaptureFixture, is_in_file: bool
):
    """
    However often it was changed on the page in between.
    """
    if is_in_file:
        write_entries(private=page.private, hour=7)
    before = AnsweredFiles.read_from(folder=page.private).settings
    page.collect(entries_chosen(value=3, hour=8))
    page.collect(entries_chosen(value=5, hour=9))
    caplog.clear()
    files = page.collect({"setting_answers/snooze_days": {}})
    value = before.in_effect(kind=EntriesADay).value

    assert files.settings == before
    assert any(
        line.endswith(f"the answer was deleted; back to {value}")
        for line in caplog.messages
    )


def test_the_day_of_the_run_is_the_owners(
    page: PageFolder, monkeypatch: pytest.MonkeyPatch
):
    """
    Just after midnight there, while it is still the day before elsewhere.
    """
    moment = datetime(2030, 1, 20, 23, 30, tzinfo=UTC)

    class RunAtNight(datetime):
        """
        A clock that stands still.
        """

        @classmethod
        def now(cls, tz: tzinfo | None = None) -> datetime:
            """
            :param tz: The time zone asked for.
            :return: The moment there.
            """
            return moment.astimezone(tz)

    monkeypatch.setattr(daily_page_command, "datetime", RunAtNight)
    [ended_early] = [
        wish
        for wish in page.collect(DOCUMENTS, day=None).preferences.preferences
        if wish.page_answer == path_named("preferences/ended-early")
    ]

    assert ended_early.last_day == MONDAY - timedelta(days=1)


# %% every document is accounted for


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("feedback/claimed", "never wrote it"),
        ("feedback/older-done", "names no work"),
        ("feedback/unknown-entry", "recommendations/gone"),
        ("feedback/new-button", "'sing'"),
        ("pair_answers/p4", "the same answer as before"),
        ("pair_answers/p9", "no such pair"),
        ("question_answers/unasked", "questions/unasked"),
        ("setting_answers/tools_most_share", "0.35"),
    ],
)
def test_an_answer_that_is_not_used_is_named_with_the_reason(
    page: PageFolder, caplog: pytest.LogCaptureFixture, name: str, reason: str
):
    """
    Nothing is dropped without a word.
    """
    page.collect(DOCUMENTS)
    [line] = [line for line in caplog.messages if f" {name} - " in line]

    assert line.startswith("not used: ")
    assert reason in line


def test_every_answer_gets_one_line(page: PageFolder, caplog: pytest.LogCaptureFixture):
    """
    Used, not used or taken back.
    """
    page.collect(DOCUMENTS)
    answers = [
        name for name in DOCUMENTS if not path_named(name).collection.is_made_for_page
    ]

    assert all(
        sum(f" {name} - " in line for line in caplog.messages) == 1 for name in answers
    )


def extra_reading(*, identifier: str) -> ExtraWork:
    """
    :param identifier: Its name.
    :return: A paper to read, which no plan holds.
    """
    return ExtraWork(
        identifier=identifier,
        title="Read the older paper",
        focus_area_name="thesis",
        task_kind=TaskKind.READ,
        effort_points=1,
        why="It may answer the question.",
        basis=EvidenceBasis.OPINION,
        benefits={},
    )


@pytest.mark.parametrize("work_name", ["owner/repo:toolbox/menu", "extra:older-entry"])
def test_an_answer_about_an_entry_written_by_hand_reaches_its_work(
    page: PageFolder, work_name: str
):
    """
    A correction says which work the entry is about, or extra work has the entry's name;
    words stand where the day was once the entry left the list.
    """
    work = work_named(work_name)
    if isinstance(work, ExtraWorkReference):
        extra = extra_reading(identifier=work.identifier)
        ExtraWorks(works=(extra,)).write_to(folder=page.private)
    else:
        corrections = Corrections.read_from(folder=page.private).corrections
        named = Correction(work=work, entry_id="older-entry")
        Corrections(corrections=(*corrections, named)).write_to(folder=page.private)
    entry = DOCUMENTS["recommendations/older-entry"] | {"day": "answered on Monday"}
    files = page.collect(DOCUMENTS | {"recommendations/older-entry": entry})

    log = files.work_log

    assert [
        done.work
        for done in (*log.work_done, *log.without_area)
        if done.page_answer == path_named("feedback/older-done")
    ] == [work]


def test_extra_work_done_from_an_entry_written_by_hand_counts_its_points(
    page: PageFolder,
):
    """
    The entry says neither its area nor its points, which the extra work does.
    """
    extra = extra_reading(identifier="older-entry")
    ExtraWorks(works=(extra,)).write_to(folder=page.private)
    files = page.collect(DOCUMENTS)

    assert [
        (done.focus_area_name, done.points)
        for done in files.work_log.work_done
        if done.page_answer == path_named("feedback/older-done")
    ] == [(extra.focus_area_name, extra.effort_points)]


# %% running it again


def test_a_second_run_changes_no_file(page: PageFolder):
    """
    Not on the next day either.
    """
    page.collect(DOCUMENTS)
    after_first = page.texts
    page.collect(DOCUMENTS, day=date(2030, 1, 22))

    assert page.texts == after_first


def test_answers_taken_back_leave_no_trace(page: PageFolder):
    """
    All but the wishes, which ended the day before.
    """
    before = AnsweredFiles.read_from(folder=page.private)
    page.collect(DOCUMENTS)
    kept = {
        name: content
        for name, content in DOCUMENTS.items()
        if path_named(name).collection.is_made_for_page
    }
    undone = {
        name: {**content, "undone": True}
        for name, content in DOCUMENTS.items()
        if not path_named(name).collection.is_made_for_page and content
    }
    after = page.collect({**kept, **undone})

    assert after.problems == before.problems
    assert after.work_log == before.work_log
    assert after.corrections == before.corrections
    assert after.comparisons == before.comparisons
    assert (after.snoozed, after.page_answers) == (before.snoozed, before.page_answers)
    assert all(
        wish.last_day == date(2030, 1, 20)
        for wish in (*after.preferences.preferences, *after.preferences.unplaced)
        if wish.page_answer is not None
    )


def test_an_answer_the_page_lost_is_not_taken_back(
    page: PageFolder, caplog: pytest.LogCaptureFixture
):
    """
    A need, a button, a comparison or a question's answer is only taken back when it
    says so; what the page lacks is named and stays.
    """
    before = page.collect(DOCUMENTS)
    caplog.clear()
    after = page.collect({"today/list": DOCUMENTS["today/list"]})

    assert after.problems == before.problems
    assert after.work_log == before.work_log
    assert after.snoozed == before.snoozed
    assert after.comparisons == before.comparisons
    assert after.corrections == before.corrections
    assert after.page_answers.questions == before.page_answers.questions
    assert any(
        "needs/lost-experiment" in line and "stays" in line for line in caplog.messages
    )


def test_what_the_page_can_only_delete_is_taken_back_by_deleting_it(page: PageFolder):
    """
    What was thought of a finding, and a wish, which ended the day before.
    """
    page.collect(DOCUMENTS)
    after = page.collect({"today/list": DOCUMENTS["today/list"]})

    assert after.page_answers.findings == ()
    assert {
        wish.last_day
        for wish in after.preferences.preferences
        if wish.page_answer is not None
    } == {MONDAY - timedelta(days=1)}


@pytest.mark.parametrize(
    ("stated", "problem"),
    [
        (StatedCollection(documents=3, next_cursor=None), "3 documents, and 2"),
        (StatedCollection(documents=2, next_cursor="page-2"), "was not copied"),
        (None, "needs is not stated"),
    ],
    ids=["a document missing", "a page missing", "a collection missing"],
)
def test_an_export_not_known_to_be_whole_is_refused(
    page: PageFolder, stated: StatedCollection | None, problem: str
):
    """
    An answer it lacks would otherwise go unnoticed; nothing is written.
    """
    before = page.texts
    page.copied.hold_only(documents=DOCUMENTS)
    collections = {
        collection: whole if collection is not PageCollection.NEEDS else stated
        for collection, whole in page.copied.whole.items()
    }
    page.copied.state(
        collections={
            collection: whole
            for collection, whole in collections.items()
            if whole is not None
        }
    )

    with pytest.raises(PageExportIncomplete) as refused:
        page.collect_copied()

    [missing] = refused.value.missing
    assert problem in missing
    assert page.texts == before


@pytest.mark.parametrize("statement", [None, "{}", '{"collections": 5}'])
def test_an_export_without_a_readable_statement_is_refused(
    page: PageFolder, statement: str | None
):
    """
    Nothing says then whether the page had more.
    """
    page.copied.hold_only(documents=DOCUMENTS)
    file = page.exported / PageExportFile.STATEMENT
    file.unlink()
    if statement is not None:
        TextFile(path=file).write(text=statement)

    with pytest.raises(PageExportIncomplete):
        page.collect_copied()


@pytest.mark.parametrize("text", ["", '{"problem": "No t', "{'problem': 1}"])
def test_a_document_that_breaks_off_refuses_the_export_by_name(
    page: PageFolder, text: str
):
    """
    Before any private file is written.
    """
    before = page.texts
    page.copied.hold_only(documents=DOCUMENTS)
    page.copied.write(name="needs/lost-experiment", text=text)

    with pytest.raises(PageExportUnreadable) as refused:
        page.collect_copied()

    assert refused.value.file_names == ("needs/lost-experiment.json",)
    assert page.texts == before


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("needs/other", {"problem": "No tea"}),
        ("needs/other", {"problem": "No tea", "at": "yesterday"}),
        ("needs/other", ["No tea"]),
        ("needs/other", None),
        ("feedback/other", {"item": 5, "at": "2030-01-21T08:00:00Z"}),
        ("question_answers/other", {"at": "2030-01-21T08:00:00Z"}),
        ("pair_answers/other", {"answer": "left"}),
        ("setting_answers/other", "seven"),
    ],
)
def test_an_answer_of_another_shape_is_named_and_the_others_collected(
    page: PageFolder, caplog: pytest.LogCaptureFixture, name: str, content: Any
):
    """
    With the file that holds it.
    """
    expected = page.collect(DOCUMENTS)
    caplog.clear()
    files = page.collect(DOCUMENTS | {name: content})
    [line] = [line for line in caplog.messages if f" {name} - " in line]

    assert files == expected
    assert line.startswith("not used: ")
    assert path_named(name).file.as_posix() in line


# %% an answer that comes after its document is gone


def test_a_late_button_still_finds_the_work_of_its_entry(page: PageFolder):
    """
    What the page showed is remembered beside it.
    """
    ShownDays(
        entries=(
            ShownEntry(
                identifier="gone",
                last_day=date(2029, 12, 1),
                title="Draw every figure from its data",
                work=BUILD_CACHE,
                task_kind=TaskKind.BUILD,
                points_by_area={"tooling": 2},
            ),
        )
    ).write_to(folder=page.private)
    feedback = {
        "item": "gone",
        "day": "2029-12-01",
        "action": "done",
        "at": "2030-01-21T08:00:00Z",
    }
    files = page.collect({"feedback/late": feedback})

    *_, done = files.work_log.work_done
    assert (done.work, done.points, done.task_kind, done.day) == (
        BUILD_CACHE,
        2,
        TaskKind.BUILD,
        date(2029, 12, 1),
    )


def put_off(
    *, identifier: str, item: str, hour: int, until: date
) -> dict[str, dict[str, Any]]:
    """
    :param identifier: The answer's document.
    :param item: The entry put off.
    :param hour: The hour of the day it was put off in.
    :param until: The day it may be listed again.
    :return: The button as the page stores it, by its path.
    """
    moment = datetime(2030, 1, 21, hour, tzinfo=UTC).isoformat()
    return {
        f"feedback/{identifier}": {
            "item": item,
            "day": MONDAY.isoformat(),
            "action": "not_now",
            "detail": {"until": "date", "until_day": until.isoformat()},
            "at": moment,
            "changedAt": moment,
        }
    }


def test_the_last_not_now_about_a_piece_of_work_holds(page: PageFolder):
    """
    By the moment it was said, although it stood under another document before.
    """
    build = DOCUMENTS["recommendations/faster-build"]
    entries = {"recommendations/faster-build": build, "recommendations/again": build}
    first = put_off(
        identifier="first", item="faster-build", hour=8, until=date(2030, 2, 1)
    )
    second = put_off(identifier="second", item="again", hour=9, until=date(2030, 3, 1))
    changed_first = put_off(
        identifier="first", item="faster-build", hour=10, until=date(2030, 4, 1)
    )
    build_name = WorkReferenceText().caseless_name_of(
        reference=work_named(build["work"])
    )

    def until_after(documents: dict[str, dict[str, Any]]) -> date | None:
        """
        :param documents: The buttons of the page.
        :return: The day the build may be listed again.
        """
        files = page.collect(entries | documents)
        return files.snoozed.last_about(work_name=build_name).until

    assert until_after(second | first) == date(2030, 3, 1)
    assert until_after(second | changed_first) == date(2030, 4, 1)


def test_an_answer_about_work_renamed_since_is_about_its_new_name(page: PageFolder):
    """
    The page showed the old one, and so do the files written before.
    """
    build = DOCUMENTS["recommendations/faster-build"]
    renamed = work_named("owner/repo:toolbox/quicker-build")
    before = put_off(
        identifier="before", item="faster-build", hour=8, until=date(2030, 2, 1)
    )
    after = put_off(
        identifier="after", item="faster-build", hour=9, until=date(2030, 3, 1)
    )
    entry = {"recommendations/faster-build": build}
    page.collect(entry | before)
    observations = Observations.read_from(folder=page.private)
    seen = ObservedWork(work=renamed, earlier_names=(work_named(build["work"]),))
    replace(observations, works=(*observations.works, seen)).write_to(
        folder=page.private
    )
    page.collect(entry | before | after)
    snoozed = OwnerKnowledge.read_from(folder=page.private).snoozed

    assert [
        (put_off.page_answer.identifier, put_off.until)
        for put_off in snoozed.works
        if put_off.work == renamed
    ] == [("before", date(2030, 2, 1)), ("after", date(2030, 3, 1))]


def test_a_late_answer_still_finds_its_question(page: PageFolder):
    """
    With the work it was about.
    """
    name = "questions/finish-build"
    ShownDays(
        questions=(
            ShownQuestion.of_document(
                path=path_named(name),
                document=QuestionDocument.from_json(data=ASKED[name]),
            ),
        )
    ).write_to(folder=page.private)
    files = page.collect(answered("finish-build", "later"))

    assert [answer.work for answer in files.page_answers.questions] == [BUILD_CACHE]


def test_an_entry_the_page_no_longer_has_keeps_what_was_said_of_it(page: PageFolder):
    """
    A button pressed two weeks ago under an entry deleted since.
    """
    before = page.collect(DOCUMENTS)
    after = page.collect(
        {
            name: content
            for name, content in DOCUMENTS.items()
            if not name.startswith("recommendations/")
        }
    )

    assert after.work_log == before.work_log
    assert after.snoozed == before.snoozed


def test_a_missing_export_is_refused(page: PageFolder):
    """
    Rather than read as a page nobody answered.
    """
    with pytest.raises(PageExportMissing):
        collect_answers(
            private_folder=page.private,
            policy=PriorityPolicyFile.MORNING.value,
            exported=page.exported,
        )


# %% how begun work ends, which day is real, which goal goes on

ASKED: dict[str, dict[str, Any]] = json.loads(
    TextFile(path=DailyListDataset.ASKED_PAGE.value).read()
)
"""
A page with questions nobody answered.
"""

BUILD_CACHE = work_named("owner/repo:toolbox/build-cache")
"""
The begun work the first question is about.
"""

COURSE_PAGE = work_named("owner/repo:teaching/course-page")
"""
The work the plan names a day for.
"""


def answered(
    identifier: str, option: str, *, hour: int = 6, **fields: Any
) -> dict[str, dict[str, Any]]:
    """
    :param identifier: A question.
    :param option: The key of the option chosen.
    :param hour: The hour of the day it was chosen in.
    :param fields: What else the answer holds, such as a note.
    :return: The answer's document by its path.
    """
    moment = datetime(2030, 1, 21, hour, tzinfo=UTC).isoformat()
    return {
        f"question_answers/{identifier}": {
            "option": option,
            "at": moment,
            "changedAt": moment,
            **fields,
        }
    }


@pytest.mark.parametrize(
    ("fields", "day"),
    [
        ({"day": "2030-03-01"}, date(2030, 3, 1)),
        ({}, date(2030, 2, 15)),
        ({"note": " "}, date(2030, 2, 15)),
    ],
    ids=["the day chosen", "the proposed one", "nothing written"],
)
def test_work_to_be_finished_is_wanted_by_the_day_chosen_or_the_proposed_one(
    page: PageFolder, fields: dict[str, Any], day: date
):
    """
    The result is the one the question names.
    """
    files = page.collect(ASKED | answered("finish-build", "finish", **fields))

    commitment = files.commitments.by_work_name[
        WorkReferenceText().caseless_name_of(reference=BUILD_CACHE)
    ]
    assert (commitment.work, commitment.result, commitment.day) == (
        BUILD_CACHE,
        WorkResult.TOOL,
        day,
    )


@pytest.mark.parametrize("note", ["Before 1 March 2031.", "By 1 March, the tests too."])
def test_a_day_in_a_note_is_kept_and_never_guessed(
    page: PageFolder, caplog: pytest.LogCaptureFixture, note: str
):
    """
    Nothing is wanted by any day until the owner chooses one.
    """
    before = AnsweredFiles.read_from(folder=page.private)
    files = page.collect(ASKED | answered("finish-build", "finish", note=note))

    assert files.commitments == before.commitments
    assert [answer.note for answer in files.page_answers.questions] == [note]
    assert any(
        "question_answers/finish-build" in line and "choose the day" in line
        for line in caplog.messages
    )


def test_what_was_learned_closes_work(page: PageFolder):
    """
    In the owner's words.
    """
    note = "A cached build saves four seconds, which nobody waits for."
    files = page.collect(ASKED | answered("finish-build", "close", note=note))

    assert [
        verdict.text for verdict in files.verdicts.works if verdict.work == BUILD_CACHE
    ] == [note]


def test_work_closed_with_what_was_learned_makes_room_for_one_new_idea(
    page: PageFolder,
):
    """
    As a finished piece does; otherwise stuck work would keep every idea out.
    """

    def count_ideas() -> int:
        """
        :return: How many new ideas the private files let in.
        """
        return NewIdeaAllowance(
            rule=NewWorkRule.ONE_OUT_ONE_IN,
            knowledge=OwnerKnowledge.read_from(folder=page.private),
        ).count

    before = count_ideas()
    page.collect(ASKED | answered("finish-build", "close", note="Nobody waits for it."))

    assert count_ideas() == before + 1


def test_work_stopped_without_a_sentence_stops_and_the_sentence_is_missing(
    page: PageFolder, caplog: pytest.LogCaptureFixture
):
    """
    What was wanted of it before ends, and nothing was brought to an end yet.
    """

    def count_ideas(knowledge: OwnerKnowledge) -> int:
        """
        :param knowledge: What the private files say.
        :return: How many new ideas they let in.
        """
        return NewIdeaAllowance(
            rule=NewWorkRule.ONE_OUT_ONE_IN, knowledge=knowledge
        ).count

    build_name = WorkReferenceText().caseless_name_of(reference=BUILD_CACHE)
    page.collect(ASKED | answered("finish-build", "finish"))
    wanted = OwnerKnowledge.read_from(folder=page.private)
    asked_again = {"questions/finish-build-again": ASKED["questions/finish-build"]}
    page.collect(ASKED | asked_again | answered("finish-build-again", "close", hour=9))
    stopped = OwnerKnowledge.read_from(folder=page.private)

    assert build_name in wanted.commitments.by_work_name
    assert build_name not in stopped.commitments.by_work_name
    assert stopped.verdicts.by_work_name[build_name].text is None
    assert count_ideas(stopped) == count_ideas(wanted)
    assert any(
        "question_answers/finish-build-again" in line and "sentence" in line
        for line in caplog.messages
    )


@pytest.mark.parametrize(
    ("option", "fields", "verdict_texts", "is_wanted"),
    [
        ("close", {"note": "Nobody waits."}, ["Nobody waits."], False),
        ("later", {}, [], True),
        ("close", {}, [None], False),
    ],
    ids=["written later", "it goes on", "still missing"],
)
def test_the_missing_sentence_is_written_later_or_the_work_goes_on(
    page: PageFolder,
    option: str,
    fields: dict[str, Any],
    verdict_texts: list[str | None],
    is_wanted: bool,
):
    """
    The owner's last word holds.
    """
    page.collect(
        ASKED
        | answered("finish-build", "close")
        | answered("stopped-build", option, hour=9, **fields)
    )
    knowledge = OwnerKnowledge.read_from(folder=page.private)

    assert [
        verdict.text
        for verdict in knowledge.verdicts.works
        if verdict.work == BUILD_CACHE
    ] == verdict_texts
    assert is_wanted == any(
        commitment.work == BUILD_CACHE for commitment in knowledge.commitments.works
    )


def test_a_changed_answer_replaces_only_its_own_word(page: PageFolder):
    """
    What a reader or an earlier question settled about other work stays.
    """
    before = AnsweredFiles.read_from(folder=page.private)
    page.collect(ASKED | answered("finish-build", "finish"))
    note = "Nobody waits for it."
    files = page.collect(ASKED | answered("finish-build", "close", hour=9, note=note))

    assert files.commitments == before.commitments
    assert files.verdicts.works[: len(before.verdicts.works)] == before.verdicts.works
    assert [
        verdict.text for verdict in files.verdicts.works[len(before.verdicts.works) :]
    ] == [note]


def test_only_the_owner_takes_back_what_they_settled(page: PageFolder):
    """
    A later page without the question or its answer takes nothing back, an answer marked
    undone does.
    """
    before = AnsweredFiles.read_from(folder=page.private)
    answer = answered("finish-build", "finish")
    settled = page.collect(ASKED | answer)
    [document] = answer.values()
    later_page = page.collect(
        {
            "today/list": ASKED["today/list"],
            "question_answers/another": {},
        }
    )
    taken_back = page.collect(
        ASKED | {"question_answers/finish-build": document | {"undone": True}}
    )

    assert len(settled.commitments.works) == len(before.commitments.works) + 1
    assert later_page.commitments == settled.commitments
    assert taken_back.commitments == before.commitments


def test_the_last_of_two_answers_about_one_piece_of_work_holds(page: PageFolder):
    """
    The question was asked twice, weeks apart.
    """
    asked_again = {"questions/finish-build-again": ASKED["questions/finish-build"]}
    files = page.collect(
        ASKED
        | asked_again
        | answered("finish-build-again", "finish", hour=9, day="2030-03-01")
        | answered("finish-build", "finish", hour=8, day="2030-04-01")
    )

    assert [
        commitment.day
        for commitment in files.commitments.works
        if commitment.work == BUILD_CACHE
    ] == [date(2030, 3, 1)]


@pytest.mark.parametrize(
    ("option", "confirmed_day"), [("yes", date(2030, 2, 10)), ("no", None)]
)
def test_the_owner_says_whether_a_named_day_is_real(
    page: PageFolder, option: str, confirmed_day: date | None
):
    """
    Either answer is kept, so that the day is not asked about again.
    """
    answers = page.collect(ASKED | answered("real-day", option)).page_answers
    work_name = WorkReferenceText().caseless_name_of(reference=COURSE_PAGE)

    assert answers.confirmed_day_of(work_name=work_name) == confirmed_day
    assert answers.has_answer_about_day(
        work_name=work_name, about_day=date(2030, 2, 10)
    )


@pytest.mark.parametrize(
    ("first", "second"), [("a", "b"), ("b", "a")], ids=["by name", "against names"]
)
@pytest.mark.parametrize(
    ("last_option", "confirmed_day"), [("yes", date(2030, 2, 10)), ("no", None)]
)
def test_the_later_of_two_answers_about_one_day_holds(
    page: PageFolder,
    first: str,
    second: str,
    last_option: str,
    confirmed_day: date | None,
):
    """
    Whatever their documents are called.
    """
    asked_twice = {
        f"questions/{identifier}": ASKED["questions/real-day"]
        for identifier in (first, second)
    }
    first_option = "no" if last_option == "yes" else "yes"
    answers = page.collect(
        ASKED
        | asked_twice
        | answered(first, first_option, hour=8)
        | answered(second, last_option, hour=9)
    ).page_answers

    assert (
        answers.confirmed_day_of(
            work_name=WorkReferenceText().caseless_name_of(reference=COURSE_PAGE)
        )
        == confirmed_day
    )


@pytest.mark.parametrize(
    ("first", "second"), [("a", "b"), ("b", "a")], ids=["by name", "against names"]
)
def test_the_later_of_two_answers_about_an_end_holds(
    page: PageFolder, first: str, second: str
):
    """
    Whatever their documents are called.
    """
    question = DOCUMENTS["questions/finished-theme"]
    files = page.collect(
        {f"questions/{identifier}": question for identifier in (first, second)}
        | answered(first, "yes", hour=8)
        | answered(second, "no", hour=9)
    )
    [correction] = [
        correction
        for correction in files.corrections.corrections
        if correction.work == work_named(question["work"])
    ]

    assert (correction.set_aside, correction.still_open_on) == (None, MONDAY)


@pytest.mark.parametrize(
    ("option", "state"),
    [
        ("yes", GoalState.ACTIVE),
        ("no", GoalState.DROPPED),
        ("later", GoalState.UNDECIDED),
    ],
)
def test_the_owner_decides_whether_they_go_after_a_goal(
    page: PageFolder, option: str, state: GoalState
):
    """
    The next list is built from the goal as decided.
    """
    page.collect(ASKED | answered("second-course", option))

    goals = OwnerKnowledge.read_from(folder=page.private).goals.goals
    assert {goal.identifier: goal.state for goal in goals} == {
        "defence": GoalState.ACTIVE,
        "second-course": state,
    }


# %% what becomes of a goal that passed


def test_a_goal_that_passed_gets_the_day_chosen(page: PageFolder):
    """
    From the date field, whatever day the note names.
    """
    note = "Not before 1 March."
    page.collect(
        ASKED | answered("defence-passed", "new_day", day="2030-05-10", note=note)
    )

    [defence, _] = OwnerKnowledge.read_from(folder=page.private).goals.goals
    assert (defence.deadline, defence.state) == (date(2030, 5, 10), GoalState.ACTIVE)


@pytest.mark.parametrize(
    ("option", "state"), [("ended", GoalState.ENDED), ("dropped", GoalState.DROPPED)]
)
def test_a_goal_that_passed_ends_with_a_sentence(
    page: PageFolder, option: str, state: GoalState
):
    """
    Which is kept with the answer.
    """
    note = "The talk went well."
    files = page.collect(ASKED | answered("defence-passed", option, note=note))

    [defence, _] = OwnerKnowledge.read_from(folder=page.private).goals.goals
    assert defence.state is state
    assert [answer.note for answer in files.page_answers.questions] == [note]


def test_a_result_wanted_of_one_piece_gets_the_day_chosen(page: PageFolder):
    """
    What it leaves behind stays.
    """
    question = "faster-build-passed"
    files = page.collect(ASKED | answered(question, "new_day", day="2030-05-10"))

    [commitment] = files.commitments.works
    assert (commitment.result, commitment.result_text, commitment.day) == (
        WorkResult.TOOL,
        ASKED[f"questions/{question}"]["title"],
        date(2030, 5, 10),
    )


def test_dropping_a_result_wanted_closes_its_work(page: PageFolder):
    """
    With the sentence as its verdict.
    """
    note = "Nobody waits for the build."
    files = page.collect(ASKED | answered("faster-build-passed", "dropped", note=note))

    assert files.verdicts.works[-1].text == note


@pytest.mark.parametrize("question", ["defence-passed", "faster-build-passed"])
@pytest.mark.parametrize(
    ("option", "fields", "reason"),
    [
        ("new_day", {"note": "By 10 May."}, "choose the day"),
        ("new_day", {"day": "2030-01-20"}, "was over"),
    ],
)
def test_an_answer_about_a_passed_day_says_what_it_lacks(
    page: PageFolder,
    caplog: pytest.LogCaptureFixture,
    question: str,
    option: str,
    fields: dict[str, Any],
    reason: str,
):
    """
    Nothing changes until then, and a day in the note alone moves nothing.
    """
    before = AnsweredFiles.read_from(folder=page.private)
    after = page.collect(ASKED | answered(question, option, **fields))

    assert replace(after, page_answers=before.page_answers) == before
    assert any(
        f"question_answers/{question}" in line and reason in line
        for line in caplog.messages
    )


def test_a_goal_is_not_dropped_without_a_sentence(
    page: PageFolder, caplog: pytest.LogCaptureFixture
):
    """
    The owner is told what is missing.
    """
    before = AnsweredFiles.read_from(folder=page.private)
    after = page.collect(ASKED | answered("defence-passed", "dropped", note=" "))

    assert after == before
    assert any(
        "question_answers/defence-passed" in line and "one sentence" in line
        for line in caplog.messages
    )


def test_a_day_chosen_comes_before_any_the_note_names(page: PageFolder):
    """
    The note is kept beside it.
    """
    files = page.collect(
        ASKED | answered("finish-build", "finish", day="2030-03-08", note="1 March")
    )

    assert [
        commitment.day
        for commitment in files.commitments.works
        if commitment.work == BUILD_CACHE
    ] == [date(2030, 3, 8)]


# %% work noted by hand

WORK_NOTE = {
    "day": "2030-01-18",
    "area": "phd",
    "kind": "read",
    "length": "hour",
    "text": "A survey",
    "at": "2030-01-18T16:00:00Z",
}
"""
An hour of reading for the thesis.
"""


def test_work_noted_by_hand_is_kept_until_it_is_taken_back(page: PageFolder):
    """
    The note is gone once the owner undoes it.
    """
    files = page.collect({"work_notes/survey": WORK_NOTE})

    assert files.work_notes == WorkNotes(
        notes=(
            WorkNote(
                day=date(2030, 1, 18),
                area=NotedArea.PHD,
                kind=NotedKind.READ,
                length=NotedLength.HOUR,
                text=WORK_NOTE["text"],
                page_answer=path_named("work_notes/survey"),
            ),
        )
    )
    undone = page.collect({"work_notes/survey": {**WORK_NOTE, "undone": True}})
    assert undone.work_notes == WorkNotes()


def test_a_note_of_an_unknown_word_is_refused_alone(
    page: PageFolder, capsys: pytest.CaptureFixture[str]
):
    """
    The other note is still kept.
    """
    files = page.collect(
        {
            "work_notes/garden": {**WORK_NOTE, "area": "garden"},
            "work_notes/survey": WORK_NOTE,
        }
    )

    assert [note.page_answer for note in files.work_notes.notes] == [
        path_named("work_notes/survey")
    ]
    assert "work_notes/garden" in capsys.readouterr().out
