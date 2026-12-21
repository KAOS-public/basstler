"""
The sample project's commits and catalogues.
"""

from __future__ import annotations

import pytest

from basstler.code_catalogue.catalogue import CommitCatalogueReader
from basstler.git.commit_tree import CommitTree

from .samples import CatalogueLookup, SampleCommits


@pytest.fixture(scope="session")
def commits(tmp_path_factory: pytest.TempPathFactory) -> SampleCommits:
    """
    :return: The sample project's two versions, committed.
    """
    return SampleCommits.create(tmp_path_factory.mktemp("sample-project"))


@pytest.fixture(scope="session")
def base(commits: SampleCommits) -> CatalogueLookup:
    """
    :return: The catalogue of the base version.
    """
    return CatalogueLookup(
        CommitCatalogueReader(CommitTree(commits.git, commits.base)).catalogue()
    )


@pytest.fixture(scope="session")
def head(commits: SampleCommits) -> CatalogueLookup:
    """
    :return: The catalogue of the head version.
    """
    return CatalogueLookup(
        CommitCatalogueReader(CommitTree(commits.git, commits.head)).catalogue()
    )
