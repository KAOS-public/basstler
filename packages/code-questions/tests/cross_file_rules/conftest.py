"""
The sample project the tests of the cross-file rules read.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.cross_file_rules.repository_code import RepositoryCode
from basstler.git.commands import GitCommandRunner

from basstler_testing.code_catalogue_sample import SampleCommits
from basstler_testing.constants.paths import CrossFileRulesSample


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """
    :return: A checkout of the sample project, committed.
    """
    git: GitCommandRunner = SampleCommits.empty_repository(tmp_path)
    files = SampleCommits.snippets_in(CrossFileRulesSample.BEFORE)
    commit = git.commit_files(None, files, "Garden")
    git.run("reset", "--hard", commit)
    return tmp_path


@pytest.fixture
def garden(checkout: Path) -> RepositoryCode:
    """
    :return: The sample project.
    """
    return RepositoryCode.at_revision(checkout, "HEAD")
