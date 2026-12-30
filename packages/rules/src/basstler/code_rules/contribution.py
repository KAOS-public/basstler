"""
What basstler-rules adds to the default playbook.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.class_property import classproperty
from basstler.code_modification.command_line import (
    RelocateImportCommand,
    RenameCommand,
)
from basstler.code_rules import rules
from basstler.code_rules.command_line import code_rules_app
from basstler.code_rules.rule_module import RuleModule
from basstler.code_rules.ruleset import CodeRuleset
from basstler.playbook.command_group import CommandGroup
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import PackageContribution


@dataclass(frozen=True, kw_only=True)
class RulesContribution(PackageContribution):
    """
    The ``basstler code-rules`` and ``basstler code-modification`` commands, and
    basstler's own code rules.
    """

    @classproperty
    def playbook_components(cls) -> tuple[PlaybookComponent, ...]:
        return (
            CommandGroup(app=code_rules_app),
            CommandGroup.from_commands(
                summary="Refactor the Python files given.",
                commands=(RenameCommand, RelocateImportCommand),
            ),
            CodeRuleset(rule_module=RuleModule(module=rules)),
        )
