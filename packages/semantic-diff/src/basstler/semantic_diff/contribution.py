"""
What basstler-semantic-diff adds to the default playbook.
"""

from __future__ import annotations

from basstler.class_property import classproperty
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import PackageContribution


class SemanticDiffContribution(PackageContribution):
    """
    The ``basstler semantic-diff`` command.
    """

    @classproperty
    def playbook_components(cls) -> tuple[PlaybookComponent, ...]:
        return ()
