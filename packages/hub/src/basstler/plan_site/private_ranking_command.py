"""
The experimental ``basstler recommender`` commands ordering a published ranking anew by
what the owner's private folder says.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from itertools import combinations
from pathlib import Path
from typing import Annotated

from cyclopts import App, Parameter
from cyclopts.validators import Number

from basstler.plan_site.daily_list import DailyList, DailyListEntry
from basstler.plan_site.published_task import PublishedTask
from basstler.plan_site.recommendations import Recommendations
from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.benefit_order import BenefitWeights
from basstler.recommender.day_plan import DayPlanner
from basstler.recommender.exceptions import (
    AnswersToNoQuestion,
    JudgementsMayKnowOutcome,
)
from basstler.recommender.extra_work import ExtraWork
from basstler.recommender.order_catalogue import OrderCatalogue
from basstler.recommender.order_comparison import (
    AnsweredQuestions,
    OrderContest,
    OrderPairing,
    PairOrigin,
    QuestionKey,
)
from basstler.recommender.owner_settings import EntriesADay, NewWorkSetting
from basstler.recommender.page_words import AreaWords
from basstler.recommender.plain_findings import FindingWords
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.private_inputs import WorkComparisons
from basstler.recommender.recorded_items import ItemRecord, RecordedEnd
from basstler.recommender.work_order import OrderStrategy
from basstler.recommender.work_task import WorkTask
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""

# %% what is ordered


@Parameter(name="*")
@dataclass(frozen=True, kw_only=True)
class PrivateRankingSettings:
    """
    What orders work, and for which day.
    """

    private_folder: Path
    """
    The folder with the owner's private inputs, kept outside every public repository.
    """

    policy: Path
    """
    The priority policy file.
    """

    day: date = field(default_factory=date.today)
    """
    The day the work is ordered for, by default today.
    """

    seed: int = 0
    """
    What the random order and the drawn questions are made from.
    """

    def owner_policy(self) -> PriorityPolicy:
        """
        :raises pydantic.ValidationError: If the file breaks a rule of the policy.
        :return: The policy.
        """
        return PriorityPolicy.from_yaml(text=TextFile(path=self.policy).read())

    def order_catalogue(self) -> OrderCatalogue:
        """
        :raises pydantic.ValidationError: If the policy or the weights are broken.
        :return: Every order there is to choose from.
        """
        return OrderCatalogue(
            policy=self.owner_policy(),
            day=self.day,
            weights=BenefitWeights.read_from(folder=self.private_folder),
            seed=self.seed,
        )


class ComparedWork(StrEnum):
    """
    Which work orders are compared on, and so what kind of file holds it.
    """

    PUBLISHED = "published"
    """
    The open work of a site's ``recommendations.json``, with all the owner knows of it.
    """

    RECORDED = "recorded"
    """
    Every item of a record, finished or not, as known before its work began.
    """

    FINISHED = "finished"
    """
    The finished items of a record, as known before their work began.
    """


@Parameter(name="*")
@dataclass(frozen=True, kw_only=True)
class ComparisonSettings(PrivateRankingSettings):
    """
    What orders are compared on.
    """

    work_file: Path
    """
    The file holding the work.
    """

    compared_work: ComparedWork = ComparedWork.PUBLISHED
    """
    Which work of what kind of file.
    """

    def compared_tasks(self) -> tuple[AssessedTask, ...]:
        """
        :raises PrivateFolderMissing: If there is no private folder.
        :raises pydantic.ValidationError: If a file read is broken.
        :return: The tasks whose benefit was judged and that are not set aside.
        """
        knowledge = OwnerKnowledge.read_from(folder=self.private_folder)
        if self.compared_work is not ComparedWork.PUBLISHED:
            # Corrections, preferences and problems may date from after the start.
            knowledge = OwnerKnowledge(benefits=knowledge.benefits)
        assessed = knowledge.assess(
            tasks=self._work_tasks(), policy=self.owner_policy(), day=self.day
        )
        return tuple(
            task
            for task in assessed
            if task.is_benefit_known and not task.is_never_listed
        )

    def warn_of_known_outcomes(self) -> None:
        """
        Print a finding when work of a record was judged by what may tell how it went.
        """
        if self.compared_work is ComparedWork.PUBLISHED:
            return
        work_names = dict.fromkeys(
            benefit.written_name
            for task in self.compared_tasks()
            for benefit in task.benefits
            if benefit.may_know_outcome
        )
        if work_names:
            finding = JudgementsMayKnowOutcome(work_names=tuple(work_names))
            logger.warning(str(finding))

    def _work_tasks(self) -> tuple[WorkTask, ...]:
        """
        :return: The tasks :attr:`work_file` holds.
        """
        if self.compared_work is ComparedWork.PUBLISHED:
            return PublishedTask.every_task_of(
                recommendations=Recommendations.read_from(file=self.work_file)
            )
        return tuple(
            task
            for task in ItemRecord.read_from(file=self.work_file).tasks
            if self.compared_work is ComparedWork.RECORDED
            or task.recorded.end is RecordedEnd.LANDED
        )


# %% the day's list


@dataclass(frozen=True, kw_only=True)
class DailyListMaker:
    """
    Chooses a day's list.
    """

    settings: PrivateRankingSettings
    """
    What orders the work.
    """

    recommendations: Path
    """
    The ranking a site build wrote, ``recommendations.json``.
    """

    strategies: tuple[OrderStrategy, ...] = (OrderStrategy.BENEFIT,)
    """
    Each order proposing entries; several take turns.
    """

    standing: tuple[DailyListEntry, ...] = ()
    """
    The entries of an earlier list of the day: each whose work may still be listed stays
    as it is, in its order, before what comes in.
    """

    @property
    def daily_list(self) -> DailyList:
        """
        The list.

        :raises PrivateFolderMissing: If there is no private folder.
        :raises pydantic.ValidationError: If a file read is broken.
        """
        knowledge = OwnerKnowledge.read_from(folder=self.settings.private_folder)
        ranking = Recommendations.read_from(file=self.recommendations)
        catalogue = self.settings.order_catalogue()
        policy = knowledge.settings.applied_to(policy=catalogue.policy)
        plan = DayPlanner(
            policy=policy,
            knowledge=knowledge,
            benefit_order=catalogue.benefit_order,
            orders=tuple(
                catalogue.order_by_strategy[chosen] for chosen in self.strategies
            ),
            most_tasks_a_day=knowledge.settings.in_effect(kind=EntriesADay).value,
            new_work=knowledge.settings.in_effect(kind=NewWorkSetting).value,
            fallback=ExtraWork.next_step_under(policy=policy),
            standing=tuple(entry.standing for entry in self.standing),
        ).plan(
            tasks=PublishedTask.every_task_of(recommendations=ranking),
            waiting=ranking.waiting,
            built_on=ranking.built_at.date(),
        )
        return DailyList.from_day_plan(
            plan=plan, words=FindingWords(areas=AreaWords(policy=policy))
        ).keeping(standing=self.standing)


# %% the commands

private_ranking_app = App(name="private-ranking")
"""
The commands, which the ``recommender`` group mounts beside its own.
"""


@private_ranking_app.command(name="daily-list")
def write_daily_list(
    settings: PrivateRankingSettings,
    *,
    recommendations: Path,
    output: Path,
    strategy: tuple[OrderStrategy, ...] = (OrderStrategy.BENEFIT,),
) -> None:
    """
    Write the day's short list as JSON.

    :param recommendations: The ranking a site build wrote, ``recommendations.json``.
    :param output: The file to write, which holds private judgements. An earlier one is
        gone even when no list is written.
    :param strategy: Each order proposing entries; several take turns.
    :raises PrivateFolderMissing: If there is no private folder.
    :raises pydantic.ValidationError: If a file read is broken.
    """
    output.unlink(missing_ok=True)
    daily_list = DailyListMaker(
        settings=settings, recommendations=recommendations, strategies=strategy
    ).daily_list
    daily_list.write_to(file=output)
    logger.info(
        f"{daily_list.shown} listed of {daily_list.ready_or_waiting} ready or waiting, "
        f"in {output.as_posix()}"
    )
    logger.info(
        f"{daily_list.ends_not_asked_count} more may be finished; each is asked about "
        "once it comes up"
    )


@private_ranking_app.command(name="draw-questions")
def draw_questions(
    settings: ComparisonSettings,
    *,
    first: OrderStrategy = OrderStrategy.BENEFIT,
    second: OrderStrategy = OrderStrategy.TODAY,
    disagreements: Annotated[int, Parameter(validator=Number(gte=0))] = 40,
    random_pairs: Annotated[int, Parameter(validator=Number(gte=0))] = 20,
    most_pairs_per_work: Annotated[int, Parameter(validator=Number(gte=1))] = 2,
) -> None:
    """
    Draw the pairs of work the owner is asked to compare into the private folder, and
    into another file the key, which they must not open before they answered.

    :param first: One of the two orders compared.
    :param second: The other.
    :param disagreements: How many pairs to draw that the two disagree on.
    :param random_pairs: How many to draw before those, from every pair.
    :param most_pairs_per_work: The most pairs one piece of work may stand in.
    :raises PrivateFolderMissing: If there is no private folder.
    :raises pydantic.ValidationError: If a file read is broken.
    :raises QuestionsAlreadyDrawn: If the folder already holds questions or a key.
    """
    order_by_strategy = settings.order_catalogue().order_by_strategy
    pairing = OrderPairing(
        first_order=order_by_strategy[first],
        second_order=order_by_strategy[second],
        tasks=settings.compared_tasks(),
    )
    key = pairing.draw_questions(
        disagreement_count=disagreements,
        random_count=random_pairs,
        seed=settings.seed,
        most_pairs_per_work=most_pairs_per_work,
    )
    key.write_with_questions(tasks=pairing.tasks, folder=settings.private_folder)
    disagreement_count = sum(
        drawn.origin is PairOrigin.DISAGREEMENT for drawn in key.drawn_pairs
    )
    logger.info(
        f"{first} and {second} disagree on {len(pairing.disagreements)} of "
        f"{len(pairing.pairs)} pairs; {disagreement_count} of these and "
        f"{len(key.drawn_pairs) - disagreement_count} random pairs drawn"
    )
    for order in (pairing.first_order, pairing.second_order):
        logger.info(
            f"{order.strategy} cannot tell apart {order.count_ties(tasks=pairing.tasks)} "
            f"of {len(pairing.pairs)} pairs"
        )
    settings.warn_of_known_outcomes()


@private_ranking_app.command(name="score-orders")
def score_orders(settings: ComparisonSettings) -> None:
    """
    Print how many questions are answered, how often each order agrees with the answers
    to the random pairs, and two tests over the answers to the pairs two orders disagree
    on. Every answer counts, also once its work has left the ranking.

    :raises PrivateFolderMissing: If there is no private folder.
    :raises pydantic.ValidationError: If a file read is broken.
    """
    questions = AnsweredQuestions(
        key=QuestionKey.read_from(folder=settings.private_folder),
        comparisons=WorkComparisons.read_from(folder=settings.private_folder),
    )
    for line in questions.count_lines():
        logger.info(line)
    if questions.answers_to_no_question:
        finding = AnswersToNoQuestion(
            file_name=questions.comparisons.file_name,
            pair_names=tuple(
                comparison.written_name
                for comparison in questions.answers_to_no_question
            ),
        )
        logger.warning(str(finding))
    tasks = settings.compared_tasks()
    for order in settings.order_catalogue().order_by_strategy.values():
        agreement = questions.score(order=order, tasks=tasks)
        logger.info(
            f"{agreement.strategy}: agrees with {agreement.agreed_count}, disagrees "
            f"with {agreement.disagreed_count}, undecided "
            f"{agreement.undecided_count}, not compared {agreement.not_compared_count}"
        )
    for first, second in combinations(OrderStrategy, 2):
        contest = OrderContest.from_answers(
            first_strategy=first,
            second_strategy=second,
            drawn_pairs=questions.key.drawn_pairs,
            comparisons=questions.comparisons,
        )
        sign_test = contest.sign_test
        if sign_test.answer_count == 0:
            continue
        logger.info(
            f"{first} against {second}: {sign_test.first_win_count} to "
            f"{sign_test.second_win_count}, p = "
            f"{contest.estimate_chance_of_random_orders():.3f} against random orders "
            f"of the work, {sign_test.p_value:.3f} by the sign test, which takes every "
            "answer as independent"
        )
    settings.warn_of_known_outcomes()
