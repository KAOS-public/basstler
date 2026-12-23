"""
Fixtures of scratch repositories: a project with its notes remote, and a fork checkout.
"""

from __future__ import annotations

from pathlib import Path

import pytest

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
    The checkout every :func:`fork_checkout` is a copy of, as building one takes some
    sixty git processes.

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
