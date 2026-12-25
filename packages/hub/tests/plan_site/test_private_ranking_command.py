"""
Tests for basstler.plan_site.private_ranking_command over an invented person's published
ranking and private folder.
"""

from __future__ import annotations

import json
import shutil
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import cyclopts
import pytest

from basstler.github.repository import IssueReference
from basstler.plan.dependencies import ItemReference
from basstler.plan.work_classification import WorkKind
from basstler.plan_site.daily_list import DailyList, UnjudgedBenefit
from basstler.plan_site.private_ranking_command import (
    ComparedWork,
    ComparisonSettings,
    PrivateRankingSettings,
    draw_questions,
    private_ranking_app,
    score_orders,
    write_daily_list,
)
from basstler.plan_site.published_task import PublishedTask
from basstler.plan_site.recommendations import RankingFinding, Recommendations
from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.benefit_order import WorkFeature
from basstler.recommender.day_plan import HiddenReason, ListingReason
from basstler.recommender.exceptions import (
    AnswersToNoQuestion,
    JudgementsMayKnowOutcome,
    PrivateFolderMissing,
    RankingNamesNoSizeBucket,
    RankingOutdated,
)
from basstler.recommender.goals import GoalState
from basstler.recommender.page_answers import QuestionKind
from basstler.recommender.order_comparison import (
    DrawnPair,
    OrderContest,
    PairOrigin,
    PairQuestions,
    QuestionKey,
)
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitJudgements,
    BenefitSize,
    Corrections,
    EvidenceBasis,
    JudgedText,
    Problems,
    SetAsideReason,
    WorkComparison,
    WorkComparisons,
)
from basstler.recommender.work_order import OrderStrategy
from basstler.recommender.work_state import WorkState
from basstler.recommender.work_task import WaitingReason
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DailyListDataset, PriorityPolicyFile

EVALUATION_CHAPTER = "Write the evaluation chapter"
"""
The title of the dataset's largest thesis item.
"""

RANKING = Recommendations.read_from(file=DailyListDataset.RECOMMENDATIONS.value)
"""
The dataset's published ranking.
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
    The dataset's private folder and policy on the dataset's Monday.
    """
    return PrivateRankingSettings(
        private_folder=private_folder,
        policy=PriorityPolicyFile.DAILY_LIST.value,
        day=date(2030, 1, 21),
    )


