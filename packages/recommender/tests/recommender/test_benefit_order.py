"""
Tests for basstler.recommender.benefit_order: what each feature adds, how the order
explains itself, and the weights file.
"""

from __future__ import annotations

from datetime import date, timedelta

import pydantic
import pytest

from basstler.github.issue import AuthoredIssue
from basstler.plan.model import ItemStatus
from basstler.plan.work_classification import WorkKind
from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.benefit_order import (
    BenefitOrder,
    BenefitWeights,
    EqualWeightsOrder,
    WorkFeature,
)
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitJudgements,
    BenefitSize,
    Correction,
    Corrections,
    DescribedIssue,
    DescribedIssues,
    EvidenceBasis,
    Preference,
    PreferenceDirection,
    Preferences,
    Problems,
)

from basstler_testing.constants.paths import DailyListDataset
from basstler_testing.manifest_builders import manifest_item

from .ranked_work_builders import (
    PULL_REQUEST_NUMBER,
    REPOSITORY,
    RecordedIssues,
    benefit,
    daily_list_policy,
    item_reference,
    open_tasks,
)

DAY = date(2030, 1, 21)
"""
The day the work is ordered on.
"""

WEIGHTS = BenefitWeights()
"""
The default weights.
"""

ORDER = BenefitOrder(day=DAY)
"""
The order under test, by the default weights.
"""

SLOW_BUILD = Problems.read_from(folder=DailyListDataset.PRIVATE_FOLDER.value).problems[
    0
]
"""
A problem that really blocked its owner on two days, once twice, and on a third only in
a simulation.
"""


def assessed(*items: dict, **inputs) -> tuple[AssessedTask, ...]:
    """
    :param items: A plan's items, as a manifest writes them.
    :param inputs: The private inputs known, as :class:`OwnerKnowledge` holds them.
    :return: The items' tasks.
    """
    return OwnerKnowledge(**inputs).assess(
        tasks=open_tasks(*items), policy=daily_list_policy(), day=DAY
    )


def amounts(task: AssessedTask) -> dict[Beneficiary | WorkFeature, float]:
    """
    :param task: A task.
    :return: What each feature moving it adds.
    """
    return {
        contribution.feature: pytest.approx(contribution.amount)
        for contribution in ORDER.explain(task=task)
    }


# %% features


@pytest.mark.parametrize("basis", EvidenceBasis)
def test_a_benefit_counts_by_what_its_judgement_rests_on(basis: EvidenceBasis):
    """
    The same benefit adds the part of itself its basis is trusted for.
    """
    benefits = BenefitJudgements(
        judgements=(benefit("a", size=BenefitSize.LOT, basis=basis),)
    )
    [task] = assessed(manifest_item("a"), benefits=benefits)

    assert amounts(task) == {
        Beneficiary.RESEARCH: (
            WEIGHTS.feature_weights[Beneficiary.RESEARCH]
            * WEIGHTS.benefit_values[BenefitSize.LOT]
            * WEIGHTS.basis_trust[basis]
        )
    }


def test_a_beneficiary_nobody_judged_is_carried_as_unknown():
    """
    A known lack of benefit is not the same as an unknown one.
    """
    benefits = BenefitJudgements(
        judgements=(
            benefit("a", beneficiary=Beneficiary.PHD, size=BenefitSize.NONE),
            benefit("a", beneficiary=Beneficiary.TOOLS, size=BenefitSize.LITTLE),
        )
    )
    [task] = assessed(manifest_item("a"), benefits=benefits)

    assert task.sizes_by_beneficiary == {
        Beneficiary.DAILY_WORK: None,
        Beneficiary.PHD: BenefitSize.NONE,
        Beneficiary.RESEARCH: None,
        Beneficiary.TOOLS: BenefitSize.LITTLE,
    }


@pytest.mark.parametrize(("weight", "added"), [(None, []), (1, [0.4])])
def test_only_the_days_a_problem_really_blocked_the_owner_count(
    weight: float | None, added: list[float]
):
    """
    Two of the five days counted at most: two occurrences on one day count once, a
    simulated one not at all.

    By default blocked days count nothing.
    """
    order = BenefitOrder(
        day=DAY,
        weights=BenefitWeights(
            feature_weights={} if weight is None else {WorkFeature.BLOCKED_DAYS: weight}
        ),
    )
    benefits = BenefitJudgements(
        judgements=(benefit("a", solved_problem_ids=(SLOW_BUILD.identifier,)),)
    )
    [task] = assessed(
        manifest_item("a"), benefits=benefits, problems=Problems(problems=(SLOW_BUILD,))
    )

    assert [
        contribution.amount
        for contribution in order.explain(task=task)
        if contribution.feature is WorkFeature.BLOCKED_DAYS
    ] == added


