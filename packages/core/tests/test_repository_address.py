"""
Tests for telling a repository's address from other text a file may hold.
"""

from __future__ import annotations

import pytest

from basstler.repository_address import RepositoryAddress

from basstler_testing.constants.notes import (
    KEPT_NOTES_PATH,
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
def test_a_pointer_is_followed_only_to_a_repositorys_address(
    text: str, names_a_repository: bool
) -> None:
    """
    The clone has no remote of that name.
    """
    address = RepositoryAddress(text=text)

    assert address.can_be_pointed_to(configured_url=None) is names_a_repository


@pytest.mark.parametrize(
    ("remote_name", "can_be_followed"),
    [
        (AddressOfNoRepository.MISSING_REMOTE, True),
        (AddressOfNoRepository.OPTION, False),
        (AddressOfNoRepository.SEVERAL_LINES, False),
    ],
)
def test_a_pointer_may_name_a_remote_the_clone_has(
    remote_name: str, can_be_followed: bool
) -> None:
    """
    But never by a text git could take for something else.
    """
    address = RepositoryAddress(text=remote_name)

    assert (
        address.can_be_pointed_to(configured_url=KEPT_NOTES_PATH.as_posix())
        is can_be_followed
    )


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
