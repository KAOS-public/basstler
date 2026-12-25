"""
Tests for basstler.recommender.phd_problem: which work counts for the PhD once it is
known what serves the problem it solves.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from basstler.recommender.area_scope import RESEARCH_AREA_NAME, AreaScope
from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.extra_work import ExtraWorks
from basstler.recommender.owner_settings import (
    OwnerSettings,
    PhdScope,
    PhdScopeSetting,
)
from basstler.recommender.phd_problem import ServedParts
from basstler.recommender.phd_work import ServesQuestion, WrittenDownForPhd
from basstler.recommender.priority_policy import FocusArea, PriorityPolicy
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DailyListDataset, PriorityPolicyFile

MONDAY = date(2030, 1, 21)
"""
The day the work is assessed on.
"""

SERVED = ServedParts.read_from(folder=DailyListDataset.SERVING_INPUTS.value)
"""
The dataset's one piece of work that serves the thesis.
"""

[SERVED_WORK_NAME] = [served.work_name for served in SERVED.works]
"""
The name of that work, which the owner judged to be for their tools.
"""

POLICY = PriorityPolicy.from_yaml(
    text=TextFile(path=PriorityPolicyFile.MORNING.value).read()
)
"""
The policy whose thesis is the PhD.
"""


def scope(
    *, phd_scope: PhdScope = PhdScope.NEEDED, policy: PriorityPolicy = POLICY
) -> AreaScope:
    """
    :param phd_scope: What counts towards the PhD.
    :param policy: The policy.
    :return: The rule with the dataset's served work.
    """
    return AreaScope(
        policy=policy,
        settings=OwnerSettings(settings=(PhdScopeSetting(value=phd_scope),)),
        phd_reasons_by_work_name={
            served.work_name: (ServesQuestion(served=served),)
            for served in SERVED.works
        },
    )


@pytest.mark.parametrize(
    ("chosen", "work_name", "judged_area_name", "label", "counted"),
    [
        (scope(), SERVED_WORK_NAME, "tooling", None, ("thesis",)),
        (scope(), SERVED_WORK_NAME, None, None, ("thesis",)),
        (scope(), "owner/repo:toolbox/other", "tooling", None, ("tooling",)),
        (scope(), "owner/repo:thesis/other", "thesis", "startup", ("startup",)),
        (scope(), "owner/repo:thesis/other", "thesis", "thesis", ()),
        (
            scope(phd_scope=PhdScope.ALL),
            "owner/repo:thesis/other",
            "tooling",
            "thesis",
            ("thesis",),
        ),
        (
            scope(phd_scope=PhdScope.WRITING),
            SERVED_WORK_NAME,
            "tooling",
            None,
            ("thesis",),
        ),
    ],
)
def test_the_named_work_and_no_other_counts_for_the_phd(
    chosen: AreaScope,
    work_name: str,
    judged_area_name: str | None,
    label: str | None,
    counted: tuple[str, ...],
):
    """
    Work judged to be for the PhD that serves nothing falls back to its plan's label; a
    scope counting every label asks nobody.
    """
    assert (
        chosen.areas_counted(
            judged_area_name=judged_area_name, label=label, work_name=work_name
        )
        == counted
    )


def test_work_the_phd_does_not_need_is_research_where_the_policy_knows_it():
    """
    Rather than work of no area.
    """
    policy = replace(
        POLICY,
        focus_areas=(*POLICY.focus_areas, FocusArea(name=RESEARCH_AREA_NAME)),
    )

    assert scope(policy=policy).areas_counted(
        judged_area_name="thesis", label=None, work_name="owner/repo:thesis/other"
    ) == (RESEARCH_AREA_NAME,)


def test_a_task_says_why_it_counts_for_the_phd():
    """
    Its area is then as good as judged; extra work of the thesis counts by itself.
    """
    works = ExtraWorks.read_from(folder=DailyListDataset.MORNING_INPUTS.value)
    decision, reading, _ = works.works
    [served] = SERVED.works
    served_reading = replace(served, work=reading.reference)
    knowledge = OwnerKnowledge(
        extra_work=works, served_parts=ServedParts(works=(served_reading,))
    )

    assessed = {
        task.work_reference: task
        for task in knowledge.assess(tasks=works.tasks, policy=POLICY, day=MONDAY)
    }

    assert assessed[reading.reference].phd_reasons == (
        ServesQuestion(served=served_reading),
        WrittenDownForPhd(extra=reading),
    )
    assert assessed[reading.reference].focus_area_name == "thesis"
    assert assessed[reading.reference].is_area_judged
    assert assessed[decision.reference].phd_reasons == (
        WrittenDownForPhd(extra=decision),
    )
    assert assessed[decision.reference].focus_area_name == "thesis"
