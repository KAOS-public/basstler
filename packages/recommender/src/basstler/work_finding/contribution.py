"""
What basstler-recommender adds to the default playbook.
"""

from __future__ import annotations

from basstler.class_property import classproperty
from basstler.playbook.command_group import CommandGroup
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import PackageContribution
from basstler.work_finding.command_line import find_work_app


class RecommenderContribution(PackageContribution):
    """
    The ``basstler find-work`` commands.
    """

    @classproperty
    def playbook_components(cls) -> tuple[PlaybookComponent, ...]:
        return (CommandGroup(app=find_work_app),)
