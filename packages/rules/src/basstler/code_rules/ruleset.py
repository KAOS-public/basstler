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
from basstler.git.commands import GitCommandRunner
from basstler.playbook.playbook import DefaultPlaybook, Playbook, PlaybookFile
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
        return cls.from_playbook(
            playbook=PlaybookFile(project_root=project_root).read()
        )

    @classmethod
    def from_playbook(cls, *, playbook: Playbook) -> ProjectCodeRules:
        """
        :param playbook: A playbook.
        :return: The code rulesets it holds.
        """
        return cls(rulesets=playbook.components_of(kind=CodeRuleset))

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
    Files of one project, held to the rules that project chose; to every installed rule
    where its playbook is not one the current directory's repository tracks, as reading
    a playbook runs its code.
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

    @property
    def leaves_playbook_unread(self) -> bool:
        """
        Whether the project chose its rules in a playbook that is not run.
        """
        current_directory = Path.cwd()
        return (
            self.playbook_file.is_present
            and self.playbook_file.project_root.resolve() != current_directory
            and not GitCommandRunner(working_directory=current_directory).tracks(
                file=self.playbook_file.path
            )
        )

    @cached_property
    def code_rules(self) -> ProjectCodeRules:
        """
        The rules the files are held to.
        """
        if self.leaves_playbook_unread:
            return ProjectCodeRules.from_playbook(playbook=DefaultPlaybook())
        return ProjectCodeRules.from_project(
            project_root=self.playbook_file.project_root
        )

    def unchosen_rules_notice(self, *, found_violations: bool) -> str | None:
        """
        :param found_violations: Whether the files break a rule they are held to.
        :return: What tells the user that the files are held to rules their project did
            not choose; none where it chose them, or has no playbook and nothing to
            report.
        """
        root = self.playbook_file.project_root.as_posix()
        if self.leaves_playbook_unread:
            return (
                f"{self.playbook_file.path.as_posix()} was not read, because reading it "
                "runs its code and the repository of the current directory does not "
                "track it; every rule of the installed basstler packages was used. Run "
                f"the command from {root} to use the rules chosen there."
            )
        if self.playbook_file.is_present or not found_violations:
            return None
        return (
            f"{root} has no {self.playbook_file.path.name} choosing its rules, so every "
            "rule of the installed basstler packages was used."
        )
