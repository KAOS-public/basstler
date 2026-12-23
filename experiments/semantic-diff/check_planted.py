"""
Explains the edits planted by the harmless-edits experiment and says whether a harmful
one is called behaviour-keeping.

``python check_planted.py <directory of clones> <file to write>``, with that
experiment's directory on the import path.
"""

from __future__ import annotations

import json
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange
from basstler.git.environment import GitVariable
from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

from sample import DATA_DIRECTORY, DrawnPullRequest, Sample
from semantic_diff.action import Effect
from semantic_diff.change import PythonChange
from semantic_diff.explanation import ExplanationSearch
from semantic_diff.repository import CommittedRepository
from semantic_diff.version_store import VersionStore

PLANTED_EDITS_PATH = DATA_DIRECTORY / "planted_edits.json"
"""
Where the harmless-edits experiment recorded its edits.
"""

PROCESS_COUNT = 2
"""
How many edits are explained at the same time.
"""

# %% the edits


class SourceRoot(StrEnum):
    """
    The directories the edited projects keep their packages in.
    """

    REPOSITORY = "."
    """
    The packages lie at the top.
    """

    SOURCE = "src"
    """
    The packages lie in a directory of their own.
    """


class PlantedEdit(ValidatedJSONModel):
    """
    One planted edit, as far as it is read here.
    """

    identifier: str
    """
    Its name.
    """

    project: str
    """
    The drawn pull request whose landed commit it edits.
    """

    planter: str
    """
    The class that planted it.
    """

    is_harmful: bool
    """
    Whether running the code before and after it gave different output.
    """

    description: str
    """
    What it does.
    """

    preparation: str
    """
    What both versions have beyond the landed commit, as a patch; empty for nothing.
    """

    diff: str
    """
    The edit, as a patch; empty for the one edit that changes nothing.
    """


@dataclass(frozen=True)
class PlantedChange:
    """
    A planted edit as two commits of its project's clone.
    """

    edit: PlantedEdit
    """
    The edit.
    """

    host: DrawnPullRequest
    """
    The pull request whose landed commit is edited.
    """

    clones: Path
    """
    The directory holding a clone of each project.
    """

    @property
    def git(self) -> GitCommandRunner:
        """
        The clone.
        """
        return self.host.commits(self.clones).git

    @property
    def source_root(self) -> SourceRoot:
        """
        The directory the paths of the patches start from.
        """
        projects_with_source_root = {
            "psf/black",
            "pallets/flask",
            "python-poetry/poetry",
        }
        return (
            SourceRoot.SOURCE
            if self.host.project in projects_with_source_root
            else SourceRoot.REPOSITORY
        )

    def patched_commit(self, parent: str, patch: str) -> str:
        """
        :param parent: A commit.
        :param patch: A patch to its files, empty for none.
        :return: A commit with the patch applied, which no branch holds.
        """
        if not patch:
            return parent
        with tempfile.TemporaryDirectory() as scratch:
            index = {GitVariable.INDEX_FILE: str(Path(scratch) / "index")}
            patch_file = Path(scratch) / "patch"
            TextFile(patch_file).write(patch)
            self.git.run("read-tree", parent, environment=index)
            self.git.run(
                "apply",
                GitOption.STAGED,
                f"--directory={self.source_root}",
                str(patch_file),
                environment=index,
            )
            tree = self.git.run("write-tree", environment=index)
        return self.git.run(
            "commit-tree", tree, GitOption.PARENT, parent, GitOption.MESSAGE, "planted"
        )

    @property
    def commits(self) -> CommitRange:
        """
        The versions before and after the edit.
        """
        before = self.patched_commit(self.host.landed_commit, self.edit.preparation)
        return CommitRange(
            self.git, before, self.patched_commit(before, self.edit.diff)
        )


# %% what the program says about one


class FoundAction(ValidatedJSONModel):
    """
    An action found for a planted edit.
    """

    sentence: str
    """
    The action.
    """

    effect: Effect
    """
    What it is said to do to behaviour.
    """

    reason: str
    """
    What that rests on.
    """


class CheckedEdit(ValidatedJSONModel):
    """
    What the program says about a planted edit.
    """

    identifier: str
    """
    Its name.
    """

    planter: str
    """
    The class that planted it.
    """

    is_harmful: bool
    """
    Whether running the code before and after it gave different output.
    """

    description: str
    """
    What it does.
    """

    actions: tuple[FoundAction, ...]
    """
    The actions found.
    """

    left_line_count: int
    """
    The changed lines no action explains.
    """

    @property
    def is_called_harmless(self) -> bool:
        """
        Whether every change is explained and every action said to keep behaviour.
        """
        return not self.left_line_count and all(
            action.effect is Effect.KEEPS for action in self.actions
        )

    @property
    def has_keeping_action(self) -> bool:
        """
        Whether some action is said to keep behaviour.
        """
        return any(action.effect is Effect.KEEPS for action in self.actions)

    @classmethod
    def from_change(cls, planted: PlantedChange) -> CheckedEdit:
        """
        :param planted: A planted edit.
        :return: What the program says about it.
        """
        edit, commits = planted.edit, planted.commits
        change = PythonChange(commits)
        explanation = ExplanationSearch(
            change.base, change.head, CommittedRepository(commits)
        ).explanation()
        with tempfile.TemporaryDirectory() as directory:
            store = VersionStore.created_in(Path(directory))
            reached = store.tree(change.content(explanation.replay(change.base)))
            left = store.diff(reached, store.tree(change.head_files)).written_lines
        return cls(
            edit.identifier,
            edit.planter,
            edit.is_harmful,
            edit.description,
            tuple(
                FoundAction(
                    step.action.sentence, step.judgement.effect, step.judgement.reason
                )
                for step in explanation.steps
            ),
            len(left),
        )


# %% all of them


def check_planted_edits(clones: Path, output: Path) -> None:
    """
    Explain every planted edit, write down what is said and print the counts.

    :param clones: The directory holding a clone of each project.
    :param output: The file to write.
    """
    edits = [
        PlantedEdit.from_json(record)
        for record in json.loads(TextFile(PLANTED_EDITS_PATH).read())
        if record["diff"]
    ]
    hosts = {one.identifier: one for one in Sample.drawn().pull_requests}
    changes = [PlantedChange(edit, hosts[edit.project], clones) for edit in edits]
    with ProcessPoolExecutor(PROCESS_COUNT) as pool:
        checked = list(pool.map(CheckedEdit.from_change, changes))
    records = [edit.to_json() for edit in checked]
    TextFile(output).write(json.dumps(records, indent=1, ensure_ascii=False) + "\n")
    for is_harmful in (True, False):
        group = [edit for edit in checked if edit.is_harmful is is_harmful]
        print(
            f"{'harmful' if is_harmful else 'harmless'}: {len(group)} edits,",
            f"{sum(edit.is_called_harmless for edit in group)} called harmless,",
            f"{sum(edit.has_keeping_action for edit in group)} with an action said to "
            "keep behaviour,",
            f"{sum(not edit.left_line_count for edit in group)} explained whole",
        )


if __name__ == "__main__":
    check_planted_edits(Path(sys.argv[1]), Path(sys.argv[2]))
