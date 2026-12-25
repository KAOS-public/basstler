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


class Correction(ValidatedJSONModel):
    """
    One small expression replaced by a commit of a merged pull request.
    """

    merge: str
    """
    The commit that merged the pull request.
    """

    number: int
    """
    The pull request's number, which another one may share.
    """

    order: int
    """
    The pull request's place in the order of merging, from 0.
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
class PullRequest:
    """
    A merged pull request with the commits it landed first.
    """

    merge: str
    """
    The commit that merged it.
    """

    number: int
    """
    Its number.
    """

    order: int
    """
    Its place in the order of merging, from 0.
    """

    commits: tuple[str, ...] = ()
    """
    Its own commits, the oldest first.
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

    def pull_requests(self) -> Iterator[PullRequest]:
        """
        :return: Every pull request in the order of merging, each change only in the first
            one that landed it.
        """
        seen: set[str] = set()
        order = 0
        for line in self.git(
            "log",
            "--first-parent",
            "--merges",
            "--reverse",
            "--format=%H %s",
            self.branch,
        ).splitlines():
            match line.split():
                case [merge, "Merge", "pull", "request", number, *_]:
                    commits = self.own_commits(merge=merge, seen=seen)
                    yield PullRequest(
                        merge=merge,
                        number=int(number.removeprefix("#")),
                        order=order,
                        commits=commits,
                    )
                    order += 1

    def own_commits(self, *, merge: str, seen: set[str]) -> tuple[str, ...]:
        """
        :param seen: The changes landed before, to which this merge's are added.
        :return: The commits whose change landed with this merge first.
        """
        commits = (f"{merge}^1..{merge}^2", "--no-merges", "--reverse", "--topo-order")
        patches = self.git("log", "-p", "--format=commit %H", *commits, "--", "*.py")
        fresh: list[str] = []
        for line in self.git(
            "patch-id", "--stable", given=patches.encode()
        ).splitlines():
            change, commit = line.split()
            if change not in seen:
                seen.add(change)
                fresh.append(commit)
        return tuple(fresh)

    def corrections(self, pull_request: PullRequest) -> list[Correction]:
        """
        :return: The corrections of one pull request.
        """
        landed = set(
            self.git(
                "rev-list", f"{pull_request.merge}^1..{pull_request.merge}^2"
            ).split()
        )
        return [
            correction
            for commit in pull_request.commits
            for old_path, new_path in self.changed_files(commit=commit)
            for correction in self.file_corrections(
                pull_request=pull_request,
                landed=landed,
                commit=commit,
                old_path=old_path,
                new_path=new_path,
            )
        ]

    def changed_files(self, *, commit: str) -> Iterator[tuple[str, str]]:
        """
        :return: The path before and after of each counted Python file a commit changes.
        """
        for line in self.git(
            "diff-tree", "-r", "-M", "--no-commit-id", "--name-status", commit
        ).splitlines():
            status, *paths = line.split("\t")
            path = PurePosixPath(paths[-1])
            if (
                status[0] in "MR"
                and path.suffix == ".py"
                and "experiments" not in path.parts
                and "dataset" not in path.parts
            ):
                yield paths[0], paths[-1]

    def file_corrections(
        self,
        *,
        pull_request: PullRequest,
        landed: set[str],
        commit: str,
        old_path: str,
        new_path: str,
    ) -> Iterator[Correction]:
        """
        :param landed: Every commit the pull request brought to the branch.
        :return: The corrections a commit makes in one file.
        """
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
        added_here = self.lines_added_by(
            commits=landed,
            merge=pull_request.merge,
            commit=commit,
            path=old_path,
            lines=set().union(*touched),
        )
        for replacement, lines in zip(found, touched, strict=True):
            yield Correction(
                merge=pull_request.merge,
                number=pull_request.number,
                order=pull_request.order,
                commit=commit,
                path=old_path,
                line=replacement.old.lineno,
                is_own=bool(lines & added_here),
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

    def lines_added_by(
        self, *, commits: set[str], merge: str, commit: str, path: str, lines: set[int]
    ) -> set[int]:
        """
        :param commits: The commits of the pull request *merge* landed.
        :return: The *lines* of a file before *commit* that one of *commits* added.
        """
        blamed = self.git(
            *("blame", "-w", "-M", "-C", "--porcelain"),
            *(f"-L{line},{line}" for line in sorted(lines)),
            *(f"{commit}^", f"^{merge}^1", "--", path),
        )
        return {
            int(words[2])
            for words in map(str.split, blamed.splitlines())
            if len(words) in (3, 4) and words[0] in commits and words[2].isdecimal()
        }


if __name__ == "__main__":
    root, branch, output = sys.argv[1:]
    history = History(root=Path(root), branch=branch)
    with ProcessPoolExecutor(max_workers=4) as workers:
        TextFile(path=Path(output)).write(
            text="".join(
                f"{json.dumps(asdict(correction))}\n"
                for corrections in workers.map(
                    history.corrections, history.pull_requests()
                )
                for correction in corrections
            )
        )
