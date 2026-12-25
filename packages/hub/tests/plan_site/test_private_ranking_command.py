"""
Tests for basstler.plan_site.private_ranking_command over an invented person's published
ranking and private folder.
"""

from __future__ import annotations

import json
import shutil
from datetime import date
from pathlib import Path

import pytest

from basstler.github.repository import IssueReference
from basstler.plan.dependencies import ItemReference
from basstler.plan_site.daily_list import DailyList, UnjudgedBenefit
from basstler.plan_site.private_ranking_command import (
    PrivateRankingSettings,
    draw_questions,
    score_orders,
    write_daily_list,
)
from basstler.plan_site.published_task import PublishedTask
from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.day_plan import HiddenReason, ListingReason
from basstler.recommender.exceptions import PrivateFolderMissing
from basstler.recommender.order_comparison import PairOrigin, PairQuestions
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitJudgements,
    BenefitSize,
    Problems,
    SetAsideReason,
)
from basstler.recommender.work_order import OrderStrategy
from basstler.recommender.work_task import WaitingReason
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DailyListDataset, PriorityPolicyFile

EVALUATION_CHAPTER = "Write the evaluation chapter"
"""
The title of the dataset's largest thesis item.
"""


@pytest.fixture
def private_folder(tmp_path: Path) -> Path:
    """
    A copy of the dataset's private folder, which a command may write to.
    """
    return Path(
        shutil.copytree(
            DailyListDataset.PRIVATE_FOLDER.value, tmp_path / "private-inputs"
        )
    )


@pytest.fixture
def settings(private_folder: Path) -> PrivateRankingSettings:
    """
    The dataset's ranking, private folder and policy on the dataset's Monday.
    """
    return PrivateRankingSettings(
        recommendations=DailyListDataset.RECOMMENDATIONS.value,
        private_folder=private_folder,
        policy=PriorityPolicyFile.DAILY_LIST.value,
        day=date(2030, 1, 21),
    )


@pytest.fixture
def daily_list(settings: PrivateRankingSettings, tmp_path: Path) -> DailyList:
    """
    The list the command writes, read back from its file.
    """
    return written_list(settings, output=tmp_path / "list.json")


def written_list(
    settings: PrivateRankingSettings,
    *,
    output: Path,
    strategy: tuple[OrderStrategy, ...] = (OrderStrategy.BENEFIT,),
) -> DailyList:
    """
    :param settings: What to order.
    :param output: The file to write.
    :param strategy: The orders proposing entries.
    :return: The list, read back from the file.
    """
    write_daily_list(settings, output=output, strategy=strategy)
    return DailyList.from_json(data=json.loads(TextFile(path=output).read()))


# %% the published ranking


def test_every_published_task_names_the_work_its_page_shows(
    settings: PrivateRankingSettings,
):
    """
    An item's card, ``.../owner/repo/toolbox/#item-faster-build``, and an issue's page,
    ``.../issues/4``.
    """
    issue_task, *_, item_task = PublishedTask.every_task_of(
        recommendations=settings.published_ranking()
    )[:5]

    assert issue_task.work_reference == IssueReference(
        repository=issue_task.repository, number=4
    )
    assert item_task.work_reference == ItemReference(
        notes_repository=item_task.repository,
        plan_id="toolbox",
        item_identifier="faster-build",
    )


def test_todays_order_of_a_published_ranking_is_the_ranking(
    settings: PrivateRankingSettings,
):
    """
    Given last ranked first; only the issues, which today's order holds equal, keep
    that order.
    """
    ranking = settings.published_ranking()
    tasks = OwnerKnowledge().assess(
        tasks=reversed(PublishedTask.every_task_of(recommendations=ranking)),
        policy=settings.owner_policy(),
        day=settings.day,
    )
    today = settings.order_catalogue().order_by_strategy[OrderStrategy.TODAY]
    issue_count = sum(isinstance(task.work_reference, IssueReference) for task in tasks)

    assert [task.title for task in today.arrange(tasks=tasks)][issue_count:] == [
        task.title for task in ranking.tasks
    ][issue_count:]


# %% the day's list


def test_the_list_serves_the_areas_the_week_needs_and_asks_one_question(
    daily_list: DailyList,
):
    """
    Teaching waited seventeen days, the thesis is behind its half of the week, and the
    day's six points are full after three.
    """
    assert [
        (entry.order, entry.title, entry.focus_area_name, entry.listed_because)
        for entry in daily_list.entries
    ] == [
        (
            1,
            "Exercise sheet on planning",
            "teaching",
            ListingReason.AREA_WAITED_LONGEST,
        ),
        (2, EVALUATION_CHAPTER, "thesis", ListingReason.AREA_BEHIND_LEAST_SHARE),
        (
            3,
            "Draw every figure from its data",
            "thesis",
            ListingReason.AREA_BEHIND_LEAST_SHARE,
        ),
        (4, "Course page for next term", None, ListingReason.FIND_OUT),
    ]


