"""
The files of one commit, found by the names a description uses for them.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePosixPath

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.plan.collision_forecast.wording import Wording

DEFINITION_KEYWORDS = ("class", "def")
"""
What a line defining a class or a function starts with.
"""


@dataclass(frozen=True, kw_only=True)
class RepositoryFiles:
    """
    The files of one commit and what each defines.
    """

    paths: frozenset[PurePosixPath]
    """
    Every file.
    """

    paths_by_definition: Mapping[str, frozenset[PurePosixPath]]
    """
    The files defining each top-level class or function, by its name.
    """

    @classmethod
    def at(cls, *, commit: str, git: GitCommandRunner) -> RepositoryFiles:
        """
        :param commit: The commit to read.
        :param git: The repository holding it.
        :return: Its files.
        """
        found = git.attempt(
            "grep",
            GitOption.FIXED_STRINGS,
            *(
                option
                for keyword in DEFINITION_KEYWORDS
                for option in (GitOption.PATTERN, f"{keyword} ")
            ),
            commit,
            GitOption.END_OF_OPTIONS,
            "*.py",
        )
        paths_by_definition = defaultdict(set)
        for line in found.output.splitlines():
            path, _, code = line.removeprefix(f"{commit}:").partition(":")
            keyword, _, definition = code.partition(" ")
            if keyword in DEFINITION_KEYWORDS:
                name = Wording(text=definition).names[0]
                paths_by_definition[name].add(PurePosixPath(path))
        return cls(
            paths=frozenset(git.paths_at(commit=commit)),
            paths_by_definition={
                name: frozenset(paths) for name, paths in paths_by_definition.items()
            },
        )

    @cached_property
    def paths_by_name(self) -> Mapping[str, frozenset[PurePosixPath]]:
        """
        The files each name stands for: a file by its name with and without its suffix,
        and every file of a directory by the directory's name.
        """
        paths_by_name = defaultdict(set)
        for path in self.paths:
            for name in {path.name, path.stem, *path.parent.parts}:
                paths_by_name[self.spelling(name=name)].add(path)
        return {name: frozenset(paths) for name, paths in paths_by_name.items()}

    @staticmethod
    def spelling(*, name: str) -> str:
        """
        :param name: A file's, a directory's or a command's name.
        :return: The one spelling used for it with dashes and with underscores.
        """
        return name.replace("-", "_").lower()

    def named_by(self, *, name: str) -> frozenset[PurePosixPath]:
        """
        :param name: A path, a dotted module or attribute, or a single name.
        :return: The files it stands for, by the longest part of it that any file has.
        """
        path = PurePosixPath(name)
        if path in self.paths:
            return frozenset((path,))
        matching = frozenset(
            candidate
            for candidate in self.paths_by_name.get(
                self.spelling(name=path.name), frozenset()
            )
            if self.holds_in_order(path=candidate, parts=path.parts)
        )
        if matching:
            return matching
        parts = name.replace("/", ".").split(".")
        return next(
            (
                found
                for part in reversed(parts)
                if (
                    found := self.paths_by_definition.get(part)
                    or self.paths_by_name.get(self.spelling(name=part))
                )
            ),
            frozenset(),
        )

    def holds_in_order(self, *, path: PurePosixPath, parts: Iterable[str]) -> bool:
        """
        :param path: A file.
        :param parts: The parts of a path as a description writes it.
        :return: Whether the file's path holds them all, in their order.
        """
        remaining = iter(
            [
                *(self.spelling(name=part) for part in path.parts),
                self.spelling(name=path.stem),
            ]
        )
        return all(self.spelling(name=part) in remaining for part in parts)

    def moved_to(self, *, path: PurePosixPath) -> PurePosixPath | None:
        """
        :param path: A file an earlier commit held.
        :return: The file itself, or the only one of its name where it was moved since;
            ``None`` when it is gone.
        """
        if path in self.paths:
            return path
        of_that_name = [
            candidate
            for candidate in self.paths_by_name.get(
                self.spelling(name=path.name), frozenset()
            )
            if candidate.name == path.name
        ]
        return of_that_name[0] if len(of_that_name) == 1 else None
