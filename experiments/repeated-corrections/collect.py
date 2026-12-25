"""
Write every small correction in the merged pull requests of a repository.

``python collect.py <full clone> <main branch> <output, one JSON object a line>``
"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath

from replacements import FileComparison
from shapes import LooseChoice, StrictChoice, WidestChoice

from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile


class PullRequest(ValidatedJSONModel):
    """
    A merged pull request.
    """

    merge: str
    """
    The commit that merged it.
    """

    number: int
    """
    Its number, which another one may share.
    """

    order: int
    """
    Its place in the order of merging, from 0.
    """


class Correction(ValidatedJSONModel):
    """
    One small expression replaced by a commit of a merged pull request.
    """

    pull_request: PullRequest
    """
    The pull request that landed it.
    """

    commit: str
    """
    The commit that made the correction.
    """

    path: str
    """
    The file before the commit.
    """

    line: int
    """
    Where the old expression starts in it.
    """

    is_own: bool
    """
    Whether it changes a line the same pull request added: kind S, otherwise kind M.
    """

    old_statement: str
    """
    The statement before.
    """

    new_statement: str
    """
    The statement after.
    """

    strict: str
    """
    The shape with holes for variable names and literals.
    """

    loose: str
    """
    The shape with holes for receivers and called names too.
    """

    widest: str
    """
    The shape with a hole for every unchanged expression.
    """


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
    The branch pull requests are merged into.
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

    def landed_commits(self) -> dict[str, PullRequest]:
        """
        :return: The first pull request that landed each change, by its commit, in the
            order of merging.
        """
        seen: set[str] = set()
        landed: dict[str, PullRequest] = {}
        merges = [
            line.split()
            for line in self.git(
                *("log", "--first-parent", "--merges", "--reverse"),
                *("--grep=^Merge pull request #", "--format=%H %s", self.branch),
            ).splitlines()
        ]
        for order, (merge, _, _, _, number, *_) in enumerate(merges):
            patches = self.git(
                *("log", "-p", "--no-merges", "--reverse", "--topo-order"),
                *("--format=commit %H", f"{merge}^1..{merge}^2", "--", "*.py"),
            )
            for line in self.git(
                "patch-id", "--stable", given=patches.encode()
            ).splitlines():
                change, commit = line.split()
                if change not in seen:
                    seen.add(change)
                    landed[commit] = PullRequest(
                        merge=merge, number=int(number.strip("#")), order=order
                    )
        return landed

    def corrections(self, commit: str, pull_request: PullRequest) -> list[Correction]:
        """
        :return: The corrections of one commit.
        """
        found: list[Correction] = []
        for line in self.git(
            *("diff-tree", "-r", "-M", "--no-commit-id", "--name-status"),
            commit,
        ).splitlines():
            status, *paths = line.split("\t")
            path = PurePosixPath(paths[-1])
            if (
                status[0] in "MR"
                and path.suffix == ".py"
                and {"experiments", "dataset"}.isdisjoint(path.parts)
            ):
                found += self.file_corrections(
                    commit=commit,
                    pull_request=pull_request,
                    paths=(paths[0], paths[-1]),
                )
        return found

    def file_corrections(
        self, *, commit: str, pull_request: PullRequest, paths: tuple[str, str]
    ) -> Iterator[Correction]:
        """
        :param paths: Where the file is before the commit and after it.
        :return: The corrections a commit makes in one file.
        """
        old_path, new_path = paths
        found = list(
            FileComparison(
                old=ast.parse(self.git("show", f"{commit}^:{old_path}")),
                new=ast.parse(self.git("show", f"{commit}:{new_path}")),
            ).small_replacements()
        )
        if not found:
            return
        removed = self.removed_lines(
            commit=commit, old_path=old_path, new_path=new_path
        )
        touched = [
            lines & removed or lines
            for lines in (
                set(range(it.old.lineno, it.old.end_lineno + 1)) for it in found
            )
        ]
        own_lines = self.own_lines(
            commit=commit,
            merge=pull_request.merge,
            path=old_path,
            lines=set().union(*touched),
        )
        for replacement, lines in zip(found, touched, strict=True):
            yield Correction(
                pull_request=pull_request,
                commit=commit,
                path=old_path,
                line=replacement.old.lineno,
                is_own=bool(lines & own_lines),
                old_statement=replacement.old_statement,
                new_statement=replacement.new_statement,
                strict=StrictChoice().shape(replacement=replacement),
                loose=LooseChoice().shape(replacement=replacement),
                widest=WidestChoice().shape(replacement=replacement),
            )

    def removed_lines(self, *, commit: str, old_path: str, new_path: str) -> set[int]:
        """
        :return: The lines of the old file that the commit takes away.
        """
        removed: set[int] = set()
        for line in self.git(
            "diff", "-U0", f"{commit}^:{old_path}", f"{commit}:{new_path}"
        ).splitlines():
            if line.startswith("@@ -"):
                start, _, length = line.split()[1].removeprefix("-").partition(",")
                removed.update(range(int(start), int(start) + int(length or 1)))
        return removed

    def own_lines(
        self, *, commit: str, merge: str, path: str, lines: set[int]
    ) -> set[int]:
        """
        :return: The *lines* of a file before the commit that its pull request added.
        """
        own_commits = set(self.git("rev-list", f"{merge}^1..{merge}^2").split())
        parent = self.git("rev-parse", f"{commit}^").strip()
        if parent not in own_commits:
            return set()
        blamed = self.git(
            *("blame", "-w", "-M", "-C", "--porcelain"),
            *(f"-L{line},{line}" for line in sorted(lines)),
            *(parent, f"^{merge}^1", "--", path),
        )
        return {
            int(words[2])
            for words in map(str.split, blamed.splitlines())
            if len(words) in (3, 4) and words[0] in own_commits and words[2].isdecimal()
        }


if __name__ == "__main__":
    root, branch, output = sys.argv[1:]
    history = History(root=Path(root), branch=branch)
    landed = history.landed_commits()
    with ProcessPoolExecutor(max_workers=4) as workers:
        TextFile(path=Path(output)).write(
            text="".join(
                f"{json.dumps(asdict(correction))}\n"
                for corrections in workers.map(
                    history.corrections, landed.keys(), landed.values()
                )
                for correction in corrections
            )
        )
