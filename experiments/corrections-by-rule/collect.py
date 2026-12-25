"""
Write every place where a merged pull request corrects its own Python code.

``python collect.py <full clone> <main commit> <output, one JSON object a line>``. How
landed commits are found and lines are blamed is taken from ``collect.py`` of the branch
``experiment/repeated-corrections``.
"""

from __future__ import annotations

import difflib
import io
import json
import subprocess
import sys
import tokenize
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from functools import cached_property
from pathlib import Path, PurePosixPath

from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

# %% what is written


class SelfCorrection(ValidatedJSONModel):
    """
    A run of lines a pull request added and took away again in a later commit.
    """

    merge: str
    """
    The commit that merged the pull request, which identifies it.
    """

    number: int
    """
    The number of the pull request, which another one may share.
    """

    commit: str
    """
    The commit that took the lines away.
    """

    message: str
    """
    What that commit says about itself, without trailers.
    """

    path: str
    """
    The file before the commit.
    """

    lines: tuple[int, ...]
    """
    The lines of the run, in that file.
    """

    excerpt: str
    """
    The block of the diff around the run, with the lines beside it.
    """

    same_change_count: int
    """
    In how many blocks the commit makes its most frequent change.
    """


# %% one block of a diff


@dataclass(frozen=True, kw_only=True)
class FileVersion:
    """
    A Python file at one commit.
    """

    text: str
    """
    Its text.
    """

    @cached_property
    def code_by_line(self) -> dict[int, list[str]]:
        """
        The tokens on each line, without those of comments, docstrings and imports.
        """
        found: dict[int, list[str]] = {}
        statement: list[tokenize.TokenInfo] = []
        for token in tokenize.generate_tokens(io.StringIO(self.text).readline):
            if token.string.strip() and token.type != tokenize.COMMENT:
                statement.append(token)
            if token.type != tokenize.NEWLINE:
                continue
            is_text = all(it.type == tokenize.STRING for it in statement)
            if not is_text and statement[0].string not in ("import", "from"):
                for it in statement:
                    for line in range(it.start[0], it.end[0] + 1):
                        found.setdefault(line, []).append(it.string)
            statement = []
        return found

    def code(self, *, lines: range) -> list[str]:
        """
        :return: The tokens on the lines, without the brackets and commas that a
            formatter adds.
        """
        return [
            token
            for line in lines
            for token in self.code_by_line.get(line, ())
            if token not in ("(", ")", ",")
        ]


@dataclass(frozen=True, kw_only=True)
class ChangedBlock:
    """
    Neighbouring lines of a file that a commit replaces.
    """

    old: FileVersion
    """
    The file before.
    """

    new: FileVersion
    """
    The file after.
    """

    old_lines: range
    """
    The lines taken away.
    """

    new_lines: range
    """
    The lines put in their place.
    """

    @cached_property
    def change(self) -> frozenset[tuple[str, str]]:
        """
        The token sequences that differ, before and after; empty when only formatting,
        comments, docstrings or imports do.
        """
        old, new = (
            self.old.code(lines=self.old_lines),
            self.new.code(lines=self.new_lines),
        )
        return frozenset(
            (" ".join(old[a:b]), " ".join(new[c:d]))
            for tag, a, b, c, d in difflib.SequenceMatcher(
                None, old, new, autojunk=False
            ).get_opcodes()
            if tag != "equal"
        )

    def excerpt(self, *, beside: int = 6, longest: int = 60) -> str:
        """
        :param beside: How many unchanged lines are shown on each side.
        :param longest: How many lines of one side of the block are shown at most.
        :return: The block as a diff.
        """
        old, new = self.old.text.split("\n"), self.new.text.split("\n")
        start, stop = self.old_lines.start - 1, self.old_lines.stop - 1
        shown = [f" {line}" for line in old[max(0, start - beside) : start]]
        for sign, lines in (
            ("-", old[start:stop]),
            ("+", new[self.new_lines.start - 1 : self.new_lines.stop - 1]),
        ):
            shown += [f"{sign}{line}" for line in lines[:longest]]
            if len(lines) > longest:
                shown.append(f"{sign}... {len(lines) - longest} more lines")
        return "\n".join([*shown, *(f" {line}" for line in old[stop : stop + beside])])

    def own_runs(self, *, own_lines: set[int]) -> Iterator[tuple[int, ...]]:
        """
        :param own_lines: The lines of the file the pull request added itself.
        :return: The runs of such lines in the block that hold code.
        """
        lines = self.old.text.split("\n")
        run: list[int] = []
        for line in [*(it for it in self.old_lines if lines[it - 1].strip()), 0]:
            if line in own_lines:
                run.append(line)
                continue
            if any(line in self.old.code_by_line for line in run):
                yield tuple(run)
            run = []


# %% the history


