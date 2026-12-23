"""
The order the existing recommender would have given on a past day, from what is still
known about that day.
"""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import date
from functools import cached_property

import rustworkx
from cases import EXPERIMENT_DIRECTORY

from basstler.github.pull_request_state import LiveState, PullRequestRecord
from basstler.github.repository import PullRequestReference
from basstler.github.states import RestPullRequestState
from basstler.json_model import ValidatedJSONModel
from basstler.plan.structure import Item
from basstler.recommender.forecast.pace import WorkHistory
from basstler.recommender.forecast.plan_history import PlansOfTheDay
from basstler.recommender.forecast.pull_request_history import (
    PullRequestHistory,
    PullRequestLifetime,
)
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.task_source import PullRequestStageSource, RepositoryWork
from basstler.recommender.work_ranker import WorkRanker
from basstler.recommender.work_task import PullRequestStageTask
from basstler.text_file import TextFile

POLICY_FILE = (
    EXPERIMENT_DIRECTORY.parents[1]
    / "test_support/basstler_testing/dataset/priority-policy/ranking.yaml"
)
"""
The policy ranked by: the one the repository's own ranking tests use.
"""


class FirstReview(ValidatedJSONModel):
    """
    When a pull request was first reviewed.
    """

    number: int
    """
    The pull request's number.
    """

    reviewed_on: date | None
    """
    The day of its first review, ``None`` when it never had one.
    """

    @classmethod
    def days_by_number(cls) -> dict[int, date]:
        """
        :return: The day of each first review kept with the experiment.
        """
        lines = TextFile(
            path=EXPERIMENT_DIRECTORY / "data" / "first_reviews.jsonl"
        ).read()
        reviews = [cls.from_json(data=json.loads(line)) for line in lines.splitlines()]
        return {
            review.number: review.reviewed_on
            for review in reviews
            if review.reviewed_on is not None
        }


