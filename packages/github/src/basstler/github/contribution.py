"""
What basstler-github adds to the default playbook.
"""

from __future__ import annotations

from basstler.class_property import classproperty
from basstler.github.session_start_checks import ActionsUsageCheck, MainTestsCheck
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import PackageContribution


class GitHubContribution(PackageContribution):
    """
    The session start's checks of the repository on GitHub.
    """

    @classproperty
    def playbook_components(cls) -> tuple[PlaybookComponent, ...]:
        return (ActionsUsageCheck(), MainTestsCheck())