def test_a_benefit_links_the_latest_record_of_the_problems_it_solves():
    """
    A simulated occurrence is no record, and an unlinked one links nothing.
    """
    benefits = BenefitJudgements(
        judgements=(benefit("a", solved_problem_ids=(SLOW_BUILD.identifier,)),)
    )
    [task] = assessed(
        manifest_item("a"), benefits=benefits, problems=Problems(problems=(SLOW_BUILD,))
    )
    [contribution] = ORDER.explain(task=task)

    assert contribution.evidence_url == SLOW_BUILD.occurrences[2].evidence_url


def test_known_effort_counts_against_work_and_unknown_effort_does_not():
    """
    An M takes half of what the largest bucket does; an unsized item is not moved by a
    guess.
    """
    sized, unsized = assessed(manifest_item("a", size="M"), manifest_item("b"))

    assert (amounts(sized), amounts(unsized)) == (
        {WorkFeature.EFFORT: 0.5 * WEIGHTS.feature_weights[WorkFeature.EFFORT]},
        {},
    )


@pytest.mark.parametrize(
    ("days_left", "nearness"), [(-1, 0), (0, 1), (7, 0.5), (14, 0), (100, 0)]
)
def test_a_deadline_counts_more_the_nearer_it_is(days_left: int, nearness: float):
    """
    From nothing two weeks ahead to the whole weight on the day; a passed one is
    reported instead.
    """
    corrections = Corrections(
        corrections=(
            Correction(
                work=item_reference("a"), deadline=DAY + timedelta(days=days_left)
            ),
        )
    )
    [task] = assessed(manifest_item("a"), corrections=corrections)

    assert ORDER.score_of(task=task) == pytest.approx(
        nearness * WEIGHTS.feature_weights[WorkFeature.NEAR_DEADLINE]
    )


@pytest.mark.parametrize(
    ("direction", "last_day", "sign"),
    [
        (PreferenceDirection.MORE, DAY, 1),
        (PreferenceDirection.LESS, DAY, -1),
        (PreferenceDirection.MORE, DAY - timedelta(days=1), 0),
    ],
)
def test_a_preference_moves_the_work_of_its_area_until_it_ends(
    direction: PreferenceDirection, last_day: date, sign: int
):
    """
    Both items' area is the one preferred, the second's by its correction.
    """
    preference = Preference(
        text="For now",
        direction=direction,
        last_day=last_day,
        focus_area_names=("thesis",),
    )
    corrections = Corrections(
        corrections=(Correction(work=item_reference("b"), focus_area_name="thesis"),)
    )
    tasks = assessed(
        manifest_item("a", focus="thesis"),
        manifest_item("b", focus="tooling"),
        manifest_item("c", focus="tooling"),
        corrections=corrections,
        preferences=Preferences(preferences=(preference,)),
    )

    moved = pytest.approx(sign * WEIGHTS.feature_weights[WorkFeature.PREFERENCE])
    assert [ORDER.score_of(task=task) for task in tasks] == [moved, moved, 0]


def test_started_work_counts_for_being_started():
    """
    The item with an open pull request, not the new one.
    """
    started, new = assessed(
        manifest_item(
            "a",
            status=ItemStatus.IN_PROGRESS.value,
            pull_request_number=PULL_REQUEST_NUMBER,
        ),
        manifest_item("b"),
    )

    assert (amounts(started), amounts(new)) == (
        {WorkFeature.STARTED: WEIGHTS.feature_weights[WorkFeature.STARTED]},
        {},
    )


# %% the order


def test_the_default_weights_are_equal_in_agreed_directions():
    """
    Everything counts one for the work, effort one against it and blocked days nothing.
    """
    assert WEIGHTS.feature_weights == {
        **dict.fromkeys((*Beneficiary, *WorkFeature), 1),
        WorkFeature.EFFORT: -1,
        WorkFeature.BLOCKED_DAYS: 0,
    }


