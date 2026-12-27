"""
Tests for what the owner says of a whole plan, which holds for each of its items that
has nothing of its own.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from basstler.plan.dependencies import PlanReference
from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.benefit_order import BenefitOrder
from basstler.recommender.day_plan import DayPlanner
from basstler.recommender.exceptions import ReferencesNotReady
from basstler.recommender.finish_pace import FinishedWork
from basstler.recommender.observations import (
    ObservationCertainty,
    Observations,
    ObservedEnd,
    ObservedWork,
)
from basstler.recommender.page_answers import NotNeededAnswer, PageAnswers
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitJudgement,
    BenefitJudgements,
    BenefitSize,
    Correction,
    Corrections,
    SetAsideReason,
    SettingAside,
)
from basstler_testing.manifest_builders import PLAN_UNDER_TEST_ID, manifest_item

from .ranked_work_builders import (
    REPOSITORY,
    benefit,
    daily_list_policy,
    item_reference,
    open_tasks,
)

MONDAY = date(2030, 1, 21)
"""
The day of the list.
"""

PLAN = PlanReference(plan_id=PLAN_UNDER_TEST_ID, notes_repository=REPOSITORY)
"""
The plan whose items are open.
"""

OTHER_PLAN = PlanReference(plan_id="garden", notes_repository=REPOSITORY)
"""
A plan without an open item.
"""


def plan_benefit(
    *, size: BenefitSize, beneficiary: Beneficiary = Beneficiary.RESEARCH
) -> BenefitJudgement:
    """
    :param size: How much the plan helps.
    :param beneficiary: Whom it helps.
    :return: The judgement of the whole plan.
    """
    return replace(
        benefit("oven", size=size, beneficiary=beneficiary),
        work=PLAN,
        reason="The bakery opens earlier",
    )


def assessed(
    *, knowledge: OwnerKnowledge, focus: str | None = "teaching"
) -> AssessedTask:
    """
    :param knowledge: What the owner said.
    :param focus: The area the manifest gives the item, ``None`` without one.
    :return: The plan's one open item.
    """
    (task,) = knowledge.assess(
        tasks=open_tasks(manifest_item("oven", title="oven", focus=focus, size="S")),
        policy=daily_list_policy(),
        day=MONDAY,
    )
    return task


# %% the text form


@pytest.mark.parametrize(
    "inputs",
    [
        BenefitJudgements(judgements=(plan_benefit(size=BenefitSize.LOT),)),
        Corrections(corrections=(Correction(work=PLAN, focus_area_name="thesis"),)),
    ],
    ids=lambda inputs: inputs.file_name,
)
def test_a_whole_plan_is_named_like_a_dependency_on_it(
    inputs: BenefitJudgements | Corrections, tmp_path: Path
):
    """
    The name reads back as the plan.
    """
    [[entry]] = inputs.to_json().values()

    assert entry["work"] == f"{REPOSITORY.full_name}:{PLAN_UNDER_TEST_ID}"
    assert TypeAdapter(type(inputs)).validate_python(inputs.to_json()) == inputs


# %% the judgement


def test_an_item_nobody_judged_takes_the_judgement_of_its_plan():
    """
    It is useful for it, and nobody is asked about it.
    """
    judgement = plan_benefit(size=BenefitSize.LOT)
    knowledge = OwnerKnowledge(benefits=BenefitJudgements(judgements=(judgement,)))

    task = assessed(knowledge=knowledge)

    assert task.benefits == (judgement,)
    assert task.is_judged_by_plan
    order = BenefitOrder(day=MONDAY)
    day_plan = DayPlanner(
        policy=daily_list_policy(),
        knowledge=knowledge,
        benefit_order=order,
        orders=(order,),
    ).plan(tasks=(task.associated_object.associated_object,))
    assert [(entry.task.title, entry.question) for entry in day_plan.entries] == [
        ("oven", None)
    ]


def test_an_items_own_judgement_wins_as_a_whole():
    """
    The plan's judgement of another beneficiary does not fill it up.
    """
    own = benefit("oven", size=BenefitSize.LITTLE, beneficiary=Beneficiary.TOOLS)
    judgements = (plan_benefit(size=BenefitSize.LOT), own)

    task = assessed(
        knowledge=OwnerKnowledge(benefits=BenefitJudgements(judgements=judgements))
    )

    assert task.benefits == (own,)
    assert not task.is_judged_by_plan


def test_an_item_the_owner_does_without_helps_little_whatever_its_plan_helps():
    """
    What they said of the item counts against the plan's judgement too.
    """
    answer = NotNeededAnswer(
        work=item_reference("oven"), words="The old one bakes", day=MONDAY
    )

    task = assessed(
        knowledge=OwnerKnowledge(
            benefits=BenefitJudgements(
                judgements=(plan_benefit(size=BenefitSize.LOT),)
            ),
            page_answers=PageAnswers(not_needed=(answer,)),
        )
    )

    assert [judgement.size for judgement in task.benefits] == [BenefitSize.LITTLE]


# %% the area


@pytest.mark.parametrize(
    ("item_area", "planned_area", "counted_area"),
    [
        ("household", "teaching", "household"),
        (None, "teaching", "teaching"),
        (None, None, "thesis"),
    ],
)
def test_the_area_said_of_a_plan_holds_where_nothing_else_gives_one(
    item_area: str | None, planned_area: str | None, counted_area: str
):
    """
    The owner says that the plan is for the thesis.
    """
    corrections = Corrections(
        corrections=(
            Correction(work=item_reference("oven"), focus_area_name=item_area),
            Correction(work=PLAN, focus_area_name="thesis"),
        )
    )

    task = assessed(
        knowledge=OwnerKnowledge(corrections=corrections), focus=planned_area
    )

    assert task.focus_area_name == counted_area


def test_finished_work_counts_for_the_area_said_of_its_plan():
    """
    So the weeks before count it as the weeks after it.
    """
    without_area = ObservedWork(
        work=item_reference("oven"),
        end=ObservedEnd(
            state=SetAsideReason.FINISHED,
            certainty=ObservationCertainty.CERTAIN,
            proof_text="It landed.",
            seen_at=MONDAY,
        ),
    )
    policy = daily_list_policy()

    finished = FinishedWork.from_knowledge(
        knowledge=OwnerKnowledge(
            corrections=Corrections(
                corrections=(Correction(work=PLAN, focus_area_name="thesis"),)
            ),
            observations=Observations(
                made_at=datetime(2030, 1, 21, 8, tzinfo=UTC), works=(without_area,)
            ),
        ),
        policy=policy,
        assumed_size_bucket=policy.size_buckets[0],
        day=MONDAY,
    )

    assert [piece.area_names for piece in finished.pieces] == [("thesis",)]


def test_only_the_area_said_of_a_plan_counts():
    """
    Nothing else can be said of many items at once.
    """
    correction = Correction(
        work=PLAN,
        deadline=MONDAY,
        plain_title="The bakery",
        set_aside=SettingAside(
            reason=SetAsideReason.NOT_MINE, explanation="Somebody else bakes."
        ),
    )

    task = assessed(
        knowledge=OwnerKnowledge(corrections=Corrections(corrections=(correction,)))
    )

    assert task.correction == Correction(work=item_reference("oven"))
    assert task.own_deadline is None
    assert task.plain_title == "oven"


# %% what is about no open work


def test_a_plan_is_named_in_vain_only_without_an_open_item():
    """
    The deadline said of a whole plan is of no work, so it is no dated work either.
    """
    judgements, corrections = (
        BenefitJudgements(
            judgements=tuple(
                replace(plan_benefit(size=BenefitSize.LOT), work=plan)
                for plan in (PLAN, OTHER_PLAN)
            )
        ),
        Corrections(
            corrections=tuple(
                Correction(work=plan, focus_area_name="thesis", deadline=MONDAY)
                for plan in (PLAN, OTHER_PLAN)
            )
        ),
    )

    findings = OwnerKnowledge(
        benefits=judgements, corrections=corrections
    ).findings_about_work_not_ready(
        tasks=open_tasks(manifest_item("oven")), waiting=(), day=MONDAY
    )

    assert findings == tuple(
        ReferencesNotReady(file_name=file_name, names=(OTHER_PLAN.text,))
        for file_name in (judgements.file_name, corrections.file_name)
    )
