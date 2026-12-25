"""
Small projects before and after a change, compared by their own tests.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile
from basstler.own_tests.comparison import ComparisonResult, OwnTestComparison

SAMPLES = Path(__file__).with_name("samples")
"""
A directory for each sample, with the project before and after its change.
"""

collect_ignore = [SAMPLES.as_posix()]


# %% samples


@pytest.fixture
def compare_sample(tmp_path) -> Callable[..., ComparisonResult]:
    """
    Compares a sample's two versions by its own tests.
    """

    def compare(name: str, **settings: object) -> ComparisonResult:
        """
        :param settings: Fields of the comparison other than its defaults.
        """
        project = tmp_path / "sample"
        project.mkdir()
        git = GitCommandRunner(working_directory=project)
        git.run("init", "--quiet")
        commits = []
        for version in ("before", "after"):
            git.run("rm", "-r", "--quiet", "--ignore-unmatch", ".")
            shutil.copytree(
                SAMPLES / name / version,
                project,
                copy_function=shutil.copyfile,
                dirs_exist_ok=True,
            )
            git.run("add", "--all")
            git.run(
                *("-c", "user.name=Sample", "-c", "user.email=sample@example.com"),
                *("commit", "--quiet", "-m", version),
            )
            commits.append(git.commit_at(reference="HEAD"))
        return OwnTestComparison(
            git=git, title=name, base=commits[0], head=commits[1], **settings
        ).result(directory=tmp_path / "copies")

    return compare


@pytest.fixture
def allowed_labels() -> Callable[..., dict[str, list[str]]]:
    """
    Reads the labels each test of a sample may get.
    """
    return lambda name, file_name="expected.json": json.loads(
        TextFile(path=SAMPLES / name / file_name).read()
    )
