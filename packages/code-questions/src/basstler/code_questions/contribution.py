"""
What basstler-code-questions adds to the default playbook.
"""

from __future__ import annotations

from basstler.class_property import classproperty
from basstler.code_questions.command_line import code_questions_app
from basstler.cross_file_rules.command_line import cross_file_rules_app
from basstler.playbook.command_group import CommandGroup
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import PackageContribution


class CodeQuestionsContribution(PackageContribution):
    """
    The ``basstler code-questions`` and ``basstler cross-file-rules`` commands.
    """

    @classproperty
    def playbook_components(cls) -> tuple[PlaybookComponent, ...]:
        return (CommandGroup(code_questions_app), CommandGroup(cross_file_rules_app))