def test_the_equal_weights_order_ignores_the_owners_weights():
    """
    Weights favouring the tools turn the benefit order round and leave the other alone.
    """
    benefits = BenefitJudgements(
        judgements=(
            benefit("thesis", beneficiary=Beneficiary.PHD, size=BenefitSize.LOT),
            benefit("tool", beneficiary=Beneficiary.TOOLS, size=BenefitSize.SOME),
        )
    )
    tasks = assessed(manifest_item("thesis"), manifest_item("tool"), benefits=benefits)
    adjusted = BenefitOrder(
        day=DAY, weights=BenefitWeights(feature_weights={Beneficiary.TOOLS: 3})
    )

    assert [
        [task.item.identifier for task in order.arrange(tasks=tasks)]
        for order in (adjusted, EqualWeightsOrder(day=DAY), ORDER)
    ] == [["tool", "thesis"], ["thesis", "tool"], ["thesis", "tool"]]


def test_how_many_items_wait_decides_only_between_equal_sums():
    """
    Of two equal tasks the one another item waits on goes first; a better task with
    nothing waiting on it goes before both.
    """
    benefits = BenefitJudgements(
        judgements=(
            benefit("alone"),
            benefit("waited-on"),
            benefit("better", size=BenefitSize.LOT),
        )
    )
    tasks = assessed(
        manifest_item("alone"),
        manifest_item("waited-on"),
        manifest_item("better"),
        manifest_item("later", depends_on=["waited-on"]),
        benefits=benefits,
    )

    assert [task.item.identifier for task in ORDER.arrange(tasks=tasks)] == [
        "better",
        "waited-on",
        "alone",
    ]


def test_the_features_that_moved_a_task_are_named_furthest_first():
    """
    A large benefit, then the effort against it, then a small benefit by opinion.
    """
    benefits = BenefitJudgements(
        judgements=(
            benefit(
                "a",
                beneficiary=Beneficiary.TOOLS,
                size=BenefitSize.LITTLE,
                basis=EvidenceBasis.OPINION,
            ),
            benefit("a", beneficiary=Beneficiary.PHD, size=BenefitSize.LOT),
        )
    )
    [task] = assessed(manifest_item("a", size="M"), benefits=benefits)

    assert [
        (contribution.feature, contribution.basis)
        for contribution in ORDER.explain(task=task)
    ] == [
        (Beneficiary.PHD, EvidenceBasis.MEASURED),
        (WorkFeature.EFFORT, None),
        (Beneficiary.TOOLS, EvidenceBasis.OPINION),
    ]


# %% what is known of a task


def described_issue(issue: AuthoredIssue, *labels: str) -> DescribedIssue:
    """
    :param issue: An open issue.
    :param labels: The names of its labels.
    :return: The issue as the private folder describes it.
    """
    return DescribedIssue.from_json(
        data={
            "number": issue.number,
            "html_url": REPOSITORY.issue_url(number=issue.number),
            "title": issue.title,
            "labels": [{"name": label} for label in labels],
        }
    )


@pytest.mark.parametrize(
    ("labels", "kind"), [(("bug",), WorkKind.BUG), (("question",), None), (None, None)]
)
def test_an_issue_is_a_bug_only_when_labelled_as_one(
    labels: tuple[str, ...] | None, kind: WorkKind | None
):
    """
    An issue with another label and one nothing describes are of unknown kind.
    """
    issue = RecordedIssues.read().unassigned
    issues = DescribedIssues(
        issues=() if labels is None else (described_issue(issue, *labels),)
    )
    [task] = OwnerKnowledge(issues=issues).assess(
        tasks=open_tasks(issues=(issue,)),
        policy=daily_list_policy(),
        day=DAY,
    )

    assert task.known_kind is kind


# %% weights


def test_a_weights_file_changes_only_the_weights_it_names():
    """
    The dataset's file names two features; every other weight keeps its default.
    """
    weights = BenefitWeights.read_from(folder=DailyListDataset.PRIVATE_FOLDER.value)

    assert weights.feature_weights == {
        **WEIGHTS.feature_weights,
        Beneficiary.PHD: 1.5,
        WorkFeature.EFFORT: -0.5,
    }
    assert weights.basis_trust == WEIGHTS.basis_trust


def test_a_weight_of_no_feature_is_refused():
    """
    ``blocking_others`` is no feature, so it is refused rather than ignored.
    """
    with pytest.raises(pydantic.ValidationError) as refused:
        BenefitWeights.read_from(folder=DailyListDataset.BROKEN_PRIVATE_FOLDER.value)

    assert refused.value.title == BenefitWeights.file_name
    assert {error["input"] for error in refused.value.errors()} == {"blocking_others"}
