"""
Tests for basstler.recommender.work_ranker: the order the policy ranks tasks in, what a
ranked task says of itself, and how the day's queue is filled.
"""

from __future__ import annotations

import dataclasses
from enum import IntEnum

from basstler.github.constants import MergeableState
from basstler.github.states import CombinedCheckState
from basstler.plan.exceptions import UnknownManifestValue
from basstler.plan.model import ItemStatus, ManifestKey
from basstler.plan.work_classification import WorkKind
from basstler.recommender.exceptions import (
    ItemLacksRankingKey,
    ItemServesNoFocusArea,
    TaskExceedsPointBudgetOfTheDay,
)
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.task_source import (
    PullRequestStageSource,
    RepositoryWork,
    StartableItemSource,
)
from basstler.recommender.work_ranker import (
    DayOfOneFocusArea,
    DayOfOneKind,
    DiverseDay,
    QueueOfTheDay,
    RankedWork,
    WorkRanker,
)
from basstler.recommender.work_task import (
    IssueTask,
    StartableItemTask,
    WaitingReason,
    WaitingWork,
)

from basstler.text_file import TextFile
from basstler_testing.constants.paths import PriorityPolicyFile
from basstler_testing.manifest_builders import manifest_item

from .ranked_work_builders import (
    PULL_REQUEST_NUMBER,
    REPOSITORY,
    RecordedIssues,
    open_pull_request_on,
    ranking_policy,
    repository_work,
    resolved_plan,
)


def ranker() -> WorkRanker:
    """
    :return: A ranker by the dataset's ranking policy that draws no issues.
    """
    return WorkRanker(
        policy=ranking_policy(),
        sources=(PullRequestStageSource(), StartableItemSource()),
    )


def ranked_identifiers(*items, issues=()) -> list[str]:
    """
    :param items: The items of one plan, as a manifest writes them; one naming a pull
        request has it open as a draft.
    :param issues: The issues others opened on the repository.
    :return: The ranked tasks' item ids, first ranked first.
    """
    plan = resolved_plan(*items)
    for item in plan.plan.items:
        if item.pull_request_number is not None:
            open_pull_request_on(item, draft=True)
    ranked = ranker().rank(repositories=[repository_work(plan, issues=issues)])
    return [entry.item.identifier for entry in ranked.tasks]


# %% the order


def test_tasks_rank_by_the_policys_kind_order_first():
    """
    The policy ranks a bug before maintenance before a feature, whatever the plan's
    order.
    """
    assert ranked_identifiers(
        manifest_item("feature", kind=WorkKind.FEATURE.value),
        manifest_item("maintenance", kind=WorkKind.MAINTENANCE.value),
        manifest_item("bug", kind=WorkKind.BUG.value),
    ) == ["bug", "maintenance", "feature"]


def test_a_task_of_no_kind_ranks_after_every_kind():
    """
    An item saved before kinds existed names none.
    """
    assert ranked_identifiers(
        manifest_item("kindless", kind=None),
        manifest_item("feature", kind=WorkKind.FEATURE.value),
    ) == ["feature", "kindless"]


def test_moving_an_open_pull_request_on_ranks_before_starting_an_item_of_its_kind():
    """
    Both are features; the second has an open draft pull request.
    """
    assert ranked_identifiers(
        manifest_item("new"),
        manifest_item(
            "open",
            status=ItemStatus.IN_PROGRESS.value,
            pull_request_number=PULL_REQUEST_NUMBER,
        ),
    ) == ["open", "new"]


def test_the_kind_order_outranks_an_open_pull_request():
    """
    Starting a bug ranks before moving a feature's pull request on.
    """
    assert ranked_identifiers(
        manifest_item(
            "open-feature",
            status=ItemStatus.IN_PROGRESS.value,
            pull_request_number=PULL_REQUEST_NUMBER,
        ),
        manifest_item("new-bug", kind=WorkKind.BUG.value),
    ) == ["new-bug", "open-feature"]


