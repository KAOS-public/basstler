"""
Small projects with one planted change each, and a probe that shows by running whether
the change is one of behaviour.
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from pathlib import Path, PurePosixPath

from basstler.git.commands import GitCommandRunner
from basstler.semantic_diff.comparison import CommitComparison
from basstler.text_file import UTF_8, TextFile

from ..constants.paths import DatasetLocation

SECTION_MARK = "=== "
"""
What the line opening each section of a case's file starts with.
"""

PROJECT_FILE = PurePosixPath("pyproject.toml")
"""
The file declaring where imports start.
"""

IMPORT_ROOT_DECLARATION = '[tool.pytest.ini_options]\npythonpath = ["."]\n'
"""
Its text when they start at the project's own directory.
"""

# %% one case


class CaseSide(StrEnum):
    """
    Which of a case's commits holds a file, as its section says.
    """

    BASE = "base"
    """
    The base alone.
    """

    HEAD = "head"
    """
    The head alone.
    """

    BOTH = "both"
    """
    Both, with the same text.
    """


class CaseSection(StrEnum):
    """
    The sections of a case's file that hold no project file.
    """

    ABOUT = "about"
    """
    What the change does, in a sentence.
    """

    TOUCHED = "touched"
    """
    The lines the planted change touches.
    """

    PROBE = "probe"
    """
    The program whose output shows what the project does.
    """


@dataclass(frozen=True)
class TouchedLine:
    """
    A line the planted change touches.
    """

    side: CaseSide
    """
    The commit holding it.
    """

    file: PurePosixPath
    """
    Its file.
    """

    text: str
    """
    Its text, without the spaces around it.
    """

    @classmethod
    def from_text(cls, text: str) -> TouchedLine:
        """
        :param text: A line of the section, as ``head app.py: return 1``.
        :return: What it says.
        """
        place, _, line = text.partition(": ")
        side, _, file = place.partition(" ")
        return cls(CaseSide(side), PurePosixPath(file), line)


@dataclass(frozen=True)
class PlantedCase:
    """
    A project before and after one planted change.
    """

    path: Path
    """
    The file describing it.
    """

    sections: tuple[tuple[str, str], ...] = field(repr=False)
    """
    Each section's title and text, in order.
    """

    @classmethod
    def read(cls, path: Path) -> PlantedCase:
        """
        :param path: The file describing a case.
        :return: The case.
        """
        sections: list[tuple[str, str]] = []
        title, lines = "", []
        for line in TextFile(path).read().split("\n"):
            if line.startswith(SECTION_MARK):
                sections.append((title, "\n".join([*lines, ""])))
                title, lines = line.removeprefix(SECTION_MARK), []
                continue
            lines.append(line)
        sections.append((title, "\n".join(lines)))
        return cls(path, tuple(sections[1:]))

    @classmethod
    def every(cls, directory: DatasetLocation) -> Iterator[PlantedCase]:
        """
        :param directory: The directory of a corpus.
        :return: Its cases, by path.
        """
        for path in sorted(directory.value.glob("*/*.txt")):
            yield cls.read(path)

    @property
    def kind(self) -> str:
        """
        What kind of change is planted.
        """
        return self.path.parent.name

    @property
    def name(self) -> str:
        """
        The kind and the case's own name.
        """
        return f"{self.kind}/{self.path.stem}"

    def section(self, title: CaseSection) -> str:
        """
        :param title: A section.
        :return: Its text, empty when the case has none.
        """
        return dict(self.sections).get(title, "")

    @cached_property
    def touched_lines(self) -> tuple[TouchedLine, ...]:
        """
        The lines the planted change touches.
        """
        text = self.section(CaseSection.TOUCHED)
        return tuple(TouchedLine.from_text(line) for line in text.splitlines())

    def files(self, side: CaseSide) -> dict[PurePosixPath, str]:
        """
        :param side: The base or the head.
        :return: The text of each project file it holds.
        """
        found: dict[PurePosixPath, str] = {}
        for title, text in self.sections:
            holder, _, file = title.partition(" ")
            if file and CaseSide(holder) in (side, CaseSide.BOTH):
                found[PurePosixPath(file)] = text
        return found


# %% a case on disk


@dataclass(frozen=True)
class CaseRun:
    """
    One case written out as a repository of two commits.
    """

    case: PlantedCase
    """
    The case.
    """

    directory: Path
    """
    An empty directory of its own.
    """

    declares_import_root: bool = False
    """
    Whether the project says where its imports start, so that they can be followed.
    """

    @property
    def git(self) -> GitCommandRunner:
        """
        Runs git in the repository.
        """
        return GitCommandRunner(self.directory)

    @cached_property
    def commits(self) -> dict[CaseSide, str]:
        """
        The two commits, made when first asked for.
        """
        self.directory.mkdir(parents=True, exist_ok=True)
        self.git.run("init", "--quiet", "--initial-branch", "main")
        found: dict[CaseSide, str] = {}
        for side in (CaseSide.BASE, CaseSide.HEAD):
            files = self.case.files(side)
            if self.declares_import_root:
                written = files.get(PROJECT_FILE, "")
                files[PROJECT_FILE] = f"{written}{IMPORT_ROOT_DECLARATION}"
            for file in self.case.files(CaseSide.BASE):
                (self.directory / file).unlink(missing_ok=True)
            for file, text in files.items():
                path = self.directory / file
                path.parent.mkdir(parents=True, exist_ok=True)
                TextFile(path).write(text)
            self.git.run("add", "--all")
            self.git.run(
                "-c",
                "user.name=Case",
                "-c",
                "user.email=case@example.com",
                "commit",
                "--quiet",
                "--allow-empty",
                "--message",
                side,
            )
            found[side] = self.git.run("rev-parse", "HEAD").strip()
        return found

    def printed_by(self, side: CaseSide) -> str:
        """
        :param side: The base or the head.
        :return: What the probe prints, or the kind of error it ends with, when run on
            that commit.
        """
        self.git.run("checkout", "--quiet", self.commits[side])
        done = subprocess.run(
            [sys.executable, "-B", "-c", self.case.section(CaseSection.PROBE)],
            cwd=self.directory,
            capture_output=True,
            encoding=UTF_8,
            check=False,
        )
        if done.returncode:
            return f"{done.stdout}error {done.stderr.strip().splitlines()[-1]}"
        return done.stdout

    @cached_property
    def comparison(self) -> CommitComparison:
        """
        The tool's comparison of the two commits.
        """
        return CommitComparison.between(
            self.git, self.commits[CaseSide.BASE], self.commits[CaseSide.HEAD]
        )

    def texts_left(self) -> frozenset[TouchedLine]:
        """
        :return: Every line the tool leaves to read.
        """
        found: set[TouchedLine] = set()
        for file in self.comparison.files:
            for unit in file.units:
                for side, source, left in (
                    (CaseSide.BASE, unit.base, unit.left.base),
                    (CaseSide.HEAD, unit.head, unit.left.head),
                ):
                    found |= {
                        TouchedLine(
                            side,
                            source.file,
                            source.code_lines[line - source.lines.first].strip(),
                        )
                        for line in left
                    }
        return frozenset(found)

    def shows_the_change(self) -> bool:
        """
        :return: Whether a line the planted change touches is left to read.
        """
        return not self.texts_left().isdisjoint(self.case.touched_lines)