@dataclass(frozen=True, kw_only=True)
class History:
    """
    The history of a repository.
    """

    root: Path
    """
    Where the clone is.
    """

    branch: str
    """
    The commit whose merged pull requests are read.
    """

    def git(self, *arguments: str, given: bytes | None = None) -> str:
        """
        :param given: What the command reads from its input.
        :return: What a git command prints.
        """
        return subprocess.run(
            ("git", "-C", self.root.as_posix(), *arguments),
            input=given,
            capture_output=True,
            check=True,
        ).stdout.decode("utf-8", errors="replace")

    def changed_python_files(self, *revisions: str) -> list[list[str]]:
        """
        :return: The old and new path of each changed file that is counted.
        """
        return [
            paths
            for line in self.git(
                *("diff-tree", "-r", "-M", "--no-commit-id", "--name-status"),
                *revisions,
            ).splitlines()
            for _, *paths in [line.split("\t")]
            for path in [PurePosixPath(paths[-1])]
            if path.suffix == ".py"
            and {"experiments", "dataset"}.isdisjoint(path.parts)
        ]

    def landed_commits(self, *, last: int = 100) -> dict[str, tuple[str, int]]:
        """
        :param last: How many of the latest pull requests that change Python to read.
        :return: The merge commit and number of the pull request of each commit that no
            earlier one landed.
        """
        merges = [
            line.split()
            for line in self.git(
                *("log", "--first-parent", "--merges", "--reverse"),
                *("--grep=^Merge pull request #", "--format=%H %s", self.branch),
            ).splitlines()
        ]
        counted = [
            merge
            for merge, *_ in merges
            if self.changed_python_files(f"{merge}^1", merge)
        ][-last:]
        seen: set[str] = set()
        landed: dict[str, tuple[str, int]] = {}
        for merge, _, _, _, number, *_ in merges:
            patches = self.git(
                *("log", "-p", "--no-merges", "--reverse", "--topo-order"),
                *("--format=commit %H", f"{merge}^1..{merge}^2", "--", "*.py"),
            )
            for line in self.git(
                "patch-id", "--stable", given=patches.encode()
            ).splitlines():
                change, commit = line.split()
                if change not in seen and merge in counted:
                    landed[commit] = (merge, int(number.strip("#")))
                seen.add(change)
        return landed

    def blocks(self, *, commit: str, paths: list[str]) -> list[ChangedBlock]:
        """
        :return: The blocks of code a commit changes in one file.
        """
        sides = (f"{commit}^:{paths[0]}", f"{commit}:{paths[-1]}")
        old, new = (FileVersion(text=self.git("show", side)) for side in sides)
        found: list[ChangedBlock] = []
        for line in self.git("diff", "-U0", *sides).splitlines():
            if not line.startswith("@@ -"):
                continue
            old_lines, new_lines = (
                range(int(start), int(start) + int(length or 1))
                for word in line.split()[1:3]
                for start, _, length in [word[1:].partition(",")]
            )
            found.append(
                ChangedBlock(old=old, new=new, old_lines=old_lines, new_lines=new_lines)
            )
        return [block for block in found if block.change]

    def own_lines(
        self, *, commit: str, merge: str, path: str, lines: list[int]
    ) -> set[int]:
        """
        :return: The *lines* of a file before the commit that its pull request added.
        """
        own_commits = set(self.git("rev-list", f"{merge}^1..{merge}^2").split())
        parent = self.git("rev-parse", f"{commit}^").strip()
        if parent not in own_commits or not lines:
            return set()
        blamed = self.git(
            *("blame", "-w", "-M", "-C", "--porcelain"),
            *(f"-L{line},{line}" for line in lines),
            *(parent, f"^{merge}^1", "--", path),
        )
        return {
            int(words[2])
            for words in map(str.split, blamed.splitlines())
            if len(words) in (3, 4) and words[0] in own_commits and words[2].isdecimal()
        }

    def self_corrections(
        self, commit: str, merge: str, number: int
    ) -> list[SelfCorrection]:
        """
        :return: The self-corrections of one commit.
        """
        blocks = {
            paths[0]: self.blocks(commit=commit, paths=paths)
            for paths in self.changed_python_files("--diff-filter=MR", commit)
        }
        changes = Counter(block.change for found in blocks.values() for block in found)
        message = self.git("show", "-s", "--format=%B", commit).splitlines()
        trailers = ("Signed-off-by:", "Co-Authored-By:", "Claude-")
        corrections: list[SelfCorrection] = []
        for path, found in blocks.items():
            own_lines = self.own_lines(
                commit=commit,
                merge=merge,
                path=path,
                lines=[line for block in found for line in block.old_lines],
            )
            corrections += [
                SelfCorrection(
                    merge=merge,
                    number=number,
                    commit=commit,
                    message="\n".join(
                        it for it in message if not it.startswith(trailers)
                    ),
                    path=path,
                    lines=run,
                    excerpt=block.excerpt(),
                    same_change_count=max(changes.values()),
                )
                for block in found
                for run in block.own_runs(own_lines=own_lines)
            ]
        return corrections


if __name__ == "__main__":
    root, branch, output = sys.argv[1:]
    history = History(root=Path(root), branch=branch)
    landed = history.landed_commits()
    with ProcessPoolExecutor(max_workers=4) as workers:
        found = workers.map(
            history.self_corrections, landed.keys(), *zip(*landed.values(), strict=True)
        )
        TextFile(path=Path(output)).write(
            text="".join(f"{json.dumps(asdict(it))}\n" for many in found for it in many)
        )
