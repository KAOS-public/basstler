"""
The experimental ``basstler recommender`` commands ordering a published ranking anew by
what the owner's private folder says.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from itertools import combinations
from pathlib import Path
from typing import Annotated

from cyclopts import App, Parameter
from cyclopts.validators import Number

from basstler.plan_site.daily_list import DailyList
from basstler.plan_site.published_task import PublishedTask
from basstler.plan_site.recommendations import Recommendations
from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.benefit_order import BenefitWeights
from basstler.recommender.day_plan import DayPlanner
from basstler.recommender.exceptions import JudgementsMayKnowOutcome
from basstler.recommender.order_catalogue import OrderCatalogue
from basstler.recommender.order_comparison import (
    OrderContest,
    OrderPairing,
    OrderScorer,
    QuestionKey,
)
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
    knowledge = OwnerKnowledge.read_from(folder=settings.private_folder)
    ranking = Recommendations.read_from(file=recommendations)
    catalogue = settings.order_catalogue()
    plan = DayPlanner(
        policy=catalogue.policy,
        knowledge=knowledge,
        benefit_order=catalogue.benefit_order,
        orders=tuple(catalogue.order_by_strategy[chosen] for chosen in strategy),
    ).plan(
        tasks=PublishedTask.every_task_of(recommendations=ranking),
        waiting=ranking.waiting,
        built_on=ranking.built_at.date(),
    )
    daily_list = DailyList.from_day_plan(plan=plan)
    TextFile(path=output).write(
        text=f"{json.dumps(daily_list.to_json(), indent=2, ensure_ascii=False)}\n"
    )
    logger.info(
        f"{daily_list.shown} listed of {daily_list.ready_or_waiting} ready or waiting, "
        f"in {output.as_posix()}"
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
    logger.info(
        f"{first} and {second} disagree on {len(pairing.disagreements)} of "
        f"{len(pairing.pairs)} pairs; {len(key.disagreement_pairs)} of these and "
        f"{len(key.drawn_pairs) - len(key.disagreement_pairs)} random pairs drawn"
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
    Print how often each order agrees with the owner's comparisons, those drawn because
    two orders disagree left out, and two tests over the latter.

    :raises PrivateFolderMissing: If there is no private folder.
    :raises pydantic.ValidationError: If a file read is broken.
    """
    key = QuestionKey.read_from(folder=settings.private_folder)
    comparisons = WorkComparisons.read_from(folder=settings.private_folder)
    unanswered_count = sum(
        drawn.pair not in comparisons.last_by_pair for drawn in key.drawn_pairs
    )
    logger.info(f"{unanswered_count} of {len(key.drawn_pairs)} questions unanswered")
    scorer = OrderScorer(
        tasks=settings.compared_tasks(),
        comparisons=tuple(
            comparison
            for pair, comparison in comparisons.last_by_pair.items()
            if pair not in key.disagreement_pairs
        ),
    )
    for order in settings.order_catalogue().order_by_strategy.values():
        agreement = scorer.score(order=order)
        logger.info(
            f"{agreement.strategy}: agrees with {agreement.agreed_count}, disagrees "
            f"with {agreement.disagreed_count}, undecided "
            f"{agreement.undecided_count}, not compared {agreement.not_compared_count}"
        )
    compared = {task.work_reference for task in scorer.tasks}
    for first, second in combinations(OrderStrategy, 2):
        contest = OrderContest.from_answers(
            first_strategy=first,
            second_strategy=second,
            drawn_pairs=[drawn for drawn in key.drawn_pairs if drawn.pair <= compared],
            comparisons=comparisons,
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
