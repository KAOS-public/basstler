"""
What basstler-core adds to the default playbook.
"""

from __future__ import annotations

import basstler.playbook.hook_stamp
import basstler.playbook.turn_end
from basstler.class_property import classproperty
from basstler.playbook.command_group import CommandGroup
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import PackageContribution
from basstler.playbook.hooks_command import hooks_app
from basstler.playbook.plugin import PackageModuleCommand, SessionStartHook, StopHook
from basstler.playbook.skills_command import skills_app


class CoreContribution(PackageContribution):
    """
    The ``basstler skills`` commands, which build the plugin from the playbook, the hook
    stamping which hooks are live in a session and the ``basstler hooks`` command
    checking it, and the hook running the playbook's turn-end steps.
    """

    @classproperty
    def playbook_components(cls) -> tuple[PlaybookComponent, ...]:
        return (
            CommandGroup(skills_app),
            CommandGroup(hooks_app),
            SessionStartHook(PackageModuleCommand(basstler.playbook.hook_stamp)),
            StopHook(PackageModuleCommand(basstler.playbook.turn_end)),
        )
