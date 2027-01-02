"""
The code rules a project is held to, as rulesets its playbook holds.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import Path

from basstler.code_rules.checker import CodeRuleChecker
from basstler.code_rules.exceptions import UnknownDisabledRules
from basstler.code_rules.fixes import FixableChecker
from basstler.code_rules.rule import Section
from basstler.code_rules.rule_module import RuleModule
from basstler.code_rules.settings import CodeRulesSettings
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
    Every code ruleset in a project's playbook, but for the rules the project disables.
    """

    rulesets: tuple[CodeRuleset, ...]
    """
    The rulesets, in playbook order.
    """

    disabled_rules: tuple[Section, ...] = ()
    """
    The rules the project does not follow.
    """

    settings: CodeRulesSettings = field(default_factory=CodeRulesSettings)
    """
    What the project states for the check of its code.
    """

    @classmethod
    def from_project(cls, *, project_root: Path) -> ProjectCodeRules:
        """
        :param project_root: The project's root.
        :return: The code rulesets of the playbook the project runs basstler with,
            without the rules its settings disable.
        :raises UnknownDisabledRules: If it disables a rule none of them checks.
        """
        every_rule = cls.from_playbook(
            playbook=PlaybookFile(project_root=project_root).read()
        )
        settings = CodeRulesSettings.from_project(project_root=project_root)
        disabled_names = settings.disabled_rule_names
        rules_by_name = {rule.qualified_name: rule for rule in every_rule.checked_rules}
        unknown_names = tuple(
            name for name in disabled_names if name not in rules_by_name
        )
        if unknown_names:
            raise UnknownDisabledRules(
                unknown_names=unknown_names, checked_names=tuple(rules_by_name)
            )
        return replace(
            every_rule,
            disabled_rules=tuple(rules_by_name[name] for name in disabled_names),
            settings=settings,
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
    def checked_rules(self) -> tuple[Section, ...]:
        """
        Every rule in every ruleset that has a checker and is not among
        :attr:`disabled_rules`.
        """
        return tuple(
            rule
            for ruleset in self.rulesets
            for rule in ruleset.rule_module.checked_rules
            if rule not in self.disabled_rules
        )

    @property
    def checkers(self) -> tuple[CodeRuleChecker, ...]:
        """
        The checker of every rule in :attr:`checked_rules`, as :attr:`settings` has it.
        """
        return tuple(
            rule.configured_by(settings=self.settings).checker
            for rule in self.checked_rules
        )

    @property
    def fixable_checkers(self) -> tuple[FixableChecker, ...]:
        """
        The checkers among :attr:`checkers` whose rule has a fix.
        """
        return tuple(
            checker for checker in self.checkers if isinstance(checker, FixableChecker)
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
        :return: The files of each project but the excluded ones, projects and files in
            the order given.
        """
        paths_by_playbook_file: dict[PlaybookFile, list[Path]] = {}
        for path in paths:
            playbook_file = PlaybookFile.from_project_file(path=path)
            if cls.is_excluded(path=path, project_root=playbook_file.project_root):
                continue
            paths_by_playbook_file.setdefault(playbook_file, []).append(path)
        return tuple(
            cls(playbook_file=playbook_file, paths=tuple(project_paths))
            for playbook_file, project_paths in paths_by_playbook_file.items()
        )

    @staticmethod
    def is_excluded(*, path: Path, project_root: Path) -> bool:
        """
        :param path: A file of a project.
        :param project_root: The project's root.
        :return: Whether the project, or the repository holding it, leaves the file
            unchecked.
        """
        repository_root = PlaybookFile.repository_root_above(directory=path.parent)
        return any(
            CodeRulesSettings.from_project(project_root=root).excludes(
                path=path, project_root=root
            )
            for root in {project_root, repository_root or project_root}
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
