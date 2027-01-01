"""
A project's playbook listing a shared section and the project's own rules module.
"""

from __future__ import annotations

from pathlib import Path

from basstler.code_rules.rule_module import RuleModule
from basstler.code_rules.ruleset import CodeRuleset
from basstler.playbook.playbook import Playbook
from basstler.python_source_file import PythonSourceFile
from basstler_testing.dataset.code_rules import shared_section

BASSTLER_PLAYBOOK = Playbook(
    components=(
        CodeRuleset(rule_module=RuleModule(module=shared_section)),
        CodeRuleset(
            rule_module=RuleModule(
                module=PythonSourceFile(
                    path=Path(__file__).with_name("project_rules.py")
                ).load_module()
            )
        ),
    )
)
"""
The playbook the project runs basstler with.
"""
