"""
Write the merged pull requests of a clone with the facts about their functions.

``python history.py <clone> <descriptions of the pull requests> <output>``
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path, PurePosixPath

from functions import PythonFunction, PythonText
from records import ChangedFunction, PullRequest

from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile


STUDIED_COMMITS = "d004397e4..91e7c74b5ab4e36d32836af6f4af77aef9900661"
"""
From the merge with which basstler became a repository of its own to the last one.
"""

REPAIR_WORDS = frozenset(
    [
        *(
            "fix",
            "fixes",
            "fixed",
            "fixing",
            "bugfix",
            "hotfix",
            "bug",
            "bugs",
            "buggy",
        ),
        *("repair", "repairs", "repaired", "repairing", "wrong", "wrongly"),
        *("crash", "crashes", "crashed", "crashing"),
    ]
)
"""
The words that make a pull request a candidate.
"""

UNRANKED_FOLDERS = frozenset(("tests", "test_support", "experiments"))
"""
The folders whose functions are not ranked.
"""


class Description(ValidatedJSONModel):
    """
    What the author of a pull request wrote about it.
    """

    number: int
    """
    Its number.
    """

    title: str
    """
    Its title.
    """

    body: str
    """
    Its text.
    """

    branch: str
    """
    Its branch.
    """

    labels: tuple[str, ...]
    """
    Its labels.
    """

    def says_repair(self, commit_messages: str) -> bool:
        """:return: Whether its title, branch, labels or commit messages say so."""
        text = " ".join((self.title, self.branch, commit_messages)).lower()
        words = "".join(it if it.isalpha() else " " for it in text).split()
        return not REPAIR_WORDS.isdisjoint(words) or any(
            "bug" in label.lower() for label in self.labels
        )

    @classmethod
    def by_number(cls, path: Path) -> dict[int, Description]:
        """:param path: One description a line, as ``descriptions.sh`` writes them."""
        read = [
            cls.from_json(data=json.loads(line))
            for line in TextFile(path=path).read().splitlines()
        ]
        return {it.number: it for it in read}


@dataclass(kw_only=True)
class ChangedFile:
    """
    The lines a change takes away from a file and adds to it.
    """

    old_path: str = ""
    """
    Its path before, empty when the change creates it.
    """

    new_path: str = ""
    """
    Its path after, empty when the change deletes it.
    """

    removed: dict[int, str] = field(default_factory=dict)
    """
    The lines taken away, by their number before.
    """

    added: dict[int, str] = field(default_factory=dict)
    """
    The lines added, by their number after.
    """

    @property
    def is_ranked(self) -> bool:
        """:return: Whether its functions are no tests."""
        path = PurePosixPath(self.new_path or self.old_path)
        return (
            UNRANKED_FOLDERS.isdisjoint(path.parts)
            and not path.name.startswith("test_")
            and path.name != "conftest.py"
        )


@dataclass(frozen=True)
class Merge:
    """
    A pull request as the history has it.
    """

    commit: str
    """
    The merge commit.
    """

    number: int
    """
    The number of the pull request.
    """


@dataclass(frozen=True)
class History:
    """
    The history of a clone.
    """

    root: Path
    """
    Where the clone is.
    """

    commits: str = STUDIED_COMMITS
    """
    The part of the history that is studied.
    """

    texts: dict[str, PythonText] = field(default_factory=dict, compare=False)
    """
    The files read so far, by the name git gives their content.
    """

    def git(self, *arguments: str) -> str:
        """:return: What a git command prints."""
        return subprocess.run(
            ("git", "-C", self.root.as_posix(), *arguments),
            capture_output=True,
            check=True,
        ).stdout.decode("utf-8", errors="replace")

    @cached_property
    def merges(self) -> list[Merge]:
        """:return: The merged pull requests, oldest first."""
        lines = self.git(
            *("log", "--first-parent", "--merges", "--reverse", "--format=%H %s"),
            *("--grep=^Merge pull request #", self.commits),
        ).splitlines()
        return [
            Merge(words[0], int(words[4].removeprefix("#")))
            for words in map(str.split, lines)
        ]

    def file(self, commit: str, path: str) -> PythonText:
        """:return: A file of a commit."""
        return PythonText(self.git("show", f"{commit}:{path}"))

    def files(self, commit: str) -> dict[str, PythonText]:
        """:return: The Python files of a commit, by path."""
        found: dict[str, PythonText] = {}
        for line in self.git("ls-tree", "-r", commit).splitlines():
            description, path = line.split("\t")
            content = description.split()[2]
            if not path.endswith(".py"):
                continue
            if content not in self.texts:
                self.texts[content] = PythonText(self.git("cat-file", "-p", content))
            found[path] = self.texts[content]
        return found

    def changed_files(self, merge: str) -> list[ChangedFile]:
        """:return: The Python files a merge changes, in the order of the diff."""
        found: list[ChangedFile] = []
        old_line = new_line = old_left = new_left = 0
        for line in self.git(
            *("diff", "-M", "-U0", "--no-color", f"{merge}^1", merge, "--", "*.py")
        ).split("\n"):
            if old_left and line.startswith("-"):
                found[-1].removed[old_line] = line[1:]
                old_line, old_left = old_line + 1, old_left - 1
            elif new_left and line.startswith("+"):
                found[-1].added[new_line] = line[1:]
                new_line, new_left = new_line + 1, new_left - 1
            elif line.startswith("diff --git "):
                found.append(ChangedFile())
            elif line.startswith(("--- a/", "rename from ")):
                found[-1].old_path = line.removeprefix("--- a/").removeprefix(
                    "rename from "
                )
            elif line.startswith(("+++ b/", "rename to ")):
                found[-1].new_path = line.removeprefix("+++ b/").removeprefix(
                    "rename to "
                )
            elif line.startswith("@@ "):
                old, new = (it[1:].partition(",") for it in line.split()[1:3])
                old_line, new_line = int(old[0]), int(new[0])
                old_left, new_left = int(old[2] or 1), int(new[2] or 1)
        return found

    def commit_messages(self, merge: str) -> str:
        """:return: The messages of the commits a merge brings."""
        return self.git("log", "--no-merges", "--format=%B", f"{merge}^1..{merge}")


@dataclass(frozen=True, kw_only=True)
class MergedChange:
    """
    What one merge changes in the functions of a repository.
    """

    old_files: dict[str, PythonText]
    """
    The files before.
    """

    new_files: dict[str, PythonText]
    """
    The files after.
    """

    changed_files: list[ChangedFile]
    """
    The files changed.
    """

    def altered(self, file: ChangedFile) -> Iterator[tuple[PythonFunction, int, bool]]:
        """
        :return: The functions changed in a file, each with its number of changed lines
            and whether it is new, without those only moved.
        """
        if not file.new_path:
            return
        before: dict[str, PythonFunction] = {}
        if file.old_path:
            old_functions = self.old_files[file.old_path].functions
            before = {it.qualified_name: it for it in old_functions}
        for function in self.new_files[file.new_path].functions:
            old = before.get(function.qualified_name)
            changed = lines_within(file.added, function) + (
                lines_within(file.removed, old) if old else 0
            )
            if changed and function.text not in self.old_texts:
                yield function, changed, old is None

    @cached_property
    def old_texts(self) -> set[str]:
        """:return: The texts of the functions the changed files had."""
        return {
            function.text
            for file in self.changed_files
            if file.old_path
            for function in self.old_files[file.old_path].functions
        }

    @cached_property
    def reached_names(self) -> set[str]:
        """:return: The names in the changed tests, and those reached from them by name."""
        named: dict[str, set[str]] = defaultdict(set)
        for text in self.new_files.values():
            for name, names in text.class_names.items():
                named[name] |= names
            for function in text.functions:
                named[function.caller_name] |= function.names
        reached: set[str] = set()
        waiting = {
            name
            for file in self.changed_files
            if not file.is_ranked
            for function, _, _ in self.altered(file)
            for name in function.names
        }
        while waiting:
            reached |= waiting
            waiting = set().union(*(named.get(it, ()) for it in waiting)) - reached
        return reached


def lines_within(lines: dict[int, str], function: PythonFunction) -> int:
    """:return: How many of the lines stand in a function."""
    return sum(function.first_line <= it <= function.last_line for it in lines)


def pull_requests(
    history: History, descriptions: dict[int, Description]
) -> Iterator[PullRequest]:
    """:return: Every merged pull request, with the facts known when it was merged."""
    repairs: Counter[str] = Counter()
    for order, merge in enumerate(history.merges):
        changed_files = history.changed_files(merge.commit)
        renamed = {it.old_path: it.new_path for it in changed_files}
        repairs = Counter(
            {renamed.get(path) or path: count for path, count in repairs.items()}
        )
        change = MergedChange(
            old_files=history.files(f"{merge.commit}^1"),
            new_files=history.files(merge.commit),
            changed_files=changed_files,
        )
        is_candidate = descriptions[merge.number].says_repair(
            history.commit_messages(merge.commit)
        )
        ranked_files = [it for it in changed_files if it.is_ranked]
        yield PullRequest(
            number=merge.number,
            merge=merge.commit,
            order=order,
            is_candidate=is_candidate,
            functions=tuple(
                ChangedFunction(
                    path=file.new_path,
                    qualified_name=function.qualified_name,
                    line_count=function.line_count,
                    changed_lines=changed_lines,
                    complexity=function.complexity,
                    is_new=is_new,
                    is_reached=function.caller_name in change.reached_names,
                    file_repairs=repairs[file.new_path],
                )
                for file in ranked_files
                for function, changed_lines, is_new in change.altered(file)
            ),
        )
        if is_candidate:
            repairs.update(it.new_path for it in ranked_files if it.new_path)


if __name__ == "__main__":
    clone, listed, output = map(Path, sys.argv[1:])
    PullRequest.write_all(
        list(pull_requests(History(clone), Description.by_number(listed))), path=output
    )