def open_pull_requests_ranked(**review_counts: int | None) -> list[str]:
    """
    :param review_counts: How many reviews the open draft pull request of each item
        has, by the item's id, in the plan's order; the first item has an item waiting
        on it.
    :return: The ranked tasks' item ids, first ranked first.
    """
    plan = resolved_plan(
        *(
            manifest_item(
                identifier,
                status=ItemStatus.IN_PROGRESS.value,
                pull_request_number=PULL_REQUEST_NUMBER,
            )
            for identifier in review_counts
        ),
        manifest_item("waiting", depends_on=[next(iter(review_counts))]),
    )
    for item, review_count in zip(
        plan.plan.items, review_counts.values(), strict=False
    ):
        open_pull_request_on(item, draft=True, review_count=review_count)
    ranked = ranker().rank(repositories=[repository_work(plan)])
    return [entry.item.identifier for entry in ranked.tasks]


def test_a_pull_request_reviewed_before_ranks_before_one_never_reviewed():
    """
    The reviewed one ranks first though an item waits on the other.
    """
    assert open_pull_requests_ranked(unreviewed=0, reviewed=2) == [
        "reviewed",
        "unreviewed",
    ]


def test_a_pull_request_whose_reviews_were_not_read_ranks_as_never_reviewed():
    """
    Unread reviews are not taken as a review.
    """
    assert open_pull_requests_ranked(unread=None, reviewed=1) == ["reviewed", "unread"]


def test_the_task_more_committed_items_wait_on_ranks_first():
    """
    A deferred item waits on ``few``, which does not count; a not-started one on
    ``many``.
    """
    assert ranked_identifiers(
        manifest_item("few"),
        manifest_item("many"),
        manifest_item(
            "set-aside", depends_on=["few"], status=ItemStatus.DEFERRED.value
        ),
        manifest_item("waiting", depends_on=["many"]),
    ) == ["many", "few"]


def test_what_a_task_frees_does_not_order_it():
    """
    ``frees-one`` frees the one item waiting on it; the two waiting on ``frees-none``
    also wait on an answer.
    """
    ranked = ranker().rank(
        repositories=[
            repository_work(
                resolved_plan(
                    manifest_item("frees-one"),
                    manifest_item("frees-none"),
                    manifest_item("freed", depends_on=["frees-one"]),
                    *(
                        manifest_item(
                            identifier, depends_on=["frees-none"], blockers=["Which?"]
                        )
                        for identifier in ("asks", "asks-too")
                    ),
                )
            )
        ]
    )
    assert [
        (task.item.identifier, task.leverage, task.freed_item_count)
        for task in ranked.tasks
    ] == [("frees-none", 2, 0), ("frees-one", 1, 1)]


def test_the_smaller_task_ranks_first_and_one_not_sized_last():
    """
    The items differ only in the size bucket their estimate names.
    """
    assert ranked_identifiers(
        manifest_item("unsized"),
        manifest_item("large", size="L"),
        manifest_item("small", size="S"),
    ) == ["small", "large", "unsized"]


def test_leverage_outranks_size():
    """
    The large item has an item waiting on it, the small one none.
    """
    assert ranked_identifiers(
        manifest_item("small", size="S"),
        manifest_item("large", size="L"),
        manifest_item("waiting", depends_on=["large"]),
    ) == ["large", "small"]


def test_equally_ranked_tasks_keep_their_plans_order():
    """
    Nothing tells the two items apart.
    """
    assert ranked_identifiers(manifest_item("first"), manifest_item("second")) == [
        "first",
        "second",
    ]


# %% a ranked task


def test_each_ranked_task_holds_its_place_the_first_ranked_first():
    """
    Nothing tells the two items apart, so they keep their plan's order.
    """
    ranked = ranker().rank(
        repositories=[
            repository_work(
                resolved_plan(manifest_item("first"), manifest_item("second"))
            )
        ]
    )
    assert [task.rank for task in ranked.tasks] == [1, 2]


def test_an_open_pull_request_is_sized_by_the_lines_it_changes():
    """
    A change of 120 lines falls in the policy's medium bucket, whatever the item's own
    estimate says.
    """
    policy = ranking_policy()
    plan = resolved_plan(
        manifest_item("a", pull_request_number=PULL_REQUEST_NUMBER, size="S")
    )
    open_pull_request_on(plan.plan.items[0], draft=True, changed_line_count=120)
    ranked = ranker().rank(repositories=[repository_work(plan)])
    assert ranked.tasks[0].size_bucket == policy.size_bucket_named(bucket_name="M")


