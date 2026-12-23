"""
Writes the folders the readers mark: ``python reader_folders.py <directory of clones>
<directory of folders>``. They hold nothing of the prover's answer.
"""

from __future__ import annotations

import random
import sys
from dataclasses import dataclass
from enum import StrEnum
from itertools import zip_longest
from pathlib import Path

from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import FileVersions
from basstler.text_file import TextFile

from changed_lines import Difference, Hunk, PythonText
from draw import SEED
from sample import EXPERIMENT_DIRECTORY, ChangedPath, DrawnPullRequest, Sample

CONTEXT_LINES = 4
"""
How many unchanged lines are shown around each block of changed ones.
"""

FOLDERS_PER_READING = {1: 9, 2: 4}
"""
How many reader folders the pull requests are spread over, by the reading.
"""


class VersionSign(StrEnum):
    """
    How the identifier of a changed line names the version it is in.
    """

    BEFORE = "-"
    """
    The version before.
    """

    AFTER = "+"
    """
    The version after.
    """


# %% the numbered diff


@dataclass(frozen=True)
class NumberedFile:
    """
    One changed Python file, as a reader sees it.
    """

    position: int
    """
    Its place among the pull request's changed Python files, counted from one.
    """

    change: FileVersions
    """
    Both its versions.
    """

    @property
    def title(self) -> str:
        """
        The line naming the file.
        """
        previous = self.change.previous_path
        moved = f" (moved from {previous.as_posix()})" if previous else ""
        state = " (new)" if self.change.base_text is None else ""
        state = " (deleted)" if self.change.head_text is None else state
        return f"=== F{self.position} {self.change.path.as_posix()}{moved}{state}"

    def changed_lines(
        self, text: PythonText, numbers: range, sign: VersionSign
    ) -> list[str]:
        """
        :param text: One version.
        :param numbers: Lines of it that changed.
        :param sign: Which version it is.
        :return: The lines, each behind its identifier and what it holds.
        """
        return [
            f"F{self.position}{sign}{number}\t{text.kind_of(number)}\t"
            f"{sign} {text.lines[number - 1]}"
            for number in numbers
        ]

    def rendered(self, git: GitCommandRunner) -> str:
        """
        :param git: Any repository, to run git in.
        :return: The file's part of the numbered diff.
        """
        before = PythonText((self.change.base_text or "").strip("\n"))
        after = PythonText((self.change.head_text or "").strip("\n"))
        hunks = Difference.between(git, before.text, after.text).hunks
        parts = [self.title]
        shown = 0
        for hunk, following in zip_longest(hunks, hunks[1:]):
            first = self.first_line(hunk)
            start = max(shown + 1, first - CONTEXT_LINES)
            if start > shown + 1:
                parts.append("...")
            parts += self.context(after, range(start, first))
            parts += self.changed_lines(before, hunk.removed, VersionSign.BEFORE)
            parts += self.changed_lines(after, hunk.added, VersionSign.AFTER)
            end = first + len(hunk.added)
            limit = self.first_line(following) if following else len(after.lines) + 1
            shown = min(end + CONTEXT_LINES, limit) - 1
            parts += self.context(after, range(end, shown + 1))
        return "\n".join(parts) + "\n"

    @staticmethod
    def first_line(hunk: Hunk) -> int:
        """
        :param hunk: A block of changed lines.
        :return: The line of the version after at which the block stands.
        """
        return hunk.added.start if hunk.added else hunk.added.start + 1

    @staticmethod
    def context(text: PythonText, numbers: range) -> list[str]:
        """
        :param text: The version after.
        :param numbers: Lines of it that did not change.
        :return: The lines, indented to stand below the changed ones.
        """
        return [f"\t\t  {text.lines[number - 1]}" for number in numbers]


# %% folders


@dataclass(frozen=True)
class ReaderFolder:
    """
    One pull request in one reader's folder.
    """

    drawn: DrawnPullRequest
    """
    The pull request.
    """

    directory: Path
    """
    Where its files are written.
    """

    def write(self, clones: Path) -> int:
        """
        :param clones: The directory holding the clones.
        :return: The number of characters of its numbered diff.
        """
        commits = self.drawn.commits(clones)
        numbered = [
            NumberedFile(position, change)
            for position, change in enumerate(
                (
                    change
                    for change in commits.file_versions()
                    if ChangedPath(change.path).is_python
                ),
                start=1,
            )
        ]
        for file in numbered:
            self.write_version(
                "before",
                file.change.previous_path or file.change.path,
                file.change.base_text,
            )
            self.write_version("after", file.change.path, file.change.head_text)
        text = "\n".join(file.rendered(commits.git) for file in numbered)
        TextFile(self.directory / "diff.txt").write(text)
        return len(text)

    def write_version(self, version: str, path: Path, text: str | None) -> None:
        """
        :param version: The name of the directory for that version.
        :param path: The file's path in it.
        :param text: Its content, ``None`` when the version lacks the file.
        """
        target = self.directory / version / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if text is not None:
            TextFile(target).write(text + "\n")


def main() -> None:
    """
    Spread the pull requests over reader folders, evenly by the length of their diffs.
    """
    clones, target = Path(sys.argv[1]), Path(sys.argv[2])
    sample = Sample.drawn().pull_requests
    sizes = {
        drawn.identifier: ReaderFolder(drawn, target / "all" / drawn.identifier).write(
            clones
        )
        for drawn in sample
    }
    for reading, folder_count in FOLDERS_PER_READING.items():
        chosen = [drawn for drawn in sample if reading == 1 or drawn.is_read_twice]
        random.Random(f"{SEED}/{reading}").shuffle(chosen)
        chosen.sort(key=lambda drawn: -sizes[drawn.identifier])
        loads = [0] * folder_count
        for drawn in chosen:
            folder = loads.index(min(loads))
            loads[folder] += sizes[drawn.identifier] + 4000
            name = f"reading-{reading}-{folder + 1}"
            ReaderFolder(drawn, target / name / drawn.identifier).write(clones)
        for folder in range(folder_count):
            TextFile(
                target / f"reading-{reading}-{folder + 1}" / "INSTRUCTIONS.md"
            ).write(TextFile(EXPERIMENT_DIRECTORY / "READER_INSTRUCTIONS.md").read())
        print(reading, loads)


if __name__ == "__main__":
    main()
