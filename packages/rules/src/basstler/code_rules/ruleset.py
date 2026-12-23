"""
The code rules a project is held to, as rulesets its playbook holds.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from basstler.code_rules.checker import CodeRuleChecker
from basstler.code_rules.fixes import FixableChecker
from basstler.code_rules.rule import Section
from basstler.code_rules.rule_module import RuleModule
from basstler.playbook.playbook import PlaybookFile
from basstler.playbook.ruleset import Ruleset


@dataclass(frozen=True, kw_only=True)
class CodeRuleset(Ruleset[type[Section]]):
    """
    The top-level sections of ``AGENTS.md`` one rule module declares.
    """

    rule_module: RuleModule
    """
    The module, or package of modules, declaring the sections.
    """

    @property
    def rules(self) -> tuple[type[Section], ...]:
        return tuple(self.rule_module.sections)


@dataclass(frozen=True, kw_only=True)
class ProjectCodeRules:
    """
    Every code ruleset in a project's playbook.
    """

    rulesets: tuple[CodeRuleset, ...]
    """
    The rulesets, in playbook order.
    """

    @classmethod
    def from_project(cls, *, project_root: Path) -> ProjectCodeRules:
        """
        :param project_root: The project's root.
        :return: The code rulesets of the playbook the project runs basstler with.
        """
        return cls(
            rulesets=PlaybookFile(project_root=project_root)
            .read()
            .components_of(kind=CodeRuleset)
        )

    @property
    def sections(self) -> list[type[Section]]:
        """
        The top-level sections of every ruleset, each ruleset's in its own order.
        """
        return [section for ruleset in self.rulesets for section in ruleset.rules]

    @property
    def checkers(self) -> tuple[CodeRuleChecker, ...]:
        """
        The checker of every rule in every ruleset.
        """
        return tuple(
            checker
            for ruleset in self.rulesets
            for checker in ruleset.rule_module.checkers
        )

    @property
    def fixable_checkers(self) -> tuple[FixableChecker, ...]:
        """
        The checkers among :attr:`checkers` whose rule has a fix.
        """
        return tuple(
            checker
            for ruleset in self.rulesets
            for checker in ruleset.rule_module.fixable_checkers
        )


@dataclass(frozen=True, kw_only=True)
class ProjectFiles:
    """
    Files of one project, held to the rules that project chose.
    """

    playbook_file: PlaybookFile
    """
    Where the project declares its playbook.
    """

    paths: tuple[Path, ...]
    """
    The files.
    """

    @classmethod
    def group_by_project(cls, *, paths: Sequence[Path]) -> tuple[ProjectFiles, ...]:
        """
        :param paths: Files of any projects.
        :return: The files of each project, projects and files in the order given.
        """
        paths_by_playbook_file: dict[PlaybookFile, list[Path]] = {}
        for path in paths:
            paths_by_playbook_file.setdefault(
                PlaybookFile.from_project_file(path=path), []
            ).append(path)
        return tuple(
            cls(playbook_file=playbook_file, paths=tuple(project_paths))
            for playbook_file, project_paths in paths_by_playbook_file.items()
        )

    @cached_property
    def code_rules(self) -> ProjectCodeRules:
        """
        The rules the files are held to.
        """
        return ProjectCodeRules.from_project(
            project_root=self.playbook_file.project_root
        )

    @property
    def unchosen_rules_notice(self) -> str:
        """
        What tells the user which rules a project without a playbook is held to.
        """
        root = self.playbook_file.project_root.as_posix()
        return (
            f"{root} has no {self.playbook_file.path.name} choosing its rules, so every "
            "rule of the installed basstler packages was used."
        )