def test_an_open_pull_request_whose_lines_are_unread_is_sized_by_the_items_estimate():
    """
    The record carries no changed line count.
    """
    policy = ranking_policy()
    plan = resolved_plan(
        manifest_item("a", pull_request_number=PULL_REQUEST_NUMBER, size="S")
    )
    open_pull_request_on(plan.plan.items[0], draft=True)
    ranked = ranker().rank(repositories=[repository_work(plan)])
    assert ranked.tasks[0].size_bucket == policy.size_bucket_named(bucket_name="S")


def test_an_item_without_an_estimate_is_not_sized_and_counts_no_points():
    """
    Nothing sizes a not-started item but its own estimate.
    """
    ranked = ranker().rank(
        repositories=[repository_work(resolved_plan(manifest_item("a")))]
    )
    assert ranked.tasks[0].size_bucket is None
    assert ranked.tasks[0].points == 0


def test_an_estimate_naming_no_bucket_of_the_policy_is_a_finding():
    """
    The policy has no ``XXL`` bucket, so the item is not sized.
    """
    plan = resolved_plan(
        manifest_item("a", size="XXL"),
        focus=list(ranking_policy().focus_area_names),
    )
    ranked = ranker().rank(repositories=[repository_work(plan)])
    assert ranked.tasks[0].size_bucket is None
    assert ranked.tasks[0].findings == (
        UnknownManifestValue(key=ManifestKey.SIZE, value="XXL", item_identifier="a"),
    )


def test_a_focus_the_policy_does_not_declare_is_a_finding():
    """
    The item inherits its plan's two areas, of which the policy declares the first.
    """
    declared = ranking_policy().focus_area_names[0]
    plan = resolved_plan(manifest_item("a", size="S"), focus=[declared, "undeclared"])
    ranked = ranker().rank(repositories=[repository_work(plan)])
    assert ranked.tasks[0].findings == (
        UnknownManifestValue(
            key=ManifestKey.FOCUS, value="undeclared", item_identifier="a"
        ),
    )


def test_an_item_serving_no_focus_area_is_a_finding_naming_the_policys_areas():
    """
    Neither the item nor its plan names a focus, though the policy declares areas.
    """
    policy = ranking_policy()
    plan = resolved_plan(manifest_item("a", size="S"))
    ranked = ranker().rank(repositories=[repository_work(plan)])
    assert ranked.tasks[0].findings == (
        ItemServesNoFocusArea(
            item_identifier="a", focus_area_names=policy.focus_area_names
        ),
    )


def test_an_item_naming_no_kind_is_a_finding_saying_which_kinds_it_takes():
    """
    The item is sized, so its missing kind is its only finding.
    """
    plan = resolved_plan(
        manifest_item("a", kind=None, size="S"),
        focus=list(ranking_policy().focus_area_names),
    )
    ranked = ranker().rank(repositories=[repository_work(plan)])
    assert ranked.tasks[0].findings == (
        ItemLacksRankingKey(
            item_identifier="a", key=ManifestKey.KIND, accepted_values=tuple(WorkKind)
        ),
    )


def test_an_item_nothing_sizes_is_a_finding_naming_the_policys_buckets():
    """
    The item has a kind, so its missing size is its only finding.
    """
    policy = ranking_policy()
    plan = resolved_plan(manifest_item("a"), focus=list(policy.focus_area_names))
    ranked = ranker().rank(repositories=[repository_work(plan)])
    assert ranked.tasks[0].findings == (
        ItemLacksRankingKey(
            item_identifier="a",
            key=ManifestKey.SIZE,
            accepted_values=tuple(bucket.name for bucket in policy.size_buckets),
        ),
    )


# %% a pull request that only needs merging


class OtherPullRequest(IntEnum):
    """
    The number of each pull request besides the one under test.
    """

    STACKED = PULL_REQUEST_NUMBER + 1
    """
    The one stacked on it.
    """

    UNRELATED = PULL_REQUEST_NUMBER + 2
    """
    One in neither's stack.
    """


def plan_with_a_stacked_bug(*others: dict, base_size: str = "S", **base_record):
    """
    :param others: Further items of the plan.
    :param base_size: The size estimate of the feature the bug is stacked on.
    :param base_record: The fields of that feature's pull request's record.
    :return: A plan of a feature with an open pull request into the default branch, a
        bug whose pull request conflicts and is stacked on it, and *others*.
    """
    plan = resolved_plan(
        manifest_item(
            "base",
            status=ItemStatus.IN_PROGRESS.value,
            pull_request_number=PULL_REQUEST_NUMBER,
            size=base_size,
        ),
        manifest_item(
            "stacked-bug",
            kind=WorkKind.BUG.value,
            status=ItemStatus.IN_PROGRESS.value,
            pull_request_number=OtherPullRequest.STACKED.value,
            size="S",
        ),
        *others,
    )
    base, stacked = plan.plan.items[:2]
    open_pull_request_on(base, merges_into_default_branch=True, **base_record)
    open_pull_request_on(
        stacked,
        mergeable_state=MergeableState.DIRTY,
        merges_into_default_branch=False,
        base=base.branch,
    )
    return plan


