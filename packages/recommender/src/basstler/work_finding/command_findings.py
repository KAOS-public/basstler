"""
Finds where a project's documents and its ``basstler`` commands disagree.
"""

from __future__ import annotations

import inspect
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path, PurePosixPath
from typing import override

from cyclopts import App

from basstler.class_property import classproperty
from basstler.locations import PackageLocation
from basstler.playbook.command_group import CommandGroup
from basstler.playbook.playbook import PlaybookFile
from basstler.regular_expression import (
    CharacterClass,
    CharacterSet,
    RegularExpression,
    Separator,
)
from basstler.work_finding.finding import Finding, WorkFinder
from basstler.work_finding.project_source import ProjectSource, TextSuffix

# %% the commands that exist


FLAG_PREFIX = "--"
"""
What a long flag starts with.
"""


@dataclass(frozen=True, kw_only=True)
class CommandTree:
    """
    The commands a project's playbook mounts on ``basstler``.
    """

    groups: Mapping[str, App]
    """
    Each command group, by the word that invokes it.
    """

    @classmethod
    def from_project(cls, *, root: Path) -> CommandTree:
        """
        :param root: The project's root directory.
        :return: The commands its playbook, or the default one, holds.
        """
        groups = PlaybookFile(project_root=root).read().components_of(kind=CommandGroup)
        return cls(groups={group.app.name[0]: group.app for group in groups})

    @cached_property
    def commands(self) -> Mapping[tuple[str, str], App]:
        """
        Each command, by the word of its group and its own.
        """
        return {
            (group_name, command_name): group[command_name]
            for group_name, group in self.groups.items()
            for command_name in group
            if not command_name.startswith("-")
        }

    def missing_part(self, *, words: list[str]) -> str | None:
        """
        :param words: What a document writes after ``basstler``.
        :return: The first word that names a command or flag that does not exist,
            ``None`` when there is none or *words* invoke no command group.
        """
        if len(words) < 2 or words[0] not in self.groups:
            return None
        group_name, command_name, *arguments = words
        if not self.command_word.fullmatch(command_name):
            return None
        command = self.commands.get((group_name, command_name))
        if command is None:
            return command_name
        known_flags = {
            flag
            for argument in command.assemble_argument_collection()
            for flag in argument.names
        } | {*command.help_flags}
        return next(
            (
                flag
                for flag in (word.partition("=")[0] for word in arguments)
                if self.flag_word.fullmatch(flag) and flag not in known_flags
            ),
            None,
        )

    @classproperty
    def command_word(cls) -> re.Pattern[str]:
        """
        A word that can only be a command's name.

        >>> [bool(CommandTree.command_word.fullmatch(word)) for word in ("add", "<x>")]
        [True, False]
        """
        return (
            CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "-")
            .one_or_more()
            .compiled()
        )

    @classproperty
    def flag_word(cls) -> re.Pattern[str]:
        """
        A long flag.

        >>> [bool(CommandTree.flag_word.fullmatch(word)) for word in ("--all", "--")]
        [True, False]
        """
        return RegularExpression.sequence(
            FLAG_PREFIX,
            CharacterClass.WORD_CHARACTER,
            CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "-").zero_or_more(),
        ).compiled()


# %% the commands documents name


class MentionGroup(StrEnum):
    """
    The part of a mentioned command read back from its match.
    """

    WORDS = "words"
    """
    What follows ``basstler``, separated by spaces.
    """


@dataclass(frozen=True, kw_only=True)
class CommandMention:
    """
    One place in a text that writes a ``basstler`` command line.
    """

    words: list[str]
    """
    What follows ``basstler``, without punctuation after a word.
    """

    line: int
    """
    The line it is on, counting from one.
    """

    @property
    def command_line(self) -> str:
        """
        The command line as a reader would type it.
        """
        return " ".join([PackageLocation.DIRECTORY.name, *self.words])

    @classproperty
    def pattern(cls) -> re.Pattern[str]:
        """
        A ``basstler`` command line up to the end of its line, quote or code.

        >>> text = "run `basstler find-work list docs`, not my-basstler list"
        >>> [match[MentionGroup.WORDS] for match in CommandMention.pattern.finditer(text)]
        [' find-work list docs']
        """
        word = CharacterSet.any_except(Separator.WHITESPACE, "`'\"()|\\").one_or_more()
        return RegularExpression.sequence(
            RegularExpression.negative_lookbehind(
                piece=CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "./-")
            ),
            PackageLocation.DIRECTORY.name,
            RegularExpression.sequence(Separator.SPACE, word)
            .one_or_more()
            .captured_as(group=MentionGroup.WORDS),
        ).compiled()

    @classmethod
    def in_text(cls, *, text: str) -> Iterator[CommandMention]:
        """
        :param text: A document's or a module's text.
        :return: Each command line it writes, in order.
        """
        for match in cls.pattern.finditer(text):
            yield cls(
                words=[
                    word.rstrip(".,;:") for word in match[MentionGroup.WORDS].split()
                ],
                line=text.count("\n", 0, match.start()) + 1,
            )


# %% the finders


class MissingCommandFinder(WorkFinder):
    """
    Finds the ``basstler`` commands and flags a document or message names that do not
    exist.
    """

    @override
    def findings(self, *, project: ProjectSource) -> Iterator[Finding]:
        tree = CommandTree.from_project(root=project.root)
        for path, text in project.shipped_texts.items():
            for mention in CommandMention.in_text(text=text):
                missing = tree.missing_part(words=mention.words)
                if missing is None:
                    continue
                yield Finding(
                    finder_name=self.finder_name,
                    path=path,
                    subject=mention.command_line,
                    line=mention.line,
                    task=f"Name a command that exists instead of `{mention.command_line}`",
                    evidence=f"`{mention.command_line}` has no `{missing}`",
                )


class UndocumentedCommandFinder(WorkFinder):
    """
    Finds the ``basstler`` commands a project defines that none of its documents names.
    """

    @override
    def findings(self, *, project: ProjectSource) -> Iterator[Finding]:
        named = {
            tuple(words)
            for path, text in project.shipped_texts.items()
            if path.suffix != TextSuffix.PYTHON
            for words in self.word_pairs(text=text)
        }
        tree = CommandTree.from_project(root=project.root)
        for (group_name, command_name), command in tree.commands.items():
            function = command.default_command
            if function is None or (group_name, command_name) in named:
                continue
            source = Path(inspect.getsourcefile(inspect.unwrap(function))).resolve()
            if not source.is_relative_to(project.root.resolve()):
                continue
            invocation = f"{PackageLocation.DIRECTORY.name} {group_name} {command_name}"
            yield Finding(
                finder_name=self.finder_name,
                path=PurePosixPath(
                    source.relative_to(project.root.resolve()).as_posix()
                ),
                subject=invocation,
                line=inspect.getsourcelines(function)[1],
                task=f"Document the command `{invocation}`",
                evidence=(
                    f"`{invocation} --help` answers, and no document, script "
                    f"or workflow of the project holds `{group_name} {command_name}`"
                ),
            )

    @staticmethod
    def word_pairs(*, text: str) -> Iterator[tuple[str, str]]:
        """
        :param text: A document's text.
        :return: Each word of a command line or prose with the word after it.
        """
        words = CommandTree.command_word.findall(text)
        return zip(words, words[1:], strict=False)
