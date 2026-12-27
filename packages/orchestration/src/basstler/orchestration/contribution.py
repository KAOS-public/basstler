"""
What basstler-orchestration adds to the default playbook.
"""

from __future__ import annotations

from basstler.class_property import classproperty
from basstler.orchestration.command_line import orchestration_app
from basstler.playbook.command_group import CommandGroup
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import PackageContribution


class OrchestrationContribution(PackageContribution):
    """
    The ``basstler orchestration`` commands.
    """

    @classproperty
    def playbook_components(cls) -> tuple[PlaybookComponent, ...]:
        return (CommandGroup(app=orchestration_app),)