def identifiers_ranked_in(plan) -> list[str]:
    """
    :param plan: A plan holding its items' live state.
    :return: The ranked tasks' item ids, first ranked first.
    """
    ranked = ranker().rank(repositories=[repository_work(plan)])
    return [entry.item.identifier for entry in ranked.tasks]


def test_a_stacked_pull_request_ranks_first_while_the_one_under_it_waits_upstream():
    """
    Nothing is left to do on the pull request under it, so the stacked bug is the next
    job.
    """
    plan = plan_with_a_stacked_bug(
        manifest_item("new-feature"), is_listed_upstream=True
    )
    assert identifiers_ranked_in(plan) == ["stacked-bug", "new-feature"]


def test_the_pull_request_under_a_stacked_one_ranks_before_it():
    """
    The pull request under the stacked bug has a failed check to fix, so it goes first,
    though it is a feature.
    """
    plan = plan_with_a_stacked_bug(check_state=CombinedCheckState.FAILURE)
    assert identifiers_ranked_in(plan) == ["base", "stacked-bug"]


def test_opening_a_pull_request_upstream_ranks_before_every_kind():
    """
    It is one click, so the feature to contribute ranks before the bug to start.
    """
    plan = resolved_plan(
        manifest_item("new-bug", kind=WorkKind.BUG.value),
        manifest_item(
            "to-contribute",
            status=ItemStatus.IN_PROGRESS.value,
            pull_request_number=PULL_REQUEST_NUMBER,
        ),
    )
    open_pull_request_on(
        plan.plan.items[1],
        is_promotable=True,
        check_state=CombinedCheckState.SUCCESS,
        requested_reviewers=[],
    )
    ranked = ranker().rank(repositories=[repository_work(plan)])
    assert [(task.item.identifier, task.points) for task in ranked.tasks] == [
        ("to-contribute", 0),
        ("new-bug", 0),
    ]


def plan_with_a_pull_request_to_merge():
    """
    :return: A plan of a bug to start and a large feature whose ready pull request has
        passed checks, no unresolved thread and no reviewer asked for.
    """
    plan = resolved_plan(
        manifest_item("new-bug", kind=WorkKind.BUG.value, size="S"),
        manifest_item(
            "to-merge",
            status=ItemStatus.IN_PROGRESS.value,
            pull_request_number=PULL_REQUEST_NUMBER,
            size="L",
        ),
    )
    open_pull_request_on(
        plan.plan.items[1],
        check_state=CombinedCheckState.SUCCESS,
        unresolved_review_thread_count=0,
        requested_reviewers=[],
        merges_into_default_branch=True,
    )
    return plan


def test_a_pull_request_that_only_needs_merging_ranks_before_every_kind():
    """
    The feature to merge ranks before the bug to start, against the kind order.
    """
    ranked = ranker().rank(
        repositories=[repository_work(plan_with_a_pull_request_to_merge())]
    )
    assert [entry.item.identifier for entry in ranked.tasks] == ["to-merge", "new-bug"]


def test_merging_counts_no_points_whatever_the_size_of_the_change():
    """
    The pull request to merge is large, and merging it takes no effort.
    """
    ranked = ranker().rank(
        repositories=[repository_work(plan_with_a_pull_request_to_merge())]
    )
    assert ranked.tasks[0].points == 0


# %% open issues


def test_an_issue_nobody_is_assigned_to_ranks_as_a_bug():
    """
    It ranks before starting a feature and after a bug with an open pull request.
    """
    unassigned = RecordedIssues.read().unassigned
    plan = resolved_plan(
        manifest_item("feature"),
        manifest_item(
            "open-bug",
            kind=WorkKind.BUG.value,
            status=ItemStatus.IN_PROGRESS.value,
            pull_request_number=PULL_REQUEST_NUMBER,
        ),
    )
    open_pull_request_on(plan.plan.items[1], draft=True)
    ranked = WorkRanker(policy=ranking_policy()).rank(
        repositories=[repository_work(plan, issues=(unassigned,))]
    )
    assert [entry.title for entry in ranked.tasks] == [
        plan.plan.items[1].title,
        unassigned.title,
        plan.plan.items[0].title,
    ]


