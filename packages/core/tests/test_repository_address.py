"""
Tests for telling a repository's address from other text a file may hold.
"""

from __future__ import annotations

import pytest

from basstler.repository_address import RepositoryAddress

from basstler_testing.constants.notes import (
    AddressOfAnotherRepository,
    AddressOfNoRepository,
    AddressOfTheProject,
    RepositoryAddressSample,
)

# %% the address


@pytest.mark.parametrize(
    ("text", "names_a_repository"),
    [
        *((sample, True) for sample in RepositoryAddressSample),
        *((sample, False) for sample in AddressOfNoRepository),
    ],
)
def test_only_a_repositorys_address_is_given_to_git(
    text: str, names_a_repository: bool
) -> None:
    """
    Anything else is text git was not meant to be handed.
    """
    assert RepositoryAddress(text=text).names_a_repository_to_git is names_a_repository


@pytest.mark.parametrize(
    ("text", "is_the_project"),
    [
        *((address, True) for address in AddressOfTheProject),
        *((address, False) for address in AddressOfAnotherRepository),
    ],
)
def test_one_repository_is_recognized_in_every_form_of_its_address(
    text: str, is_the_project: bool
) -> None:
    """
    By its host and its whole path there.
    """
    assert (
        RepositoryAddress(text=text).names_the_same_repository_as(
            other=RepositoryAddress(text=AddressOfTheProject.URL)
        )
        is is_the_project
    )
