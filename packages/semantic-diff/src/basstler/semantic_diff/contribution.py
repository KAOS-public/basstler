"""
What basstler-semantic-diff adds to the default playbook.
"""

from __future__ import annotations

from basstler.class_property import classproperty
from basstler.playbook.command_group import CommandGroup
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import PackageContribution
from basstler.semantic_diff.command_line import semantic_diff_app


class SemanticDiffContribution(PackageContribution):
    """
    The ``basstler semantic-diff`` command.
    """

    @classproperty
    def playbook_components(cls) -> tuple[PlaybookComponent, ...]:
        return (CommandGroup(semantic_diff_app),)
