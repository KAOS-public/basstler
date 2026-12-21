"""
What basstler-orchestration adds to the default playbook.
"""

from __future__ import annotations

from basstler.class_property import classproperty
from basstler.orchestration.command_line import orchestration_app
from basstler.orchestration.gates import ShortCommitSessionGate
from basstler.playbook.command_group import CommandGroup
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import PackageContribution


class OrchestrationContribution(PackageContribution):
    """
    The ``basstler orchestration`` commands, and the gate refusing a cloud session that
    could never start.
    """

    @classproperty
    def playbook_components(cls) -> tuple[PlaybookComponent, ...]:
        return (CommandGroup(orchestration_app), ShortCommitSessionGate())