@pytest.fixture
def open_work(settings: PrivateRankingSettings) -> ComparisonSettings:
    """
    The dataset's published ranking to compare orders on.
    """
    return ComparisonSettings(
        private_folder=settings.private_folder,
        policy=settings.policy,
        day=settings.day,
        work_file=DailyListDataset.RECOMMENDATIONS.value,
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
    write_daily_list(
        settings,
        recommendations=DailyListDataset.RECOMMENDATIONS.value,
        output=output,
        strategy=strategy,
    )
    return DailyList.from_json(data=json.loads(TextFile(path=output).read()))


# %% the published ranking


def test_every_published_task_names_the_work_its_page_shows():
    """
    An item's card, ``.../owner/repo/toolbox/#item-faster-build``, and an issue's page,
    ``.../issues/4``.
    """
    issue_task, *_, item_task = PublishedTask.every_task_of(recommendations=RANKING)[:5]

    assert issue_task.work_reference == IssueReference(
        repository=issue_task.repository, number=4
    )
    assert item_task.work_reference == ItemReference(
        notes_repository=item_task.repository,
        plan_id="toolbox",
        item_identifier="faster-build",
    )


def test_a_published_task_keeps_what_its_ranking_says_of_it():
    """
    Today's order reads whether one was reviewed and how many items wait on it.
    """
    tasks = PublishedTask.every_task_of(recommendations=RANKING)

    assert [(task.was_reviewed, task.leverage) for task in tasks] == [
        (published.was_reviewed, published.leverage) for published in RANKING.tasks
    ]
    assert any(task.was_reviewed for task in tasks)


def test_todays_order_of_a_published_ranking_is_the_ranking(
    settings: PrivateRankingSettings,
):
    """
    Given last ranked first; only the issues, which today's order holds equal, keep
    that order.
    """
    tasks = OwnerKnowledge().assess(
        tasks=reversed(PublishedTask.every_task_of(recommendations=RANKING)),
        policy=settings.owner_policy(),
        day=settings.day,
    )
    today = settings.order_catalogue().order_by_strategy[OrderStrategy.TODAY]
    issue_count = sum(isinstance(task.work_reference, IssueReference) for task in tasks)

    assert [task.title for task in today.arrange(tasks=tasks)][issue_count:] == [
        task.title for task in RANKING.tasks
    ][issue_count:]


# %% the day's list


def test_the_list_takes_dated_work_then_serves_the_areas_the_week_needs(
    daily_list: DailyList,
):
    """
    The chapter is due within two weeks, teaching waited seventeen days, the thesis is
    behind its half of the week, and the day's six points are full after three.
    """
    assert [
        (entry.order, entry.title, entry.focus_area_name, entry.listed_because)
        for entry in daily_list.entries
    ] == [
        (1, EVALUATION_CHAPTER, "thesis", ListingReason.NEAR_DEADLINE),
        (
            2,
            "Exercise sheet on planning",
            "teaching",
            ListingReason.AREA_WAITED_LONGEST,
        ),
        (
            3,
            "Draw every figure from its data",
            "thesis",
            ListingReason.AREA_BEHIND_LEAST_SHARE,
        ),
        (4, "Course page for next term", None, ListingReason.FIND_OUT),
    ]


def test_a_question_is_begun_by_looking_never_by_the_work(daily_list: DailyList):
    """
    What nobody knows the use of is not started by the way.
    """
    [entry] = [entry for entry in daily_list.entries if entry.question is not None]
    [task] = [task for task in RANKING.tasks if task.title == entry.title]

    assert task.command is not None
    assert (entry.page_url, entry.start_command) == (task.page_url, None)


def test_the_list_counts_what_it_hides_by_reason(daily_list: DailyList):
    """
    Two issues only track plans: one says so in its title, the other in its description.
    """
    assert daily_list.hidden == {
        WaitingReason.REVIEW: 1,
        HiddenReason.TRACKS_PLAN: 2,
        SetAsideReason.SUPERSEDED: 1,
        HiddenReason.RANKED_LOWER: 1,
        HiddenReason.IDEA_KEPT: 2,
        HiddenReason.BENEFIT_UNKNOWN: 1,
    }
    assert (daily_list.shown, daily_list.ready_or_waiting) == (4, 12)


def test_the_list_says_how_far_open_work_is_from_an_end(daily_list: DailyList):
    """
    Every piece counts once overall and once in its area.
    """
    assert {
        state: sum(area.states[state] for area in daily_list.states_by_area)
        for state in WorkState
    } == daily_list.states


def test_the_list_says_how_fast_each_area_goes(daily_list: DailyList):
    """
    The example folder holds no finished work, so nobody knows the real pace.
    """
    policy = PriorityPolicy.from_yaml(
        text=TextFile(path=PriorityPolicyFile.DAILY_LIST.value).read()
    )

    assert [(pace.focus_area_name, pace.finished) for pace in daily_list.paces] == [
        (area_name, None) for area_name in policy.focus_area_names
    ]
    assert daily_list.pace_of_all_areas is None


def test_the_list_says_how_each_goal_stands_and_asks_about_the_undecided_one(
    daily_list: DailyList,
):
    """
    A piece of work with a day of its own stands among the goals.
    """
    knowledge = OwnerKnowledge.read_from(folder=DailyListDataset.PRIVATE_FOLDER.value)
    goals = {goal.state: goal.identifier for goal in knowledge.goals.goals}

    assert goals[GoalState.ACTIVE] in {
        goal.goal_identifier for goal in daily_list.goals
    }
    assert [
        question.goal_identifier
        for question in daily_list.questions
        if question.kind is QuestionKind.DECISION
    ] == [goals[GoalState.UNDECIDED]]


def test_an_entry_says_whom_it_helps_and_who_was_never_judged(daily_list: DailyList):
    """
    An unknown benefit is written as unknown, not as none.
    """
    chapter = daily_list.entries[0]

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


def test_an_entry_gives_the_published_command_and_page(daily_list: DailyList):
    """
    As the site offers them.
    """
    [published] = [task for task in RANKING.tasks if task.title == EVALUATION_CHAPTER]
    chapter = daily_list.entries[0]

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
    Rather than one as if nothing were known, and an earlier list does not stay to be
    taken for the day's.
    """
    written_list(settings, output=tmp_path / "list.json")
    shutil.move(settings.private_folder, tmp_path / "moved")

    with pytest.raises(PrivateFolderMissing):
        written_list(settings, output=tmp_path / "list.json")

    assert not (tmp_path / "list.json").exists()


def ranking_with(changed_task: dict[str, Any], *, title: str, folder: Path) -> Path:
    """
    :param changed_task: What the ranking says otherwise of one task.
    :param title: The task's title.
    :param folder: The folder to write to.
    :return: The dataset's ranking with that change.
    """
    file = folder / DailyListDataset.RECOMMENDATIONS.value.name
    ranking = json.loads(TextFile(path=DailyListDataset.RECOMMENDATIONS.value).read())
    for task in ranking["tasks"]:
        if task["title"] == title:
            task.update(changed_task)
    TextFile(path=file).write(text=json.dumps(ranking))
    return file


def test_a_size_the_policy_lacks_is_refused(
    settings: PrivateRankingSettings, tmp_path: Path
):
    """
    Rather than counted as middling work.
    """
    recommendations = ranking_with(
        {
            "size_bucket": {"name": "XXL", "points": 20, "most_changed_lines": None},
            "points": 20,
        },
        title=EVALUATION_CHAPTER,
        folder=tmp_path,
    )

    with pytest.raises(RankingNamesNoSizeBucket) as refused:
        write_daily_list(
            settings, recommendations=recommendations, output=tmp_path / "list.json"
        )

    assert refused.value == RankingNamesNoSizeBucket(
        work_name="owner/repo:thesis/evaluation-chapter",
        size_bucket_name="XXL",
        declared_bucket_names=("S", "M", "L"),
    )


def test_a_list_from_an_old_ranking_says_so(
    settings: PrivateRankingSettings, tmp_path: Path
):
    """
    The ranking tells when it was built.
    """
    day = RANKING.built_at.date() + timedelta(days=8)
    daily_list = written_list(replace(settings, day=day), output=tmp_path / "list.json")

    assert (
        RankingFinding.from_exception(
            exception=RankingOutdated(built_on=RANKING.built_at.date(), day=day)
        )
        in daily_list.findings
    )


# %% comparing orders


def test_drawn_questions_are_about_work_the_list_may_hold(
    open_work: ComparisonSettings, private_folder: Path
):
    """
    The six judged tasks make fifteen pairs, all of them asked about when each task may
    stand in five.
    """
    draw_questions(open_work, disagreements=40, random_pairs=40, most_pairs_per_work=5)
    questions = PairQuestions.read_from(folder=private_folder).questions

    assert {
        (shown.work, shown.title)
        for question in questions
        for shown in (question.left, question.right)
    } == {(task.work_reference, task.title) for task in open_work.compared_tasks()}
    assert len(questions) == 15


def test_a_draw_prints_how_many_pairs_each_order_cannot_tell_apart(
    open_work: ComparisonSettings, capsys: pytest.CaptureFixture[str]
):
    """
    An order that ties on most pairs can hardly be shown wrong.
    """
    draw_questions(open_work, disagreements=1, random_pairs=0)

    tasks = open_work.compared_tasks()
    orders = open_work.order_catalogue().order_by_strategy
    assert capsys.readouterr().out.splitlines()[1:] == [
        f"{strategy} cannot tell apart {orders[strategy].count_ties(tasks=tasks)} "
        "of 15 pairs"
        for strategy in (OrderStrategy.BENEFIT, OrderStrategy.TODAY)
    ]


def test_a_draw_puts_work_in_two_pairs_at_most_unless_told_otherwise(
    open_work: ComparisonSettings,
):
    """
    Asked for all fifteen pairs.
    """
    draw_questions(open_work, disagreements=0, random_pairs=15)
    drawn_pairs = QuestionKey.read_from(folder=open_work.private_folder).drawn_pairs
    pair_counts = Counter(work for drawn in drawn_pairs for work in drawn.pair)

    assert max(pair_counts.values()) == 2


@pytest.mark.parametrize(
    ("option", "count"),
    [("--disagreements", -1), ("--random-pairs", -1), ("--most-pairs-per-work", 0)],
)
def test_a_draw_of_an_impossible_count_is_refused(
    open_work: ComparisonSettings, option: str, count: int
):
    """
    Before anything is drawn.
    """
    arguments = [
        "draw-questions",
        "--private-folder",
        open_work.private_folder.as_posix(),
        "--policy",
        open_work.policy.as_posix(),
        "--work-file",
        open_work.work_file.as_posix(),
        option,
        str(count),
    ]

    with pytest.raises(cyclopts.ValidationError):
        private_ranking_app.parse_args(
            arguments, exit_on_error=False, print_error=False
        )


@pytest.fixture
def drawn_pairs(
    open_work: ComparisonSettings, capsys: pytest.CaptureFixture[str]
) -> tuple[DrawnPair, ...]:
    """
    Every pair of the dataset's judged work drawn: five at random, then the pairs left
    that the benefit order and today's order disagree on.
    """
    draw_questions(open_work, disagreements=40, random_pairs=5, most_pairs_per_work=5)
    capsys.readouterr()
    return QuestionKey.read_from(folder=open_work.private_folder).drawn_pairs


def choice_of(strategy: OrderStrategy, *, drawn: DrawnPair) -> WorkComparison:
    """
    :param strategy: One of the two strategies the pair was drawn for.
    :param drawn: A pair it tells apart.
    :return: The answer of an owner who agrees with it.
    """
    if strategy in drawn.left_first_by:
        return WorkComparison(preferred=drawn.left, other=drawn.right)
    return WorkComparison(preferred=drawn.right, other=drawn.left)


def answer(*comparisons: WorkComparison, folder: Path) -> None:
    """
    :param comparisons: The owner's only comparisons.
    :param folder: The private folder to write them to.
    """
    TextFile(path=folder / WorkComparisons.file_name).write(
        text=json.dumps(WorkComparisons(comparisons=comparisons).to_json())
    )


def test_the_score_counts_every_answered_question_after_its_work_has_left(
    open_work: ComparisonSettings,
    private_folder: Path,
    drawn_pairs: tuple[DrawnPair, ...],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
):
    """
    Every question is answered as the benefit order would, which cannot tell one random
    pair apart. Then all judged work leaves the ranking, and the folder forgets it. Six
    answers of six for one order are one of the two most one-sided of 64 outcomes.
    """
    answers = [choice_of(OrderStrategy.BENEFIT, drawn=drawn) for drawn in drawn_pairs]
    answer(*answers, folder=private_folder)
    score_orders(open_work)
    before = capsys.readouterr().out.splitlines()

    ranking = json.loads(TextFile(path=open_work.work_file).read())
    emptied = tmp_path / "recommendations.json"
    TextFile(path=emptied).write(text=json.dumps({**ranking, "tasks": []}))
    for inputs in (BenefitJudgements, Corrections):
        (private_folder / inputs.file_name).unlink()
    score_orders(replace(open_work, work_file=emptied))
    after = capsys.readouterr().out.splitlines()

    contest = OrderContest.from_answers(
        first_strategy=OrderStrategy.BENEFIT,
        second_strategy=OrderStrategy.TODAY,
        drawn_pairs=drawn_pairs,
        comparisons=WorkComparisons(comparisons=tuple(answers)),
    )
    contest_line = (
        "benefit against today: 6 to 0, p = "
        f"{contest.estimate_chance_of_random_orders():.3f} against random orders of the "
        f"work, {2 / 64:.3f} by the sign test, which takes every answer as independent"
    )
    assert contest_line in before
    assert contest_line in after
    agreements = [line for line in before if line.startswith(("benefit: ", "today: "))]
    assert agreements[0] == (
        "benefit: agrees with 4, disagrees with 0, undecided 1, not compared 0"
    )
    assert set(agreements) <= set(after)
    assert (
        "smallest-first: agrees with 0, disagrees with 0, undecided 0, not compared 5"
        in after
    )


def test_the_score_accounts_for_every_question_and_every_answer(
    open_work: ComparisonSettings,
    private_folder: Path,
    drawn_pairs: tuple[DrawnPair, ...],
    capsys: pytest.CaptureFixture[str],
):
    """
    One disagreement answered twice, one random pair once in another letter case, and
    one pair with a misspelt name.
    """
    random_pair, disagreement = (
        next(drawn for drawn in drawn_pairs if drawn.origin is origin)
        for origin in (PairOrigin.RANDOM, PairOrigin.DISAGREEMENT)
    )
    changed_mind, kept = (
        choice_of(strategy, drawn=disagreement)
        for strategy in (OrderStrategy.TODAY, OrderStrategy.BENEFIT)
    )
    chosen = choice_of(OrderStrategy.BENEFIT, drawn=random_pair)
    in_capitals = WorkComparisons.from_json(
        data={
            "comparisons": [
                {side: name.upper() for side, name in chosen.to_json().items()}
            ]
        }
    ).comparisons[0]
    misspelt = replace(
        kept,
        preferred=ItemReference(
            notes_repository=RANKING.tasks[0].repository,
            plan_id="thesis",
            item_identifier="evaluation-chaptr",
        ),
    )
    answer(changed_mind, kept, in_capitals, misspelt, folder=private_folder)

    score_orders(open_work)

    printed = capsys.readouterr()
    disagreement_count = len(drawn_pairs) - 5
    assert printed.out.splitlines()[:3] == [
        f"disagreement: {disagreement_count} drawn, 1 answered, "
        f"{disagreement_count - 1} unanswered",
        "random: 5 drawn, 1 answered, 4 unanswered",
        "4 answers given: 2 counted, 1 replaced by a later one, 1 to no question drawn",
    ]
    assert (
        "benefit: agrees with 1, disagrees with 0, undecided 0, not compared 0"
        in printed.out.splitlines()
    )
    finding = AnswersToNoQuestion(
        file_name=WorkComparisons.file_name, pair_names=(misspelt.written_name,)
    )
    assert printed.err.splitlines() == str(finding).splitlines()


@pytest.mark.parametrize(
    ("compared_work", "is_warned"),
    [(ComparedWork.FINISHED, True), (ComparedWork.PUBLISHED, False)],
)
def test_judgements_that_may_know_how_recorded_work_went_are_named(
    settings: PrivateRankingSettings,
    private_folder: Path,
    compared_work: ComparedWork,
    is_warned: bool,
    capsys: pytest.CaptureFixture[str],
):
    """
    Two judgements of the figures: one made before the work began, one measured.
    """
    judgement = BenefitJudgements.read_from(folder=private_folder).judgements[1]
    measured = replace(
        judgement, beneficiary=Beneficiary.RESEARCH, basis=EvidenceBasis.MEASURED
    )
    before_start = replace(
        measured,
        work=replace(judgement.work, plan_id="toolbox", item_identifier="faster-build"),
        judged_from=JudgedText.BEFORE_START,
    )
    judgements = BenefitJudgements(judgements=(judgement, measured, before_start))
    TextFile(path=private_folder / BenefitJudgements.file_name).write(
        text=json.dumps(judgements.to_json())
    )
    work_file = (
        DailyListDataset.RECOMMENDATIONS
        if compared_work is ComparedWork.PUBLISHED
        else DailyListDataset.RECORDED_ITEMS
    )

    ComparisonSettings(
        private_folder=private_folder,
        policy=settings.policy,
        day=settings.day,
        work_file=work_file.value,
        compared_work=compared_work,
    ).warn_of_known_outcomes()

    finding = JudgementsMayKnowOutcome(work_names=(measured.written_name,))
    assert capsys.readouterr().err.splitlines() == (
        str(finding).splitlines() if is_warned else []
    )


@pytest.mark.parametrize("command", [draw_questions, score_orders])
def test_each_command_comparing_orders_warns_of_known_outcomes(
    open_work: ComparisonSettings,
    command: Callable[[ComparisonSettings], None],
    capsys: pytest.CaptureFixture[str],
):
    """
    The dataset's chapter was judged by measuring, and is no recorded item; the figures
    are, once their judgement is measured too.
    """
    folder = open_work.private_folder
    judgements = tuple(
        replace(judgement, basis=EvidenceBasis.MEASURED)
        for judgement in BenefitJudgements.read_from(folder=folder).judgements
    )
    TextFile(path=folder / BenefitJudgements.file_name).write(
        text=json.dumps(BenefitJudgements(judgements=judgements).to_json())
    )
    recorded_work = replace(
        open_work,
        work_file=DailyListDataset.RECORDED_ITEMS.value,
        compared_work=ComparedWork.FINISHED,
    )
    (folder / WorkComparisons.file_name).unlink()

    command(recorded_work)

    finding = JudgementsMayKnowOutcome(
        work_names=(
            "owner/repo:thesis/figure-script",
            "owner/repo:toolbox/faster-build",
        )
    )
    assert capsys.readouterr().err.splitlines() == str(finding).splitlines()


@pytest.mark.parametrize(
    ("compared_work", "identifiers"),
    [
        (ComparedWork.RECORDED, ["figure-script", "faster-build", "new-theme"]),
        (ComparedWork.FINISHED, ["figure-script", "faster-build"]),
    ],
)
def test_recorded_items_are_compared_by_what_was_known_before_they_began(
    open_work: ComparisonSettings, compared_work: ComparedWork, identifiers: list[str]
):
    """
    The record's later kind and size, and the folder's corrections and preferences, are
    left out; so is the item whose work had begun before it was written down.
    """
    recorded_work = replace(
        open_work,
        work_file=DailyListDataset.RECORDED_ITEMS.value,
        compared_work=compared_work,
    )
    tasks = recorded_work.compared_tasks()

    assert [task.work_reference.item_identifier for task in tasks] == identifiers
    assert {
        (task.known_kind, task.size_bucket, task.focus_area_name) for task in tasks[:2]
    } == {(None, None, None)}
    assert {
        contribution.feature
        for task in tasks
        for contribution in recorded_work.order_catalogue().benefit_order.explain(
            task=task
        )
        if contribution.feature in WorkFeature
    } <= {WorkFeature.EFFORT}


def test_an_issue_not_labelled_a_bug_is_listed_without_a_kind(
    settings: PrivateRankingSettings, private_folder: Path, tmp_path: Path
):
    """
    The ranking calls every issue a bug; the folder's description of issue 7 does not.
    """
    judgements = BenefitJudgements.read_from(folder=private_folder).judgements
    timetable = replace(
        judgements[-1],
        work=IssueReference(repository=judgements[-1].work.repository, number=7),
    )
    TextFile(path=private_folder / BenefitJudgements.file_name).write(
        text=json.dumps(
            BenefitJudgements(judgements=(judgements[-1], timetable)).to_json()
        )
    )
    daily_list = written_list(settings, output=tmp_path / "list.json")

    assert {entry.title: entry.kind for entry in daily_list.entries[:2]} == {
        "Calendar export loses an appointment": WorkKind.BUG,
        "Print the weekly timetable": None,
    }
