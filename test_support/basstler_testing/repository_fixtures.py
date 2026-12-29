"""
Fixtures of scratch repositories: a project with its notes remote, and a fork checkout.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from basstler.git.commands import TransientGitSetting

from basstler.git_vocabulary.configuration import GitConfigurationKey
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.fork_checkout import ForkCheckout
from basstler_testing.scratch_repository import ScratchRepository

# %% scratch repositories


@pytest.fixture
def scratch_repository(tmp_path: Path) -> ScratchRepository:
    """
    An initialized scratch project root and its bare notes remote, with nothing
    committed and no personal-notes branch published yet.

    :param tmp_path: pytest's per-test temporary directory.
    :return: The scratch repository.
    """
    return ScratchRepository.create(parent_directory=tmp_path)


@pytest.fixture(scope="session")
def fork_checkout_original(tmp_path_factory: pytest.TempPathFactory) -> ForkCheckout:
    """
    The checkout every :func:`fork_checkout` is a copy of, as building one starts dozens
    of git processes.

    .. warning:: Only to copy, never to change: the tests of a whole run share it.

    :param tmp_path_factory: Makes the directory it is built in.
    :return: The checkout.
    """
    return ForkCheckout.create(
        parent_directory=tmp_path_factory.mktemp("fork-checkout-original")
    )


@pytest.fixture
def fork_checkout(tmp_path: Path, fork_checkout_original: ForkCheckout) -> ForkCheckout:
    """
    A real fork checkout with both remotes wired to local bare repositories.

    :param tmp_path: pytest's per-test temporary directory.
    :param fork_checkout_original: The checkout to copy.
    :return: The checkout.
    """
    return fork_checkout_original.copy_into(parent_directory=tmp_path)


# %% a person's git settings


@pytest.fixture
def signed_commits_shown(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Have git sign every commit it makes and print a line about a commit's signature
    wherever it shows one, as a person who signs their commits may have it do.

    :param monkeypatch: Undoes the settings after the test.
    """
    for setting in (
        TransientGitSetting(key=GitConfigurationKey.SIGNED_COMMITS, value="true"),
        TransientGitSetting(key=GitConfigurationKey.SIGNING_FORMAT, value="openpgp"),
        TransientGitSetting(
            key=GitConfigurationKey.SIGNING_PROGRAM,
            value=DatasetLocation.SIGNER_STUB.value.as_posix(),
        ),
        TransientGitSetting(key=GitConfigurationKey.LOG_SHOWS_SIGNATURE, value="true"),
    ):
        for name, value in setting.variables(environment=os.environ).items():
            monkeypatch.setenv(name, value)
