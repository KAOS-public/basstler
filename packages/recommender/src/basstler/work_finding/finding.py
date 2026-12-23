"""
What a finder finds: one defect of a project with its evidence, and the pieces of work
that defects are fixed in.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import groupby
from pathlib import PurePosixPath

from basstler.class_name import HyphenatedClassName
from basstler.class_property import classproperty
from basstler.python_module import SEPARATOR
from basstler.work_finding.project_source import ProjectSource

# %% one defect


@dataclass(frozen=True, order=True, kw_only=True)
class Finding:
    """
    One defect of a project that a finder no longer finds once it is fixed.
    """

    finder_name: str
    """
    The :attr:`WorkFinder.finder_name` of the finder that found it.
    """

    path: PurePosixPath
    """
    The file to change, relative to the project's root.
    """

    subject: str
    """
    What is defective, such as a function's qualified name; it stays the same when lines
    move.
    """

    line: int
    """
    The line the subject starts on, counting from one.
    """

    task: str
    """
    What to do about it, as one imperative sentence without a full stop.
    """

    evidence: str
    """
    What a reader can see for themselves that shows the defect.
    """

    @property
    def identifier(self) -> str:
        """
        What names the finding on the command line and from one round to the next.
        """
        return f"{self.finder_name}:{self.path}:{self.subject}"


# %% the finders


class WorkFinder(HyphenatedClassName, ABC):
    """
    Finds every defect of one kind in a project.
    """

    @classproperty
    def finder_name(cls) -> str:
        """
        The finder's class name in lower case, words joined by hyphens, without a
        trailing ``Finder``.
        """
        return cls.hyphenated_class_name(suffix="Finder")

    @abstractmethod
    def findings(self, *, project: ProjectSource) -> Iterator[Finding]:
        """
        :param project: The project to search.
        :return: Every defect of the finder's kind in it.
        """


# %% what to do next


@dataclass(frozen=True, kw_only=True)
class PieceOfWork:
    """
    The findings of one finder in one file, fixed together as one change.
    """

    findings: tuple[Finding, ...]
    """
    What it fixes, at least one finding.
    """

    @classmethod
    def group_findings(cls, *, findings: Iterable[Finding]) -> list[PieceOfWork]:
        """
        :param findings: The findings of one finder.
        :return: One piece of work per file, the one fixing most findings first.
        """
        by_path = groupby(sorted(findings), key=lambda finding: finding.path)
        pieces = [cls(findings=tuple(found)) for _, found in by_path]
        return sorted(pieces, key=lambda piece: -len(piece.findings))

    def render(self) -> str:
        """
        :return: Each finding with where it is, its evidence and the name to check it by.
        """
        return "\n\n".join(
            "\n".join(
                [
                    f"{finding.task}{SEPARATOR}",
                    f"  where:    {finding.path}:{finding.line}",
                    f"  evidence: {finding.evidence}",
                    f"  check:    {finding.identifier}",
                ]
            )
            for finding in self.findings
        )


@dataclass(frozen=True, kw_only=True)
class WorkSearch:
    """
    A search of one project by several finders, the most useful finder first.
    """

    finders: tuple[WorkFinder, ...]
    """
    The finders, in the order their work is proposed.
    """

    project: ProjectSource
    """
    The project searched.
    """

    set_aside: frozenset[str] = frozenset()
    """
    The :attr:`Finding.identifier` of each finding that is not proposed again.
    """

    areas: tuple[PurePosixPath, ...] = (PurePosixPath(),)
    """
    The files and directories whose findings are proposed; the whole project is read
    whatever they are.
    """

    def every_finding(self) -> Iterator[Finding]:
        """
        :return: The findings in the :attr:`areas` that are not set aside, finder by
            finder.
        """
        for finder in self.finders:
            yield from self.findings_by_finder(finder=finder)

    def findings_by_finder(self, *, finder: WorkFinder) -> list[Finding]:
        """
        :param finder: One of the :attr:`finders`.
        :return: What it finds in the :attr:`areas` that is not set aside.
        """
        return [
            finding
            for finding in finder.findings(project=self.project)
            if finding.identifier not in self.set_aside
            and any(finding.path.is_relative_to(area) for area in self.areas)
        ]

    def next_piece(self) -> PieceOfWork | None:
        """
        :return: The first finder's largest piece of work, ``None`` when no finder finds
            anything.
        """
        return next(
            (
                piece
                for finder in self.finders
                for piece in PieceOfWork.group_findings(
                    findings=self.findings_by_finder(finder=finder)
                )
            ),
            None,
        )
