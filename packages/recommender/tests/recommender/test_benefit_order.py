"""
Tests for basstler.recommender.benefit_order: what each feature adds, how the order
explains itself, and the weights file.
"""

from __future__ import annotations

from datetime import date, timedelta

import pydantic
import pytest

from basstler.github.issue import AuthoredIssue
from basstler.plan.dependencies import PlanReference
from basstler.plan.model import ItemStatus
from basstler.plan.work_classification import WorkKind
from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.benefit_order import (
    BenefitOrder,
    BenefitWeights,
    EqualWeightsOrder,
    WorkFeature,
)
from basstler.recommender.effort_estimate import EffortEstimates, UsualEffort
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
from basstler.recommender.wording import CountedNoun

from basstler_testing.constants.paths import DailyListDataset
from basstler_testing.manifest_builders import PLAN_UNDER_TEST_ID, manifest_item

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


def amount_of(feature: Beneficiary | WorkFeature, *, task: AssessedTask) -> float:
    """
    :param feature: What may move a task.
    :param task: A task.
    :return: What the feature adds to it, 0 when it does not move it.
    """
    return sum(
        contribution.amount
        for contribution in ORDER.explain(task=task)
        if contribution.feature is feature
    )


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

    assert amount_of(Beneficiary.RESEARCH, task=task) == pytest.approx(
        WEIGHTS.feature_weights[Beneficiary.RESEARCH]
        * WEIGHTS.benefit_values[BenefitSize.LOT]
        * WEIGHTS.basis_trust[basis]
    )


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
    [contribution] = [
        contribution
        for contribution in ORDER.explain(task=task)
        if contribution.feature is Beneficiary.RESEARCH
    ]

    assert contribution.evidence_url == SLOW_BUILD.occurrences[2].evidence_url


@pytest.mark.parametrize(
    ("sizes", "middle_size"),
    [
        (("S", "S", "L"), "S"),
        (("S", "M", "L", "L"), "L"),
        ((), "M"),
    ],
    ids=("an odd number", "an even number", "nothing sized"),
)
def test_work_nothing_sizes_counts_as_the_middle_of_the_sized_work(
    sizes: tuple[str, ...], middle_size: str
):
    """
    The larger of two middle sizes, and the policy's own middle one when nothing is
    sized: unknown effort is never a head start.
    """
    unsized, *_ = assessed(
        manifest_item("unsized"),
        *(
            manifest_item(f"sized-{number}", size=size)
            for number, size in enumerate(sizes)
        ),
    )
    policy = daily_list_policy()
    middle = policy.size_bucket_named(bucket_name=middle_size)

    assert unsized.ledger_points == middle.points
    assert unsized.unknown_size_text == (
        f"size not known, counted as {CountedNoun(count=middle.points, singular='point').text}"
    )
    assert amount_of(WorkFeature.EFFORT, task=unsized) == pytest.approx(
        WEIGHTS.feature_weights[WorkFeature.EFFORT]
        * middle.points
        / policy.size_buckets[-1].points
    )


def test_work_nothing_sizes_counts_what_finished_work_usually_took():
    """
    Its points come from finished work, its place in the order from the sized work.
    """
    usual_effort = UsualEffort(
        finished_count=20, points_low=4, points=4, points_high=8, mean_points=5
    )
    unsized, *_ = assessed(
        manifest_item("unsized"),
        manifest_item("small", size="S"),
        effort=EffortEstimates(usual_effort=usual_effort),
    )
    without_estimate, *_ = assessed(
        manifest_item("unsized"), manifest_item("small", size="S")
    )

    assert unsized.ledger_points == 4
    assert unsized.unknown_size_text == "size not known, usually 4 to 8 points"
    assert amount_of(WorkFeature.EFFORT, task=unsized) == amount_of(
        WorkFeature.EFFORT, task=without_estimate
    )


