"""
Building the order each strategy names.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from basstler.recommender.benefit_order import (
    BenefitOrder,
    BenefitWeights,
    EqualWeightsOrder,
)
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.work_order import (
    OrderStrategy,
    RandomOrder,
    SmallestFirstOrder,
    TodayOrder,
    WorkOrder,
)


@dataclass(frozen=True, kw_only=True)
class OrderCatalogue:
    """
    One order of every strategy, for one owner and day.
    """

    policy: PriorityPolicy
    """
    The policy today's order ranks by.
    """

    day: date
    """
    The day the work is ordered for.
    """

    weights: BenefitWeights = BenefitWeights()
    """
    The owner's weights, which only the benefit order takes.
    """

    seed: int = 0
    """
    What the random order is drawn from.
    """

    @property
    def benefit_order(self) -> BenefitOrder:
        """
        The order by the owner's weights.
        """
        return BenefitOrder(day=self.day, weights=self.weights)

    @property
    def order_by_strategy(self) -> dict[OrderStrategy, WorkOrder]:
        """
        Each strategy's order.
        """
        orders = (
            self.benefit_order,
            EqualWeightsOrder(day=self.day),
            TodayOrder(policy=self.policy),
            SmallestFirstOrder(),
            RandomOrder(seed=self.seed),
        )
        return {order.strategy: order for order in orders}