# %% waiting work


def test_waiting_work_is_listed_and_never_ranked():
    """
    The issue assigned to someone else waits; the unassigned one is the only task.
    """
    issues = RecordedIssues.read()
    unassigned, assigned = issues.unassigned, issues.assigned_to_another
    ranked = WorkRanker(policy=ranking_policy()).rank(
        repositories=[repository_work(issues=(unassigned, assigned))]
    )
    assert [entry.root_persistent_entity for entry in ranked.tasks] == [
        IssueTask(repository=REPOSITORY, issue=unassigned)
    ]
    assert ranked.waiting == (
        WaitingWork(
            repository=REPOSITORY,
            title=assigned.title,
            page_url=assigned.url,
            reason=WaitingReason.ASSIGNEE,
        ),
    )


# %% the day's queue


def test_the_days_queue_takes_as_many_tasks_of_a_source_as_it_has_slots():
    """
    The policy gives the startable items one slot, which the first ranked takes.
    """
    plan = resolved_plan(manifest_item("first"), manifest_item("second"))
    ranked = ranker().rank(repositories=[repository_work(plan)])
    assert ranked.diverse_day.tasks == [ranked.tasks[0]]


def test_the_days_queue_lists_tasks_in_the_order_of_the_policys_slots():
    """
    The policy lists the pull request stages' slots before the startable items', though
    the bug to start ranks first.
    """
    plan = resolved_plan(
        manifest_item("new-bug", kind=WorkKind.BUG.value),
        manifest_item(
            "open-feature",
            status=ItemStatus.IN_PROGRESS.value,
            pull_request_number=PULL_REQUEST_NUMBER,
        ),
    )
    open_pull_request_on(plan.plan.items[1], draft=True)
    ranked = ranker().rank(repositories=[repository_work(plan)])
    assert [entry.item.identifier for entry in ranked.tasks] == [
        "new-bug",
        "open-feature",
    ]
    assert ranked.diverse_day.tasks == [ranked.tasks[1], ranked.tasks[0]]


def test_the_days_queue_passes_over_a_task_that_would_exceed_the_point_budget():
    """
    The budget is 5 points and the first large bug takes 4, so the second is passed over
    for the small feature ranked after it.
    """
    policy = ranking_policy()
    plan = resolved_plan(
        *(
            manifest_item(
                identifier,
                kind=kind.value,
                status=ItemStatus.IN_PROGRESS.value,
                pull_request_number=PULL_REQUEST_NUMBER,
                size=size,
            )
            for identifier, kind, size in (
                ("large-bug", WorkKind.BUG, "L"),
                ("also-large-bug", WorkKind.BUG, "L"),
                ("small-feature", WorkKind.FEATURE, "S"),
            )
        )
    )
    for item in plan.plan.items:
        open_pull_request_on(item, draft=True)
    queue = ranker().rank(repositories=[repository_work(plan)]).diverse_day
    assert [entry.item.identifier for entry in queue.tasks] == [
        "large-bug",
        "small-feature",
    ]
    assert queue.day_points == (
        policy.size_bucket_named(bucket_name="L").points
        + policy.size_bucket_named(bucket_name="S").points
    )


def test_the_days_queue_holds_a_stacked_pull_request_until_the_one_under_it_fits():
    """
    The unrelated bug leaves no room for the large pull request under the stacked one,
    so the stacked one stays out though it would fit.
    """
    plan = plan_with_a_stacked_bug(
        manifest_item(
            "unrelated-bug",
            kind=WorkKind.BUG.value,
            status=ItemStatus.IN_PROGRESS.value,
            pull_request_number=OtherPullRequest.UNRELATED.value,
            size="M",
        ),
        manifest_item("waiting", depends_on=["unrelated-bug"]),
        base_size="L",
        check_state=CombinedCheckState.FAILURE,
    )
    open_pull_request_on(plan.plan.items[2], draft=True)
    queue = ranker().rank(repositories=[repository_work(plan)]).diverse_day
    assert identifiers_in(queue) == ["unrelated-bug"]


