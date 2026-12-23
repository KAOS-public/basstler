"""
Draws findings at random for the readers, with the code each is about.
"""

from __future__ import annotations

import argparse
import random
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from itertools import zip_longest
from pathlib import Path

from basstler.code_rules.identifier_words import IdentifierWords
from basstler.code_rules.repository_source import RepositorySource

from measurement import DrawnFinding, ExperimentFile, Finding, ProjectList, Record

# %% the code shown


@dataclass(frozen=True, kw_only=True)
class ShownCode:
    """
    What a reader sees of a project beside a finding.
    """

    repository: RepositorySource
    """
    The project.
    """

    lines_before: int = 20
    """
    How many lines above the finding are shown.
    """

    lines_after: int = 15
    """
    How many lines below it.
    """

    longest_finding: int = 60
    """
    How many of its own lines.
    """

    class_lines: int = 40
    """
    How many lines of each class it names.
    """

    @cached_property
    def class_sources(self) -> dict[str, str]:
        """
        The first lines of each class outside the tests, by its name.
        """
        sources: dict[str, str] = {}
        for module in self.repository.modules.values():
            if module.is_test:
                continue
            lines = module.text.splitlines()
            for definition in module.classes:
                start = definition.node.lineno - 1
                end = min(definition.node.end_lineno, start + self.class_lines)
                sources.setdefault(definition.node.name, "\n".join(lines[start:end]))
        return sources

    def around(self, *, finding: Finding) -> str:
        """
        :param finding: A finding in the project.
        :return: The code around it, its first line marked, and each class named beside
            it.
        """
        module = self.repository.module_at(
            path=self.repository.directory / finding.path
        )
        lines = module.text.splitlines()
        start = max(finding.first_line - 1 - self.lines_before, 0)
        end = (
            min(finding.last_line, finding.first_line + self.longest_finding)
            + self.lines_after
        )
        shown = [
            f"{'>>' if number == finding.first_line else '  '} {line}"
            for number, line in enumerate(lines[start:end], start=start + 1)
        ]
        beside = "\n".join(
            [
                finding.description,
                *lines[finding.first_line - 5 : finding.first_line + 5],
            ]
        )
        words = "".join(
            character if character.isalnum() or character == "_" else " "
            for character in beside
        ).split()
        named = [
            f"\n# class {name}, from elsewhere in the project\n{self.class_sources[name]}"
            for name in dict.fromkeys(self.names_of_classes(finding=finding) + words)
            if name in self.class_sources
        ]
        return "\n".join([f"# {finding.path}", *shown, *named[:3]])

    def names_of_classes(self, *, finding: Finding) -> list[str]:
        """
        :param finding: A finding in the project.
        :return: The class sharing its name with what the finding is about, if any.
        """
        subject = finding.description.split("`")[1]
        definition = self.repository.classes_by_words.get(
            tuple(IdentifierWords.split(identifier=subject))
        )
        return [] if definition is None else [definition.node.name]


# %% drawing


def in_random_order(
    *, findings: list[Finding], generator: random.Random
) -> Iterator[Finding]:
    """
    :param findings: The findings of one rule.
    :param generator: What draws.
    :return: Each finding, the projects taking turns.
    """
    projects = [project.name for project in ProjectList.from_file().projects]
    shuffled = []
    for project in projects:
        of_project = [
            finding for finding in findings if finding.project_name == project
        ]
        generator.shuffle(of_project)
        shuffled.append(of_project)
    for turn in zip_longest(*shuffled):
        yield from (finding for finding in turn if finding is not None)


# %% the command


def main() -> None:
    """
    Add a fresh sample of a rule's findings, none drawn before.
    """
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("clones", type=Path, help="where the projects are cloned to")
    parser.add_argument("rule", help="the rule's name")
    parser.add_argument("--draw", type=int, default=1, help="which sample it is")
    parser.add_argument("--size", type=int, default=30, help="how many findings")
    arguments = parser.parse_args()
    samples = DrawnFinding.read_all(path=ExperimentFile.SAMPLES)
    drawn = {
        (old.finding.project_name, old.finding.path, old.finding.first_line)
        for old in samples
        if old.finding.rule == arguments.rule
    }
    findings = [
        finding
        for finding in Finding.read_all(path=ExperimentFile.FINDINGS)
        if finding.rule == arguments.rule
        and (finding.project_name, finding.path, finding.first_line) not in drawn
    ]
    generator = random.Random(f"{arguments.rule}-{arguments.draw}")
    chosen = list(in_random_order(findings=findings, generator=generator))[
        : arguments.size
    ]
    shown = {
        project: ShownCode(
            repository=RepositorySource(
                directory=(arguments.clones / project).resolve()
            )
        )
        for project in {finding.project_name for finding in chosen}
    }
    samples.extend(
        DrawnFinding(
            identifier=f"{arguments.rule}-{arguments.draw}-{place:02}",
            finding=finding,
            code=shown[finding.project_name].around(finding=finding),
        )
        for place, finding in enumerate(chosen, start=1)
    )
    Record.write_all(records=samples, path=ExperimentFile.SAMPLES)


if __name__ == "__main__":
    main()
