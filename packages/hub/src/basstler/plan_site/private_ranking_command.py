"""
The experimental ``basstler recommender`` commands ordering a published ranking anew by
what the owner's private folder says.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from itertools import combinations
from pathlib import Path

from cyclopts import App, Parameter

from basstler.plan_site.daily_list import DailyList
from basstler.plan_site.published_task import PublishedTask
from basstler.plan_site.recommendations import Recommendations
from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.benefit_order import BenefitWeights
from basstler.recommender.day_plan import DayPlanner
from basstler.recommender.order_catalogue import OrderCatalogue
from basstler.recommender.order_comparison import (
    OrderPairing,
    OrderScorer,
    PairQuestions,
    SignTest,
)
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.private_inputs import WorkComparisons
from basstler.recommender.work_order import OrderStrategy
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
    Whose open work is ordered, by what and for which day.
    """

    recommendations: Path
    """
    The ranking a site build wrote, ``recommendations.json``.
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

    def published_ranking(self) -> Recommendations:
        """
        :raises pydantic.ValidationError: If the file holds no ranking.
        :return: The ranking.
        """
        return Recommendations.from_json(
            data=json.loads(TextFile(path=self.recommendations).read())
        )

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

    def orderable_tasks(self) -> tuple[AssessedTask, ...]:
        """
        :raises PrivateFolderMissing: If there is no private folder.
        :raises pydantic.ValidationError: If a file read is broken.
        :return: The tasks a day's list may hold to work on, first published first.
        """
        assessed = OwnerKnowledge.read_from(folder=self.private_folder).assess(
            tasks=PublishedTask.every_task_of(recommendations=self.published_ranking()),
            policy=self.owner_policy(),
            day=self.day,
        )
        return tuple(
            task
            for task in assessed
            if task.is_benefit_known and not task.is_never_listed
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
    output: Path,
    strategy: tuple[OrderStrategy, ...] = (OrderStrategy.BENEFIT,),
) -> None:
    """
    Write the day's short list as JSON.

    :param output: The file to write. It holds private judgements.
    :param strategy: Each order proposing entries; several take turns.
    :raises PrivateFolderMissing: If there is no private folder.
    :raises pydantic.ValidationError: If a file read is broken.
    """
    knowledge = OwnerKnowledge.read_from(folder=settings.private_folder)
    recommendations = settings.published_ranking()
    catalogue = settings.order_catalogue()
    plan = DayPlanner(
        policy=catalogue.policy,
        knowledge=knowledge,
        benefit_order=catalogue.benefit_order,
        orders=tuple(catalogue.order_by_strategy[chosen] for chosen in strategy),
    ).plan(
        tasks=PublishedTask.every_task_of(recommendations=recommendations),
        waiting=recommendations.waiting,
    )
    daily_list = DailyList.from_day_plan(plan=plan)
    TextFile(path=output).write(
        text=f"{json.dumps(daily_list.to_json(), indent=2, ensure_ascii=False)}\n"
    )
    logger.info(
        f"{daily_list.shown} of {daily_list.total} listed in {output.as_posix()}"
    )


@private_ranking_app.command(name="draw-questions")
def draw_questions(
    settings: PrivateRankingSettings,
    *,
    first: OrderStrategy = OrderStrategy.BENEFIT,
    second: OrderStrategy = OrderStrategy.TODAY,
    disagreements: int = 40,
    random_pairs: int = 20,
) -> None:
    """
    Draw the pairs of work the owner is asked to compare into the private folder.

    :param first: One of the two orders compared.
    :param second: The other.
    :param disagreements: How many pairs to draw that the two disagree on.
    :param random_pairs: How many to draw from every other pair.
    :raises PrivateFolderMissing: If there is no private folder.
    :raises pydantic.ValidationError: If a file read is broken.
    :raises QuestionsAlreadyDrawn: If the folder already holds questions.
    """
    order_by_strategy = settings.order_catalogue().order_by_strategy
    pairing = OrderPairing(
        first_order=order_by_strategy[first],
        second_order=order_by_strategy[second],
        tasks=settings.orderable_tasks(),
    )
    questions = pairing.draw_questions(
        disagreement_count=disagreements, random_count=random_pairs, seed=settings.seed
    )
    PairQuestions(questions=questions).write_to(folder=settings.private_folder)
    logger.info(
        f"{first} and {second} disagree on {len(pairing.disagreements)} of "
        f"{len(pairing.pairs)} pairs; {len(questions)} questions drawn"
    )


@private_ranking_app.command(name="score-orders")
def score_orders(settings: PrivateRankingSettings) -> None:
    """
    Print how often each order agrees with the owner's comparisons, those drawn because
    two orders disagree left out, and a sign test over the latter.

    :raises PrivateFolderMissing: If there is no private folder.
    :raises pydantic.ValidationError: If a file read is broken.
    """
    questions = PairQuestions.read_from(folder=settings.private_folder)
    comparisons = WorkComparisons.read_from(folder=settings.private_folder).comparisons
    scorer = OrderScorer(
        tasks=settings.orderable_tasks(),
        comparisons=tuple(
            comparison
            for comparison in comparisons
            if comparison.pair not in questions.disagreement_pairs
        ),
    )
    for order in settings.order_catalogue().order_by_strategy.values():
        agreement = scorer.score(order=order)
        logger.info(
            f"{agreement.strategy}: agrees with {agreement.agreed_count}, disagrees "
            f"with {agreement.disagreed_count}, not compared "
            f"{agreement.not_compared_count}"
        )
    for first, second in combinations(OrderStrategy, 2):
        sign_test = SignTest.from_answers(
            first_strategy=first,
            second_strategy=second,
            questions=questions.questions,
            comparisons=comparisons,
        )
        if sign_test.answer_count == 0:
            continue
        logger.info(
            f"{first} against {second}: {sign_test.first_win_count} to "
            f"{sign_test.second_win_count}, p = {sign_test.p_value:.3f}"
        )