def test_a_day_that_leaves_out_the_pull_request_under_a_stacked_one_holds_neither():
    """
    A day of bugs does not admit the feature under the stacked bug, so the bug cannot be
    taken before it.
    """
    plan = plan_with_a_stacked_bug(check_state=CombinedCheckState.FAILURE)
    ranked = ranker().rank(repositories=[repository_work(plan)])
    queue = day_queue_of(ranked, DayOfOneKind(kind=WorkKind.BUG))
    assert identifiers_in(queue) == []


def test_the_days_queue_names_the_slots_no_task_source_fills():
    """
    The policy gives ``reading`` a slot, which the ranking has no source for.
    """
    work = repository_work(resolved_plan(manifest_item("a")))
    ranked = WorkRanker(policy=ranking_policy()).rank(repositories=[work])
    assert ranked.diverse_day.slots_without_source == ("reading",)


def large_bug_and_small_feature(budget_fits_large: bool):
    """
    :param budget_fits_large: Whether the day's budget holds the large bug.
    :return: A ranker and the work of a plan with a large bug's and a small feature's
        open draft pull requests.
    """
    policy = ranking_policy()
    large = policy.size_bucket_named(bucket_name="L")
    budget = large.points if budget_fits_large else large.points - 1
    policy = dataclasses.replace(
        policy,
        daily_queue=dataclasses.replace(
            policy.daily_queue, maximum_point_budget_for_the_day=budget
        ),
    )
    plan = resolved_plan(
        *(
            manifest_item(
                identifier,
                kind=kind.value,
                status=ItemStatus.IN_PROGRESS.value,
                pull_request_number=PULL_REQUEST_NUMBER,
                size=size,
            )
            for identifier, kind, size in (
                ("large-bug", WorkKind.BUG, "L"),
                ("small-feature", WorkKind.FEATURE, "S"),
            )
        ),
        focus=list(policy.focus_area_names),
    )
    for item in plan.plan.items:
        open_pull_request_on(item, draft=True)
    return WorkRanker(
        policy=policy, sources=(PullRequestStageSource(),)
    ), repository_work(plan)


def test_a_task_above_the_whole_budget_takes_the_day_by_itself():
    """
    The large bug ranks first and counts one point more than the day's budget.
    """
    ranker_over_budget, work = large_bug_and_small_feature(budget_fits_large=False)
    queue = ranker_over_budget.rank(repositories=[work]).diverse_day
    assert [entry.item.identifier for entry in queue.tasks] == ["large-bug"]


def test_a_task_above_the_whole_budget_is_a_finding():
    """
    The finding names the task's points and the budget they exceed.
    """
    ranker_over_budget, work = large_bug_and_small_feature(budget_fits_large=False)
    large_bug = ranker_over_budget.rank(repositories=[work]).tasks[0]
    budget = ranker_over_budget.policy.daily_queue.maximum_point_budget_for_the_day
    assert large_bug.findings == (
        TaskExceedsPointBudgetOfTheDay(
            points=large_bug.points, maximum_point_budget_for_the_day=budget
        ),
    )


def test_a_task_the_budget_holds_is_no_finding():
    """
    The large bug counts exactly the day's budget.
    """
    ranker_within_budget, work = large_bug_and_small_feature(budget_fits_large=True)
    assert ranker_within_budget.rank(repositories=[work]).tasks[0].findings == ()


def test_a_ranked_startable_item_holds_the_policys_judgement():
    """
    The ranked task is a role of the task as the policy judges it, with its size bucket
    and findings.
    """
    policy = ranking_policy()
    plan = resolved_plan(
        manifest_item("a", size="S"), focus=list(policy.focus_area_names)
    )
    (ranked,) = ranker().rank(repositories=[repository_work(plan)]).tasks
    assert ranked.root_persistent_entity == StartableItemTask(
        repository=REPOSITORY, plan=plan.plan, item=plan.plan.items[0]
    )
    assert ranked.size_bucket == policy.size_bucket_named(bucket_name="S")
    assert ranked.findings == ()


# %% the day's choices


def focus_balance_policy() -> PriorityPolicy:
    """
    :return: The dataset's policy of three focus areas, one taking half of each week.
    """
    return PriorityPolicy.from_yaml(
        text=TextFile(path=PriorityPolicyFile.FOCUS_BALANCE.value).read()
    )


