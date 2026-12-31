"""
What basstler-hub adds to the default playbook.
"""

from __future__ import annotations

from dataclasses import dataclass

import basstler.plan_site.attach_approval
import basstler.plan_site.entry_point_approval
from basstler.class_property import classproperty
from basstler.locations import PluginLocation
from basstler.plan_site.local_commands import plan_site_app
from basstler.plan_site.recommender_command import recommender_app
from basstler.plan_site.session_page import SessionPageReport
from basstler.plan_site.session_start_steps import (
    LocalServiceUpdate,
    MergeWorkflowCleanup,
    SiteAccessCheck,
    SiteWorkflowUpdate,
)
from basstler.plan_site.setup_checks import (
    PlanSiteAccessCheck,
    PlanSiteBuildsCheck,
    PlanSiteCheck,
)
from basstler.playbook.command_group import CommandGroup
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import PackageContribution
from basstler.playbook.plugin import PackageModuleCommand, PreToolUseHook
from basstler.session_tool import BuiltInTool, CloudSessionTool


@dataclass(frozen=True, kw_only=True)
class HubContribution(PackageContribution):
    """
    The ``basstler plan-site`` and ``basstler recommender`` commands, the session-start
    steps and setup checks of the local site's service and the plan site, and the hooks
    that approve, before they run, the calls a plan save makes.
    """

    @classproperty
    def playbook_components(cls) -> tuple[PlaybookComponent, ...]:
        return (
            CommandGroup(app=plan_site_app),
            CommandGroup(app=recommender_app),
            LocalServiceUpdate(),
            SiteWorkflowUpdate(),
            MergeWorkflowCleanup(),
            SessionPageReport(),
            SiteAccessCheck(),
            PlanSiteCheck(),
            PlanSiteBuildsCheck(),
            PlanSiteAccessCheck(),
            PreToolUseHook(
                command=PackageModuleCommand(module=basstler.plan_site.attach_approval),
                matcher=CloudSessionTool.ATTACH_REPOSITORY,
            ),
            PreToolUseHook(
                command=PackageModuleCommand(
                    module=basstler.plan_site.entry_point_approval
                ),
                matcher=BuiltInTool.RUN_SHELL_COMMAND,
                condition=(
                    f"{BuiltInTool.RUN_SHELL_COMMAND}"
                    f"(*{PluginLocation.ENTRY_POINT_SCRIPT.name}*)"
                ),
            ),
        )