def test_the_list_counts_what_it_hides_by_reason(daily_list: DailyList):
    """
    Two issues only track plans: one says so in its title, the other in its description.
    """
    assert daily_list.hidden == {
        WaitingReason.REVIEW: 1,
        HiddenReason.TRACKS_PLAN: 2,
        SetAsideReason.SUPERSEDED: 1,
        HiddenReason.RANKED_LOWER: 3,
        HiddenReason.BENEFIT_UNKNOWN: 1,
    }
    assert (daily_list.shown, daily_list.total) == (4, 12)


def test_an_entry_says_whom_it_helps_and_who_was_never_judged(daily_list: DailyList):
    """
    An unknown benefit is written as unknown, not as none.
    """
    chapter = daily_list.entries[1]

    assert chapter.helps == {
        **dict.fromkeys(Beneficiary, UnjudgedBenefit.UNKNOWN),
        Beneficiary.PHD: BenefitSize.LOT,
    }


def test_an_entrys_reasons_carry_their_basis_evidence_and_counter_argument(
    settings: PrivateRankingSettings, private_folder: Path, tmp_path: Path
):
    """
    The cached build, listed once the thesis has nothing judged.
    """
    judgements = BenefitJudgements.read_from(folder=private_folder).judgements
    [judgement] = [
        judgement
        for judgement in judgements
        if judgement.beneficiary is Beneficiary.TOOLS and judgement.solved_problem_ids
    ]
    TextFile(path=private_folder / BenefitJudgements.file_name).write(
        text=json.dumps(BenefitJudgements(judgements=(judgement,)).to_json())
    )
    [entry, _] = written_list(settings, output=tmp_path / "list.json").entries
    [problem] = Problems.read_from(folder=private_folder).problems
    reason = entry.reasons[0]

    assert (
        reason.feature,
        reason.explanation,
        reason.basis,
        reason.evidence_url,
        reason.counter_argument,
    ) == (
        Beneficiary.TOOLS,
        judgement.reason,
        judgement.basis,
        problem.occurrences[2].evidence_url,
        judgement.counter_argument,
    )


def test_an_entry_gives_the_published_command_and_page(
    settings: PrivateRankingSettings, daily_list: DailyList
):
    """
    As the site offers them.
    """
    [published] = [
        task
        for task in settings.published_ranking().tasks
        if task.title == EVALUATION_CHAPTER
    ]
    chapter = daily_list.entries[1]

    assert (chapter.start_command, chapter.page_url) == (
        published.command,
        published.page_url,
    )


def test_the_chosen_strategies_take_turns(
    settings: PrivateRankingSettings, tmp_path: Path
):
    """
    Each entry to work on says which proposed it.
    """
    chosen = (OrderStrategy.TODAY, OrderStrategy.SMALLEST_FIRST)
    daily_list = written_list(settings, output=tmp_path / "list.json", strategy=chosen)

    assert [entry.proposed_by for entry in daily_list.entries[:3]] == [
        *chosen,
        chosen[0],
    ]


def test_a_mistyped_private_folder_writes_no_list(
    settings: PrivateRankingSettings, tmp_path: Path
):
    """
    Rather than one as if nothing were known.
    """
    shutil.move(settings.private_folder, tmp_path / "moved")

    with pytest.raises(PrivateFolderMissing):
        write_daily_list(settings, output=tmp_path / "list.json")

    assert not (tmp_path / "list.json").exists()


# %% comparing orders


def test_drawn_questions_are_about_work_the_list_may_hold(
    settings: PrivateRankingSettings, private_folder: Path
):
    """
    The six judged tasks make fifteen pairs, all of them asked about.
    """
    draw_questions(settings, disagreements=40, random_pairs=40)
    questions = PairQuestions.read_from(folder=private_folder).questions

    assert {work for question in questions for work in question.pair} == {
        task.work_reference for task in settings.orderable_tasks()
    }
    assert len(questions) == 15


def test_the_score_tests_answers_to_drawn_disagreements_and_counts_the_others(
    settings: PrivateRankingSettings,
    private_folder: Path,
    capsys: pytest.CaptureFixture[str],
):
    """
    The one comparison about a drawn disagreement sides with the benefit order and is in
    the sign test alone; one of the other two is about work nobody judged.
    """
    draw_questions(settings, disagreements=40, random_pairs=0)
    questions = PairQuestions.read_from(folder=private_folder).questions
    capsys.readouterr()

    score_orders(settings)

    assert {question.origin for question in questions} == {PairOrigin.DISAGREEMENT}
    printed = capsys.readouterr().out.splitlines()
    assert "today: agrees with 1, disagrees with 0, not compared 1" in printed
    assert "benefit against today: 1 to 0, p = 1.000" in printed
