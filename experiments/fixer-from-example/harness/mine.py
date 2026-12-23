"""
Find the same small rewrite made by hand several times in the commits of merged pull
requests, learn a rule from the first two, and see whether it makes the later ones.

``python mine.py <full clone> <output directory>``
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import libcst
from places import SKIPPED_PARTS, HandWrittenPlaces

from examples import CHECKER_NAMES

from basstler.code_learning.edits import CodeVersions, Edit
from basstler.code_learning.generalisation import LearnedRewrites, OpenEdit
from basstler.code_learning.module_names import ModuleNames
from basstler.code_learning.rewrites import Rewrite, RewriteRule
from basstler.code_learning.rule_file import RuleSource
from basstler.code_learning.rules import RulePlace, RuleTarget
from basstler.code_learning.shapes import Substitution, SyntaxShape
from basstler.program_call import ProgramCall
from basstler.text_file import TextFile

MINED = range(498, 521)
"""
The pull requests the groups are found in.
"""

FOLLOWING = range(521, 561)
"""
The pull requests only later edits are read from.
"""

MOST_NODES = 40
"""
The largest edit read, in syntax nodes a side.
"""

FEWEST_EDITS = 3
"""
How often a rewrite has to be made to be a group.
"""


@dataclass(frozen=True, kw_only=True)
class Repository:
    """
    A full clone of the project.
    """

    root: Path
    """
    Its directory.
    """

    def git(self, *arguments: str) -> str:
        """
        :return: What a git command prints.
        """
        finished = ProgramCall(
            program="git", arguments=("-C", self.root.as_posix(), *arguments)
        ).run()
        if finished.returncode:
            raise SystemExit(finished.stderr)
        return finished.stdout

    @cached_property
    def merges(self) -> dict[int, str]:
        """
        The merge commit of each pull request, by its number, the oldest first.
        """
        found: dict[int, str] = {}
        for line in self.git(
            "log", "--merges", "--reverse", "--topo-order", "--format=%H %s"
        ).splitlines():
            match line.split():
                case [commit, "Merge", "pull", "request", number, *_]:
                    found.setdefault(int(number.removeprefix("#")), commit)
        return found

    def commits(self) -> Iterator[tuple[int, str]]:
        """
        :return: Each commit of the pull requests that is not a merge, with the number of
            the first one merged that holds it, in the order they were made.
        """
        seen_commits: set[str] = set()
        seen_changes: set[str] = set()
        for number in sorted({*MINED, *FOLLOWING} & self.merges.keys()):
            merge = self.merges[number]
            for commit in self.git(
                "rev-list",
                "--reverse",
                "--topo-order",
                "--no-merges",
                f"{merge}^1..{merge}",
            ).split():
                change = self.change_identity(commit=commit)
                if commit in seen_commits or change in seen_changes:
                    continue
                seen_commits.add(commit)
                seen_changes.add(change)
                yield number, commit

    def change_identity(self, *, commit: str) -> str:
        """
        :return: The same text for commits that change the same lines in the same way.
        """
        return "\n".join(
            line
            for line in self.git(
                "show", "--format=", "--unified=0", commit
            ).splitlines()
            if line[:1] in "+-"
        )

    def changed_files(self, *, commit: str) -> Iterator[tuple[str, str]]:
        """
        :return: The path before and after of each Python file the commit changes.
        """
        for line in self.git(
            "diff-tree", "-r", "-M", "--no-commit-id", "--name-status", commit
        ).splitlines():
            status, *paths = line.split("\t")
            if status[0] in "MR" and paths[-1].endswith(".py"):
                yield paths[0], paths[-1]


@dataclass(frozen=True, kw_only=True)
class ManualEdit:
    """
    One edit of one commit.
    """

    pull_request_number: int
    """
    The pull request that holds the commit.
    """

    commit: str
    """
    The commit.
    """

    path: str
    """
    The file before the commit.
    """

    target: RuleTarget
    """
    That file.
    """

    edit: Edit
    """
    What was replaced.
    """

    @property
    def line(self) -> int:
        """
        The first line of the code replaced.
        """
        return self.target.module.positions[self.edit.before.node].start.line

    @cached_property
    def form(self) -> OpenEdit | None:
        """
        What way A makes of the edit alone.
        """
        forms = LearnedRewrites.from_edits(edits=[self.edit]).forms
        return forms[0] if forms else None

    def is_made_by(self, *, place: RulePlace) -> bool:
        """
        :return: Whether *place* is this edit, neither more nor less.
        """
        wider: Edit | None = self.edit
        while wider is not None:
            if wider.before.node is place.node:
                return wider.after == SyntaxShape.from_node(node=place.replacement)
            wider = wider.widened
        return False

    @property
    def record(self) -> dict[str, object]:
        """
        The edit as data.
        """
        return {
            "pull_request": self.pull_request_number,
            "commit": self.commit[:12],
            "path": self.path,
            "line": self.line,
            "before": self.edit.before.source,
            "after": self.edit.after.source,
        }


# %% groups


type Identity = tuple[str, str, tuple[str, ...]]
"""
The pattern, the rewrite and the imports of edits that are the same.
"""


def canonical(*, rewrite: Rewrite) -> Identity:
    """
    :return: The pattern and rewrite with holes numbered in the order they stand.
    """
    words = [
        shape.name
        for shape in (
            *rewrite.pattern.shape.descendants(),
            *rewrite.result.shape.descendants(),
        )
        if shape.name in rewrite.holes and shape.name != "OTHERS"
    ]
    numbered = Substitution(
        nodes={
            hole: (libcst.Name(f"HOLE_{number}"),)
            for number, hole in enumerate(dict.fromkeys(words), start=1)
        }
    )
    before, after = (
        SyntaxShape.from_node(node=template.shape.built(substitution=numbered)).source
        for template in (rewrite.pattern, rewrite.result)
    )
    return before, after, tuple(sorted(rewrite.imports))


def is_plain_rename(*, rewrite: Rewrite) -> bool:
    """
    :return: Whether only one dotted name takes the place of another, called or not.
    """
    before, after = rewrite.pattern.shape, rewrite.result.shape
    while before.kind is libcst.Call and after.kind is libcst.Call:
        if before.fields["args"] != after.fields["args"]:
            return False
        before, after = before.fields["func"], after.fields["func"]
    return before.dotted_name is not None and after.dotted_name is not None


def is_done_by_hand_written(*, edit: ManualEdit) -> bool:
    """
    :return: Whether one of the six fixers makes the edit.
    """
    return any(
        isinstance(place, RulePlace) and edit.is_made_by(place=place)
        for name in CHECKER_NAMES
        for place in HandWrittenPlaces.from_name(name=name, files=[]).places(
            target=edit.target
        )
    )


@dataclass(frozen=True, kw_only=True)
class ChangedFile:
    """
    One file one commit changed.
    """

    pull_request_number: int
    """
    The pull request that holds the commit.
    """

    commit: str
    """
    The commit.
    """

    old_path: str
    """
    The file before it.
    """

    new_path: str
    """
    The file after it.
    """

    def edits(self, *, repository: Repository) -> Iterator[ManualEdit]:
        """
        :return: Every small edit of the file.
        """
        path = Path(self.old_path)
        before, after = (
            libcst.parse_module(repository.git("show", f"{commit}:{name}"))
            for commit, name in (
                (f"{self.commit}^", self.old_path),
                (self.commit, self.new_path),
            )
        )
        target = RuleTarget.from_module(module=before, path=path)
        versions = CodeVersions(
            before=target.names,
            after=ModuleNames(shape=SyntaxShape.from_node(node=after), path=path),
        )
        for edit in versions.edits():
            if edit.size <= MOST_NODES:
                yield ManualEdit(
                    pull_request_number=self.pull_request_number,
                    commit=self.commit,
                    path=self.old_path,
                    target=target,
                    edit=edit,
                )


def files_of(*, repository: Repository) -> Iterator[ChangedFile]:
    """
    :return: Every Python file each commit of the pull requests changed.
    """
    for number, commit in repository.commits():
        for old_path, new_path in repository.changed_files(commit=commit):
            if not SKIPPED_PARTS.intersection(Path(old_path).parts):
                yield ChangedFile(
                    pull_request_number=number,
                    commit=commit,
                    old_path=old_path,
                    new_path=new_path,
                )


def later_outcome(*, rule: RewriteRule, edit: ManualEdit) -> str:
    """
    :return: What *rule* does where the edit was made, in the file before it.
    """
    findings = rule.findings(target=edit.target)
    line = edit.line
    for place in findings.places:
        if edit.is_made_by(place=place):
            return "made"
    if any(place.location.start.line == line for place in findings.places):
        return "otherwise"
    if any(place.location.start.line == line for place in findings.undecided):
        return "refused"
    return "not found"


if __name__ == "__main__":
    clone, output = Repository(root=Path(sys.argv[1])), Path(sys.argv[2])
    left_out: Counter[str] = Counter()
    renames: set[Identity] = set()
    found_in: dict[Identity, list[tuple[ChangedFile, int]]] = defaultdict(list)
    read = 0
    for changed_file in files_of(repository=clone):
        for position, manual_edit in enumerate(changed_file.edits(repository=clone)):
            read += 1
            if manual_edit.form is None:
                left_out["edits with names nothing explains"] += 1
                continue
            identity = canonical(rewrite=manual_edit.form.rewrite)
            found_in[identity].append((changed_file, position))
            if is_plain_rename(rewrite=manual_edit.form.rewrite):
                renames.add(identity)
    records = []
    for identity, places in found_in.items():
        mined_count = sum(file.pull_request_number in MINED for file, _ in places)
        if mined_count < FEWEST_EDITS:
            continue
        if identity in renames:
            left_out["groups that are plain renames"] += 1
            continue
        first, second, *later = (
            list(file.edits(repository=clone))[position] for file, position in places
        )
        if is_done_by_hand_written(edit=first):
            left_out["groups a hand-written fixer makes"] += 1
            continue
        learned = LearnedRewrites.from_edits(edits=[first.edit, second.edit])
        group_name = f"group-{len(records) + 1:02}"
        TextFile(path=output / f"{group_name}.py").write(
            text=RuleSource(rule=learned.rule, correction_count=2).text
        )
        records.append(
            {
                "name": group_name,
                "pattern": identity[0],
                "rewrite": identity[1],
                "imports": identity[2],
                "learned_from": [first.record, second.record],
                "later": [
                    edit.record
                    | {"outcome": later_outcome(rule=learned.rule, edit=edit)}
                    for edit in later
                ],
            }
        )
    TextFile(path=output / "groups.json").write(
        text=json.dumps(
            {"edits_read": read, "left_out": left_out, "groups": records}, indent=1
        )
    )
