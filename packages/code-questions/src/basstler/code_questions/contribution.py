"""
What basstler-code-questions adds to the default playbook.
"""

from __future__ import annotations

from basstler.class_property import classproperty
from basstler.code_questions.command_line import code_questions_app
from basstler.playbook.command_group import CommandGroup
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import PackageContribution


class CodeQuestionsContribution(PackageContribution):
    """
    The ``basstler code-questions`` commands.
    """

    @classproperty
    def playbook_components(cls) -> tuple[PlaybookComponent, ...]:
        return (CommandGroup(code_questions_app),)
