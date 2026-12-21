"""
What basstler-code-catalogue adds to the default playbook.
"""

from __future__ import annotations

from basstler.class_property import classproperty
from basstler.code_catalogue.command_line import code_catalogue_app
from basstler.playbook.command_group import CommandGroup
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import PackageContribution


class CodeCatalogueContribution(PackageContribution):
    """
    The ``basstler code-catalogue`` commands.
    """

    @classproperty
    def playbook_components(cls) -> tuple[PlaybookComponent, ...]:
        return (CommandGroup(code_catalogue_app),)