@dataclass(frozen=True, kw_only=True)
class RecommenderOrder:
    """
    Ranks one past day's open pull requests as the recommender does.

    .. note:: Draft state, checks, threads and conflicts of a past day are not known, so
        every pull request is taken as a draft without any.
    """

    history: WorkHistory
    """
    The plans and pull requests.
    """

    day: date
    """
    The day whose first moment is looked at from.
    """

    counts_stacks: bool
    """
    Whether a pull request stacked on another counts as waiting on it.
    """

    @cached_property
    def pull_requests(self) -> PullRequestHistory:
        """
        The pull requests as known on the day.
        """
        return self.history.pull_requests.as_known_on(day=self.day)

    @cached_property
    def repository_work(self) -> RepositoryWork:
        """
        The day's plans, each item holding the state of its pull request then.
        """
        plan_history = self.history.plan_history
        first_reviews = FirstReview.days_by_number()
        plans = deepcopy(plan_history.days[self.day].plans)
        for plan in plans:
            for item in plan.items:
                known = self.pull_requests.by_number.get(item.pull_request_number)
                if (
                    known is None
                    or str(plan.repository_of(item=item))
                    not in plan_history.repository_names
                ):
                    continue
                item.pull_request_reference = PullRequestReference(
                    repository=plan_history.repository, number=known.number
                )
                self._fill_in(
                    item=item,
                    pull_request=known,
                    was_reviewed=first_reviews.get(known.number, self.day) < self.day,
                )
        return RepositoryWork(
            repository=plan_history.repository,
            plans=PlansOfTheDay(day=self.day, plans=plans).resolvers,
        )

    @staticmethod
    def _fill_in(
        *, item: Item, pull_request: PullRequestLifetime, was_reviewed: bool
    ) -> None:
        """
        Give an item the live state its pull request had.

        :param was_reviewed: Whether a review was submitted before the day.
        """
        if not pull_request.is_open:
            item.live_state = (
                LiveState.MERGED
                if pull_request.merged_at is not None
                else LiveState.CLOSED_UNMERGED
            )
            return
        item.live_state = LiveState.OPEN_DRAFT
        item.pull_request_record = PullRequestRecord(
            state=RestPullRequestState.OPEN,
            draft=True,
            changed_line_count=pull_request.changed_line_count,
            review_count=int(was_reviewed),
        )

    @cached_property
    def ranked_tasks(self) -> tuple[PullRequestStageTask, ...]:
        """
        What the recommender lists, the one ranked first leading.
        """
        policy = PriorityPolicy.from_yaml(text=TextFile(path=POLICY_FILE).read())
        ranker = WorkRanker(policy=policy, sources=(ListedTasks(order=self),))
        return tuple(ranker.rank(repositories=(self.repository_work,)).tasks)

    @cached_property
    def ranked_numbers(self) -> tuple[int, ...]:
        """
        The open pull requests the recommender lists, the one ranked first leading.
        """
        return tuple(
            dict.fromkeys(task.item.pull_request_number for task in self.ranked_tasks)
        )

    @property
    def waiting_counts(self) -> dict[int, int]:
        """
        How much waits on each listed pull request, by its number, as its best ranked
        item counts it.
        """
        return {
            task.item.pull_request_number: task.leverage
            for task in reversed(self.ranked_tasks)
        }

    @cached_property
    def waiting_on_stacks(self) -> rustworkx.PyDiGraph:
        """
        The recommender's graph of items, each open pull request a node of its own that
        its items share, with an edge from one stacked on another to that one.
        """
        dependents = self.repository_work.dependent_items
        graph = dependents.graph.copy()
        nodes = {
            known.number: graph.add_node(known)
            for known in self.pull_requests.open_pull_requests
        }
        for index, item in zip(
            dependents.graph.node_indices(), dependents.graph.nodes(), strict=True
        ):
            if item.has_open_pull_request:
                graph.add_edge(index, nodes[item.pull_request_number], None)
                graph.add_edge(nodes[item.pull_request_number], index, None)
        for number, node in nodes.items():
            base = self.pull_requests.by_head_branch_name.get(
                self.pull_requests.by_number[number].base_branch_name
            )
            if base is not None and base.is_open:
                graph.add_edge(node, nodes[base.number], None)
        return graph

    def count_waiting_through_stacks(self, *, task: PullRequestStageTask) -> int:
        """
        :param task: A listed pull request.
        :return: How many items still to be done, and open pull requests no item names,
            wait on it only once stacks are counted.
        """
        dependents = self.repository_work.dependent_items
        graph = self.waiting_on_stacks
        items = zip(
            dependents.graph.node_indices(), dependents.graph.nodes(), strict=True
        )
        index = next(index for index, item in items if item is task.item)
        found = rustworkx.ancestors(graph, index) - rustworkx.ancestors(
            dependents.graph, index
        )
        return sum(
            waiting not in dependents.set_aside_node_indices
            and not graph[waiting].is_effectively_done()
            and graph[waiting].pull_request_number != task.item.pull_request_number
            if isinstance(graph[waiting], Item)
            else graph[waiting].number not in self.planned_numbers
            for waiting in found
        )

    @cached_property
    def planned_numbers(self) -> frozenset[int]:
        """
        The open pull requests an item names, which that item counts for.
        """
        return frozenset(
            item.pull_request_number
            for item in self.repository_work.dependent_items.graph.nodes()
            if item.has_open_pull_request
        )


@dataclass(frozen=True, kw_only=True)
class ListedTasks(PullRequestStageSource):
    """
    The recommender's open pull requests on one past day.
    """

    order: RecommenderOrder
    """
    The day, and whether stacks count.
    """

    def tasks_in(self, *, work: RepositoryWork) -> list[PullRequestStageTask]:
        """
        As :meth:`PullRequestStageSource.tasks_in`, with the stacks counted when asked.
        """
        tasks = super().tasks_in(work=work)
        if not self.order.counts_stacks:
            return tasks
        return [
            replace(
                task,
                leverage=task.leverage
                + self.order.count_waiting_through_stacks(task=task),
            )
            for task in tasks
        ]
