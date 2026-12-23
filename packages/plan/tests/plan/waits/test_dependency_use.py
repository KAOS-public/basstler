"""
Tests for :mod:`basstler.plan.waits.dependency_use`: what a later change took from an
earlier one.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.plan.waits.dependency_use import DependencyUse, MergedChange
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation

# %% the project the changes are made to


class ProjectState(StrEnum):
    """
    The states of the dataset's project, each the directory holding the files it writes.
    """

    STARTED = "started"
    """
    The project before either change.
    """

    ENGINE_ADDED = "engine-added"
    """
    The earlier change: a module with a class, and one more line of settings.
    """

    ENGINE_NAMED = "engine-named"
    """
    A new module that imports the class.
    """

    ENGINE_EXTENDED = "engine-extended"
    """
    The class with one more method.
    """

    ENGINE_REPLACED = "engine-replaced"
    """
    The settings with the earlier change's line rewritten.
    """

    SETTINGS_SHARED = "settings-shared"
    """
    The settings with a line rewritten that was there before the earlier change.
    """

    UNRELATED = "unrelated"
    """
    A new module that has nothing to do with the class.
    """

    @property
    def files(self) -> dict[str, str]:
        """
        The content of each file the state writes, by its path.
        """
        directory = DatasetLocation.DEPENDENCY_USE / self.value
        return {
            path.name: TextFile(path=path).read()
            for path in sorted(directory.iterdir())
            if path.is_file()
        }


def use_by(*, state: ProjectState, directory: Path) -> DependencyUse:
    """
    :param state: What the later change writes.
    :param directory: Where to build the project.
    :return: What it took from the change adding the engine.
    """
    git = GitCommandRunner(working_directory=directory)
    git.run("init", "--quiet")
    git.run("config", "user.name", "Test Author")
    git.run("config", "user.email", "author@example.com")
    commit = None
    commits = []
    for committed in (ProjectState.STARTED, ProjectState.ENGINE_ADDED, state):
        commit = git.commit_files(
            parent=commit, files=committed.files, message=committed.value
        )
        commits.append(commit)
    return DependencyUse.between(
        earlier=MergedChange(git=git, merge_commit=commits[1]),
        later=MergedChange(git=git, merge_commit=commits[2]),
    )


# %% the signs of a use


def test_naming_an_introduced_definition_is_a_use(tmp_path: Path):
    """
    A line that names the new class uses it, and its module.
    """
    use = use_by(state=ProjectState.ENGINE_NAMED, directory=tmp_path)
    assert use.names == ("Engine", "engine")


def test_adding_to_an_introduced_class_is_a_use(tmp_path: Path):
    """
    A method added to the new class changes that class.
    """
    use = use_by(state=ProjectState.ENGINE_EXTENDED, directory=tmp_path)
    assert use.definitions == ("engine.py:Engine",)


def test_rewriting_a_line_of_the_earlier_change_is_a_use(tmp_path: Path):
    """
    Lines are credited to the change that wrote them, in any kind of file.
    """
    use = use_by(state=ProjectState.ENGINE_REPLACED, directory=tmp_path)
    assert use.replaced_line_count == 1


@pytest.mark.parametrize(
    ("state", "is_direct", "is_absent"),
    [
        (ProjectState.ENGINE_NAMED, True, False),
        (ProjectState.ENGINE_EXTENDED, True, False),
        (ProjectState.ENGINE_REPLACED, True, False),
        (ProjectState.SETTINGS_SHARED, False, False),
        (ProjectState.UNRELATED, False, True),
    ],
)
def test_a_shared_file_alone_is_neither_a_use_nor_its_absence(
    state: ProjectState, is_direct: bool, is_absent: bool, tmp_path: Path
):
    """
    Each change is told to use the engine, to share a file with it, or neither.
    """
    use = use_by(state=state, directory=tmp_path)
    assert (use.is_direct, use.is_absent) == (is_direct, is_absent)
