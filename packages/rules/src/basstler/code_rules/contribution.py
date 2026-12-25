"""
What basstler-rules adds to the default playbook.
"""

from __future__ import annotations

from basstler.class_property import classproperty
from basstler.code_modification.command_line import code_modification_app
from basstler.code_rules import rules
from basstler.code_rules.command_line import code_rules_app
from basstler.code_rules.rule_module import RuleModule
from basstler.code_rules.ruleset import CodeRuleset
from basstler.playbook.command_group import CommandGroup
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import PackageContribution


class RulesContribution(PackageContribution):
    """
    The ``basstler code-modification`` and ``basstler code-rules`` commands, and
    basstler's own code rules.
    """

    @classproperty
    def playbook_components(cls) -> tuple[PlaybookComponent, ...]:
        return (
            CommandGroup(app=code_modification_app),
            CommandGroup(app=code_rules_app),
            CodeRuleset(rule_module=RuleModule(module=rules)),
        )