def test_a_corrected_size_counts_as_a_known_one():
    """
    An L corrected to an S.
    """
    corrections = Corrections(
        corrections=(Correction(work=item_reference("a"), size_bucket_name="S"),)
    )
    [task] = assessed(manifest_item("a", size="L"), corrections=corrections)

    assert task.is_effort_known
    assert task.unknown_size_text is None
    assert task.ledger_points == daily_list_policy().size_buckets[0].points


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

    assert amount_of(WorkFeature.NEAR_DEADLINE, task=task) == pytest.approx(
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
    assert [amount_of(WorkFeature.PREFERENCE, task=task) for task in tasks] == [
        moved,
        moved,
        0,
    ]


def test_two_preferences_for_the_same_work_count_once():
    """
    Its area is wanted more of, and so is its plan.
    """
    by_area, by_plan = (
        Preference(
            text="For now",
            direction=PreferenceDirection.MORE,
            last_day=DAY,
            **matching,
        )
        for matching in (
            {"focus_area_names": ("thesis",)},
            {
                "plans": (
                    PlanReference(
                        plan_id=PLAN_UNDER_TEST_ID, notes_repository=REPOSITORY
                    ),
                )
            },
        )
    )
    [task] = assessed(
        manifest_item("a", focus="thesis"),
        preferences=Preferences(preferences=(by_area, by_plan)),
    )

    assert task.matching_preferences == (by_area, by_plan)
    assert (
        amount_of(WorkFeature.PREFERENCE, task=task)
        == WEIGHTS.feature_weights[WorkFeature.PREFERENCE]
    )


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

    assert [amount_of(WorkFeature.STARTED, task=task) for task in (started, new)] == [
        WEIGHTS.feature_weights[WorkFeature.STARTED],
        0,
    ]


def test_a_judgement_of_no_help_is_told_though_it_adds_nothing():
    """
    So a known lack of benefit is told apart from an unknown one.
    """
    benefits = BenefitJudgements(
        judgements=(benefit("a", beneficiary=Beneficiary.PHD, size=BenefitSize.NONE),)
    )
    [task] = assessed(manifest_item("a"), benefits=benefits)

    assert [
        contribution.amount
        for contribution in ORDER.explain(task=task)
        if contribution.feature is Beneficiary.PHD
    ] == [0]


@pytest.mark.parametrize("written_name", ["a", "A"])
def test_an_input_is_about_its_work_whichever_letter_case_names_it(written_name: str):
    """
    The judgement and the correction of the item both count.
    """
    judgement = benefit(written_name)
    correction = Correction(work=item_reference(written_name), focus_area_name="thesis")
    [task] = assessed(
        manifest_item("a"),
        benefits=BenefitJudgements(judgements=(judgement,)),
        corrections=Corrections(corrections=(correction,)),
    )

    assert (task.benefits, task.correction) == ((judgement,), correction)


# %% the order


def test_by_default_effort_and_being_started_only_part_near_equal_work():
    """
    Even together they weigh less than the smallest benefit by opinion.
    """
    smallest_benefit = (
        WEIGHTS.benefit_values[BenefitSize.LITTLE]
        * WEIGHTS.basis_trust[EvidenceBasis.OPINION]
    )

    assert (
        WEIGHTS.feature_weights[WorkFeature.STARTED]
        - WEIGHTS.feature_weights[WorkFeature.EFFORT]
        < smallest_benefit
    )
    assert WEIGHTS.feature_weights == {
        **dict.fromkeys(Beneficiary, 1),
        WorkFeature.NEAR_DEADLINE: 1,
        WorkFeature.PREFERENCE: 1,
        WorkFeature.STARTED: 0.02,
        WorkFeature.EFFORT: -0.02,
        WorkFeature.BLOCKED_DAYS: 0,
    }
    assert WEIGHTS.basis_trust == {
        EvidenceBasis.MEASURED: 1,
        EvidenceBasis.REPEATED: 0.9,
        EvidenceBasis.ONCE: 0.8,
        EvidenceBasis.OPINION: 0.7,
    }


def test_the_equal_weights_are_equal_in_agreed_directions():
    """
    Everything counts one for the work, effort one against it and blocked days nothing.
    """
    weights = EqualWeightsOrder(day=DAY).weights

    assert weights.feature_weights == {
        **dict.fromkeys((*Beneficiary, *WorkFeature), 1),
        WorkFeature.EFFORT: -1,
        WorkFeature.BLOCKED_DAYS: 0,
    }
    assert weights.basis_trust == {
        EvidenceBasis.MEASURED: 1,
        EvidenceBasis.REPEATED: 0.8,
        EvidenceBasis.ONCE: 0.5,
        EvidenceBasis.OPINION: 0.2,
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
    A large benefit, then a small one by opinion, then the effort against it.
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
        (Beneficiary.TOOLS, EvidenceBasis.OPINION),
        (WorkFeature.EFFORT, None),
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
