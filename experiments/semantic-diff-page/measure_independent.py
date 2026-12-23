"""
Runs the variants on the edits another experiment planted in seven real projects.

``git show 072d34c25:experiments/harmless_edits/data/planted_edits.json`` gives the edits
and ``.../sample.json`` the commits; each project is a clone named as in the edits, with
its landed commit checked out. The clones get new commits.
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path, PurePosixPath

from cyclopts import App

from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange
from basstler.json_model import ValidatedJSONModel
from basstler.semantic_diff.comparison import CommitComparison
from basstler.text_file import TextFile
from measure import VariantName
from variants import (
    CompiledCodeVariant,
    GitDiffVariant,
    LeftInFile,
    ReviewTriageVariant,
    Variant,
)

LEFT_OUT = "E102"
"""
The edit its own experiment leaves out, as it turned out empty.
"""

REVIEW_TRIAGE_ENDS_WITH_AN_ERROR = "psf__black-5161"
"""
The project the review triage's provers cannot read, on which only the others are run.
"""

SOURCE_DIRECTORIES = {
    "psf__black-5161": "src",
    "pallets__flask-5812": "src",
    "python-poetry__poetry-10694": "src",
}
"""
The directory the edits' paths start in, where it is not the project's own.
"""

# %% one edit


@dataclass(frozen=True)
class NormalFormVariant(Variant):
    """
    The page's own way.
    """

    def files_left(self) -> Iterator[LeftInFile]:
        changes = self.changes
        found: dict[PurePosixPath, LeftInFile] = defaultdict(
            lambda: LeftInFile(PurePosixPath())
        )
        for file in CommitComparison.between(
            changes.git, changes.base_commit, changes.head_commit
        ).files:
            for unit in file.units:
                for source, lines, is_base in (
                    (unit.base, unit.left.base, True),
                    (unit.head, unit.left.head, False),
                ):
                    if source is None:
                        continue
                    left = found[source.file]
                    texts = left.base if is_base else left.head
                    for line in lines:
                        texts[line] = source.code_lines[line - source.lines.first]
        for path, left in found.items():
            yield LeftInFile(path, left.base, left.head)


VARIANTS = {
    "git's diff": GitDiffVariant,
    VariantName.REVIEW_TRIAGE: ReviewTriageVariant,
    VariantName.NORMAL_FORM: NormalFormVariant,
    VariantName.COMPILED_CODE: CompiledCodeVariant,
}
"""
Each variant, and git's diff without whitespace changes beside them.
"""


class IndependentEdit(ValidatedJSONModel):
    """
    One edit of the other experiment, as far as it is read here.
    """

    identifier: str
    """
    Its name.
    """

    project: str
    """
    The project it is planted in.
    """

    planter: str
    """
    Its kind.
    """

    is_harmful: bool
    """
    Whether running code showed another behaviour.
    """

    preparation: str
    """
    What both versions get first, as a diff.
    """

    diff: str
    """
    The edit, as a diff.
    """


@dataclass(frozen=True)
class EditRun:
    """
    One edit made in its project.
    """

    edit: IndependentEdit
    """
    The edit.
    """

    projects: Path
    """
    The directory of the clones.
    """

    @cached_property
    def git(self) -> GitCommandRunner:
        """
        Runs git in the project.
        """
        return GitCommandRunner(self.projects / self.edit.project)

    def committed(self, parent: str, diff: str) -> str:
        """
        :param parent: The commit to start from.
        :param diff: What to change, empty for nothing.
        :return: The new commit.
        """
        self.git.run("read-tree", "--reset", parent)
        if diff:
            directory = SOURCE_DIRECTORIES.get(self.edit.project, "")
            arguments = ("apply", "--cached", f"--directory={directory}", "-")
            self.git.attempt(*arguments, standard_input=diff).raise_if_failed()
        tree = self.git.run("write-tree")
        return self.git.run(
            *("-c", "user.name=Edit", "-c", "user.email=edit@example.com"),
            *("commit-tree", tree, "-p", parent, "-m", self.edit.identifier),
        )

    @cached_property
    def changes(self) -> CommitRange:
        """
        The project before the edit and after it.
        """
        before = self.committed("HEAD", self.edit.preparation)
        return CommitRange(self.git, before, self.committed(before, self.edit.diff))

    def lines_left(self, names: Collection[str]) -> dict[str, list[str]]:
        """
        :param names: The variants to run.
        :return: The lines each leaves to read.
        """
        return {
            name: [
                f"{mark} {text.strip()}"
                for file in variant(self.changes).files_left()
                for mark, lines in (("-", file.base), ("+", file.head))
                for _, text in sorted(lines.items())
            ]
            for name, variant in VARIANTS.items()
            if name in names
            and (
                name != VariantName.REVIEW_TRIAGE
                or self.edit.project != REVIEW_TRIAGE_ENDS_WITH_AN_ERROR
            )
        }


# %% what comes out


class EditOutcome(ValidatedJSONModel):
    """
    What each variant leaves of one edit.
    """

    identifier: str
    """
    The edit.
    """

    planter: str
    """
    Its kind.
    """

    is_harmful: bool
    """
    Whether it changes behaviour.
    """

    lines_left: dict[str, list[str]]
    """
    The lines each variant leaves to read.
    """


@dataclass(frozen=True)
class OutcomeSummary:
    """
    The outcomes, counted.
    """

    outcomes: tuple[EditOutcome, ...]
    """
    The outcomes.
    """

    @staticmethod
    def kinds(outcomes: Iterable[EditOutcome]) -> Counter[tuple[bool, str]]:
        """
        :param outcomes: Some outcomes.
        :return: How many of them each kind has.
        """
        return Counter((found.is_harmful, found.planter) for found in outcomes)

    def lines(self) -> Iterator[str]:
        """
        :return: For each variant, how many edits have no line left, by kind.
        """
        for name in VARIANTS:
            outcomes = [found for found in self.outcomes if name in found.lines_left]
            if not outcomes:
                continue
            kinds = self.kinds(outcomes)
            same = self.kinds(
                [found for found in outcomes if not found.lines_left[name]]
            )
            for is_harmful, title in (
                (True, "harmful edits called the same"),
                (False, "harmless edits proven"),
            ):
                every = sum(n for (harm, _), n in kinds.items() if harm is is_harmful)
                count = sum(n for (harm, _), n in same.items() if harm is is_harmful)
                yield f"{name}: {count} of {every} {title}"
                for (harm, kind), number in sorted(kinds.items()):
                    if harm is is_harmful and (same[harm, kind] or not is_harmful):
                        yield f"    {kind}: {same[harm, kind]} of {number}"


# %% the command

app = App(help=__doc__)
"""
The measure's commands.
"""


@app.default
def measure_independent(
    edits: Path,
    projects: Path,
    output: Path,
    *,
    only: tuple[str, ...] = (),
    variant: tuple[str, ...] = tuple(VARIANTS),
) -> None:
    """
    Run every edit once; write each outcome as JSON and the counts as text beside it.

    :param edits: The planted edits.
    :param projects: The directory of the clones.
    :param output: The JSON file to write.
    :param only: The projects to run, all when none is given.
    :param variant: The variants to run.
    """
    outcomes: list[EditOutcome] = []
    for record in json.loads(TextFile(edits).read()):
        edit = IndependentEdit.from_json(
            {name: record[name] for name in IndependentEdit.__dataclass_fields__}
        )
        if edit.identifier == LEFT_OUT or (only and edit.project not in only):
            continue
        left = EditRun(edit, projects).lines_left(variant)
        outcomes.append(
            EditOutcome(edit.identifier, edit.planter, edit.is_harmful, left)
        )
        sys.stdout.write(f"{edit.identifier} {edit.planter} done\n")
        sys.stdout.flush()
    written = json.dumps([outcome.to_json() for outcome in outcomes], indent=1)
    TextFile(output).write(f"{written}\n")
    summary = "\n".join(OutcomeSummary(tuple(outcomes)).lines())
    TextFile(output.with_suffix(".txt")).write(f"{summary}\n")


if __name__ == "__main__":
    app()
