"""
Tests for :mod:`basstler.plan_site.unnamed_repositories`: which names a build's log
holds.
"""

from __future__ import annotations

import logging

import pytest

from basstler.github.repository import Repository
from basstler.plan_site.unnamed_repositories import (
    UnnamedRepositories,
    UnnamedRepositoriesFilter,
)
from basstler.standard_streams import StandardStreamHandler

# %% one line of the log


@pytest.fixture
def unnamed_repositories() -> UnnamedRepositories:
    """
    One repository not to be named.
    """
    return UnnamedRepositories(repositories={Repository(owner="acme", name="secret")})


@pytest.fixture
def logger() -> logging.Logger:
    """
    A logger of the package, writing to the standard streams.
    """
    return StandardStreamHandler.logger_for(
        module_name=UnnamedRepositoriesFilter.__module__
    )


@pytest.mark.parametrize(
    ("line", "before", "after"),
    [
        ("cannot read acme/secret.", "cannot read ", "."),
        ("cannot read acme/secret#7", "cannot read ", "#7"),
        ("cannot read Acme/Secret", "cannot read ", ""),
        ("GET /repos/acme/secret/pulls/7 failed", "GET /repos/", "/pulls/7 failed"),
        (
            "https://api.github.com/repos/acme/secret: 404",
            "https://api.github.com/repos/",
            ": 404",
        ),
        ("https://github.com/acme/secret.git", "https://github.com/", ""),
    ],
)
def test_a_fixed_wording_stands_in_for_the_name(
    line: str,
    before: str,
    after: str,
    unnamed_repositories: UnnamedRepositories,
    logger: logging.Logger,
    capsys: pytest.CaptureFixture,
):
    """
    The rest of the line is logged as it is.
    """
    logger.warning(line)
    assert capsys.readouterr().err == f"{line}\n"

    with UnnamedRepositoriesFilter(unnamed_repositories=unnamed_repositories):
        logger.warning(line)

    wording = UnnamedRepositories.wording
    assert capsys.readouterr().err == f"{before}{wording}{after}\n"


@pytest.mark.parametrize(
    "line",
    [
        "cannot read acme/secret-tools",
        "cannot read acme/secret.tools",
        "cannot read big-acme/secret",
        "GET /repos/acme/secret-tools/pulls/7 failed",
        "GET /repos/big-acme/secret/pulls/7 failed",
    ],
)
def test_a_name_that_only_contains_it_is_logged(
    line: str,
    unnamed_repositories: UnnamedRepositories,
    logger: logging.Logger,
    capsys: pytest.CaptureFixture,
):
    """
    It is another repository's.
    """
    with UnnamedRepositoriesFilter(unnamed_repositories=unnamed_repositories):
        logger.warning(line)

    assert capsys.readouterr().err == f"{line}\n"
