"""
Tests for basstler.recommender.area_scope: which areas work counts for.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from basstler.recommender.area_scope import RESEARCH_AREA_NAME, AreaScope
from basstler.recommender.exceptions import ScopeNotApplied, TooLittleWriting
from basstler.recommender.owner_settings import (
    OwnerSettings,
    PaperExperimentsArea,
    PaperExperimentsSetting,
    PhdScope,
    PhdScopeSetting,
    ToolsScope,
    ToolsScopeSetting,
)
from basstler.recommender.priority_policy import FocusArea, PriorityPolicy
from basstler.recommender.private_inputs import WorkDone
from basstler.recommender.work_task import TaskKind
from basstler.text_file import TextFile

from basstler_testing.constants.paths import PriorityPolicyFile

from .ranked_work_builders import daily_list_policy

MONDAY = date(2030, 1, 21)
"""
The day the work is done on.
"""


def scope(
    *,
    tools_scope: ToolsScope = ToolsScope.ALL_TOOLS,
    phd_scope: PhdScope = PhdScope.NEEDED,
) -> AreaScope:
    """
    :param tools_scope: What counts towards the tooling area.
    :param phd_scope: What counts towards the thesis area.
    :return: The rule under a policy with both and a startup area.
    """
    return AreaScope(
        policy=PriorityPolicy.from_yaml(
            text=TextFile(path=PriorityPolicyFile.MORNING.value).read()
        ),
        settings=OwnerSettings(
            settings=(
                ToolsScopeSetting(value=tools_scope),
                PhdScopeSetting(value=phd_scope),
            )
        ),
    )


@pytest.mark.parametrize(
    ("chosen", "judged_area_name", "label", "counted"),
    [
        (scope(), "tooling", "startup", ("tooling",)),
        (scope(), None, "startup", ("startup",)),
        (scope(), None, None, ()),
        (scope(phd_scope=PhdScope.ALL), "tooling", "thesis", ("thesis",)),
        (scope(phd_scope=PhdScope.NEEDED), "tooling", "thesis", ("tooling",)),
        (scope(tools_scope=ToolsScope.STARTUP), "tooling", "startup", ("startup",)),
        (scope(tools_scope=ToolsScope.STARTUP), "tooling", "tooling", ("tooling",)),
        (scope(tools_scope=ToolsScope.STARTUP), "thesis", "startup", ("thesis",)),
        (
            scope(tools_scope=ToolsScope.HALF),
            "tooling",
            "startup",
            ("tooling", "startup"),
        ),
    ],
)
def test_work_counts_for_the_areas_the_owner_chose(
    chosen: AreaScope,
    judged_area_name: str | None,
    label: str | None,
    counted: tuple[str, ...],
):
    """
    The judged area unless a scope says otherwise, the plan's label without one.
    """
    assert (
        chosen.areas_counted(judged_area_name=judged_area_name, label=label) == counted
    )


@pytest.mark.parametrize(
    ("settings", "work_name", "counted"),
    [
        (OwnerSettings(), "owner/repo#5", ("thesis",)),
        (
            OwnerSettings(
                settings=(
                    PaperExperimentsSetting(
                        value=PaperExperimentsArea.RESEARCH_SOFTWARE
                    ),
                )
            ),
            "owner/repo#5",
            (RESEARCH_AREA_NAME,),
        ),
        (OwnerSettings(), "owner/repo#6", ()),
    ],
)
@pytest.mark.parametrize("is_phd_work_named", [True, False])
def test_an_experiment_for_a_paper_sent_in_counts_where_the_owner_chose(
    settings: OwnerSettings,
    work_name: str,
    counted: tuple[str, ...],
    is_phd_work_named: bool,
):
    """
    Whether or not it is written down which work serves the PhD.
    """
    policy = scope().policy
    with_research_area = replace(
        policy,
        focus_areas=(*policy.focus_areas, FocusArea(name=RESEARCH_AREA_NAME)),
    )
    chosen = AreaScope(
        policy=with_research_area,
        settings=settings,
        phd_reasons_by_work_name={"owner/repo#1": ()} if is_phd_work_named else {},
        paper_experiment_names=frozenset({"owner/repo#5"}),
    )

    assert (
        chosen.areas_counted(judged_area_name=None, label=None, work_name=work_name)
        == counted
    )


@pytest.mark.parametrize(
    ("chosen", "is_any_label_known", "refused"),
    [
        (scope(), False, []),
        (scope(phd_scope=PhdScope.ALL), True, []),
        (scope(phd_scope=PhdScope.ALL), False, [PhdScope.ALL]),
        (scope(tools_scope=ToolsScope.HALF), False, [ToolsScope.HALF]),
        (
            AreaScope(
                policy=daily_list_policy(),
                settings=OwnerSettings(
                    settings=(ToolsScopeSetting(value=ToolsScope.STARTUP),)
                ),
            ),
            True,
            [ToolsScope.STARTUP],
        ),
    ],
)
def test_a_scope_that_cannot_be_applied_is_reported(
    chosen: AreaScope, is_any_label_known: bool, refused: list[str]
):
    """
    Without any plan's label, or under a policy without a startup area.
    """
    findings = tuple(chosen.findings(is_any_label_known=is_any_label_known))

    assert [finding.value for finding in findings] == refused
    assert all(isinstance(finding, ScopeNotApplied) for finding in findings)


def test_a_week_of_building_for_the_phd_is_reported_when_half_should_be_writing():
    """
    One point of reading against two of building; other areas do not count.
    """
    work = tuple(
        WorkDone(
            focus_area_name=area_name, day=MONDAY, points=points, task_kind=task_kind
        )
        for area_name, points, task_kind in (
            ("thesis", 1, TaskKind.READ),
            ("thesis", 2, TaskKind.BUILD),
            ("teaching", 4, TaskKind.WRITE),
        )
    )

    assert tuple(
        scope(phd_scope=PhdScope.WRITING).writing_findings(work_of_the_week=work)
    ) == (TooLittleWriting(focus_area_name="thesis", counting_points=1, all_points=3),)
    assert tuple(scope().writing_findings(work_of_the_week=work)) == ()