def work_of_three_focus_areas(policy: PriorityPolicy) -> RepositoryWork:
    """
    :param policy: The policy declaring the three areas, phd first.
    :return: Four small bugs serving phd, which rank first, then two small features each
        serving tooling and startup.
    """
    phd, tooling, startup = (area.name for area in policy.focus_areas)
    return repository_work(
        *(
            resolved_plan(
                *(
                    manifest_item(f"{area}-{number}", kind=kind.value, size="S")
                    for number in range(1, count + 1)
                ),
                id=f"{area}-plan",
                focus=[area],
            )
            for area, kind, count in (
                (phd, WorkKind.BUG, 4),
                (tooling, WorkKind.FEATURE, 2),
                (startup, WorkKind.FEATURE, 2),
            )
        )
    )


def ranked_over_three_focus_areas() -> tuple[PriorityPolicy, RankedWork]:
    """
    :return: The focus balance policy and the ranking of the work of its three areas.
    """
    policy = focus_balance_policy()
    ranker_of_new_items = WorkRanker(policy=policy, sources=(StartableItemSource(),))
    return policy, ranker_of_new_items.rank(
        repositories=[work_of_three_focus_areas(policy)]
    )


def identifiers_in(queue: QueueOfTheDay) -> list[str]:
    """
    :param queue: One day's queue.
    :return: Its tasks' item ids, in the queue's order.
    """
    return [entry.item.identifier for entry in queue.tasks]


def day_queue_of(ranked: RankedWork, choice) -> QueueOfTheDay:
    """
    :param ranked: A ranking.
    :param choice: One of the days it offers.
    :return: That day's queue.
    """
    [queue] = [queue for queue in ranked.day_queues if queue.choice == choice]
    return queue


def test_the_day_is_offered_diverse_then_by_each_focus_area_then_by_each_kind():
    """
    The day is offered diverse then by each focus area then by each kind.
    """
    policy, ranked = ranked_over_three_focus_areas()
    assert [queue.choice for queue in ranked.day_queues] == [
        DiverseDay(weekly_targets=policy.weekly_targets),
        *(DayOfOneFocusArea(focus_area_name=area.name) for area in policy.focus_areas),
        *(DayOfOneKind(kind=kind) for kind in policy.kind_order),
    ]


def test_the_diverse_day_is_the_queue_the_diverse_choice_fills():
    """
    The diverse day is found by what it picks its tasks by, wherever it is listed.
    """
    policy, ranked = ranked_over_three_focus_areas()
    assert ranked.diverse_day == day_queue_of(
        ranked, DiverseDay(weekly_targets=policy.weekly_targets)
    )


def test_a_diverse_day_alternates_focus_areas_toward_their_weekly_shares():
    """
    Phd's four bugs rank first, but phd takes half of the week and the other two areas
    share the rest, so the day's four tasks are two of phd's and one of each other's.
    """
    policy, ranked = ranked_over_three_focus_areas()
    assert identifiers_in(ranked.diverse_day) == [
        "phd-1",
        "tooling-1",
        "startup-1",
        "phd-2",
    ]


def test_a_diverse_day_over_tasks_serving_no_area_keeps_the_ranking_order():
    """
    Tasks that all serve no area are one area, taken first ranked first.
    """
    plan = resolved_plan(*(manifest_item(name) for name in ("a", "b", "c")))
    ranked = WorkRanker(
        policy=focus_balance_policy(), sources=(StartableItemSource(),)
    ).rank(repositories=[repository_work(plan)])
    assert ranked.diverse_day.tasks == list(ranked.tasks)


def test_a_day_of_one_focus_area_holds_only_the_tasks_serving_it():
    """
    A day of one focus area holds only the tasks serving it.
    """
    policy, ranked = ranked_over_three_focus_areas()
    tooling = policy.focus_areas[1].name
    assert identifiers_in(
        day_queue_of(ranked, DayOfOneFocusArea(focus_area_name=tooling))
    ) == [
        "tooling-1",
        "tooling-2",
    ]


def test_a_day_of_one_kind_holds_only_the_tasks_of_that_kind():
    """
    A day of one kind holds only the tasks of that kind.
    """
    policy, ranked = ranked_over_three_focus_areas()
    assert identifiers_in(
        day_queue_of(ranked, DayOfOneKind(kind=WorkKind.FEATURE))
    ) == [
        "tooling-1",
        "tooling-2",
        "startup-1",
        "startup-2",
    ]
