"""
What basstler-plan adds to the default playbook.
"""

from __future__ import annotations

from basstler.class_property import classproperty
from basstler.plan.agentic_loop.command_line import agentic_loop_app
from basstler.plan.handover_command import plan_handover_app
from basstler.plan.model_scale import ModelScale
from basstler.plan.model_scale_command import model_scale_app
from basstler.plan.repository_rules_command import repository_rules_app
from basstler.plan.skills import (
    AddPlanItemSkill,
    PlanCreateSkill,
    PlanItemKickoffSkill,
    PlanItemLoopSkill,
    PlanItemModeSkill,
    PlanItemResolveSkill,
    PlanItemReviewSkill,
    PlanRecommendModelsSkill,
    PullRequestResolveSkill,
)
from basstler.plan.tracking_issue_command import plan_tracking_issue_app
from basstler.plan.work_classification import NewItemRequirement
from basstler.playbook.command_group import CommandGroup
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import PackageContribution
from basstler.playbook.feature_hint import FeatureHint


class PlanContribution(PackageContribution):
    """
    The plan commands, the skills that create and work plans, and the keys a new item
    must set.
    """

    @classproperty
    def playbook_components(cls) -> tuple[PlaybookComponent, ...]:
        return (
            CommandGroup(app=plan_handover_app),
            CommandGroup(app=repository_rules_app),
            CommandGroup(app=plan_tracking_issue_app),
            CommandGroup(app=model_scale_app),
            CommandGroup(app=agentic_loop_app),
            FeatureHint(
                feature="model-scale",
                usage="On a Claude Max subscription? Run `basstler model-scale set "
                f"{ModelScale.MAX}` to have your plan items recommended on Sonnet, "
                "Opus and Fable.",
            ),
            AddPlanItemSkill(),
            PlanCreateSkill(),
            PlanItemKickoffSkill(),
            PlanItemModeSkill(),
            PullRequestResolveSkill(),
            PlanItemResolveSkill(),
            PlanItemReviewSkill(),
            PlanItemLoopSkill(),
            PlanRecommendModelsSkill(),
            *NewItemRequirement.defaults,
        )
