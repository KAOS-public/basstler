"""
Generates the repository's ``AGENTS.md`` from the rules it declares.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from basstler.code_rules.commands import CodeRulesCommand
from basstler.code_rules.locations import (
    CodeRulesInstructionsTemplate,
    CodeRulesProjectLocation,
)
from basstler.code_rules.rule import Section
from basstler.code_rules.ruleset import ProjectCodeRules
from basstler.code_rules.settings import CodeRulesSettings
from basstler.render_common import create_template_environment
from basstler.text_file import TextFile


@dataclass(kw_only=True)
class AgentsInstructions:
    """
    The ``AGENTS.md`` of one repository, listing the rules of the given sections.
    """

    repository_root: Path
    """
    The directory holding the repository's ``AGENTS.md``.
    """

    sections: list[type[Section]]
    """
    The top-level sections the file lists, each with the sections nested under it.
    """

    disabled_rules: tuple[Section, ...] = ()
    """
    The rules of :attr:`sections` the file leaves out.
    """

    settings: CodeRulesSettings = field(default_factory=CodeRulesSettings)
    """
    What the repository states for the check of its code.
    """

    @classmethod
    def from_repository(cls, *, repository_root: Path) -> AgentsInstructions:
        """
        :param repository_root: The directory holding the repository's ``AGENTS.md``.
        :return: The file listing the sections of the code rulesets the repository's
            playbook holds, without the rules it disables.
        """
        code_rules = ProjectCodeRules.from_project(project_root=repository_root)
        return cls(
            repository_root=repository_root,
            sections=code_rules.sections,
            disabled_rules=code_rules.disabled_rules,
            settings=code_rules.settings,
        )

    @property
    def path(self) -> Path:
        """
        The path of the repository's ``AGENTS.md``.
        """
        return self.repository_root / CodeRulesProjectLocation.AGENTS_INSTRUCTIONS

    @property
    def text(self) -> str:
        """
        The content ``AGENTS.md`` must have: the rules of :attr:`sections`, under their
        headings, in the order they are declared.
        """
        template = create_template_environment().get_template(
            CodeRulesInstructionsTemplate.AGENTS.name
        )
        return template.render(
            sections=[
                section
                for section in self.sections
                if section.has_enabled_rules(disabled_rules=self.disabled_rules)
            ],
            disabled_rules=self.disabled_rules,
            settings=self.settings,
            generate_command=CodeRulesCommand.AGENTS_MD.invocation,
            check_command=CodeRulesCommand.CHECK.invocation,
        )

    def is_current(self) -> bool:
        """
        :return: Whether ``AGENTS.md`` exists and equals :attr:`text`.
        """
        if not self.path.is_file():
            return False
        return TextFile(path=self.path).read() == self.text

    def write(self) -> None:
        """
        Write ``AGENTS.md``, replacing whatever it held.
        """
        TextFile(path=self.path).write(text=self.text)
