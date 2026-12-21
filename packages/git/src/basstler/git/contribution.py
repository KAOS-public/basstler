"""
What basstler-git adds to the default playbook.
"""

from __future__ import annotations

from basstler.class_property import classproperty
from basstler.git.gates import HookSkippingCommitGate, UnleasedForcePushGate
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import PackageContribution


class GitContribution(PackageContribution):
    """
    The gates refusing commits that skip the hooks and unchecked forced pushes.
    """

    @classproperty
    def playbook_components(cls) -> tuple[PlaybookComponent, ...]:
        return (HookSkippingCommitGate(), UnleasedForcePushGate())
