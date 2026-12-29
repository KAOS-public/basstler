"""
Tests of the keys git keeps a setting under for each name.
"""

from __future__ import annotations

import pytest

from basstler.git_vocabulary.configuration import NamedConfigurationKey

# %% the key of one name


@pytest.mark.parametrize(
    ("setting", "name", "key"),
    [
        (NamedConfigurationKey.REMOTE_URL, "origin", "remote.origin.url"),
        (NamedConfigurationKey.BRANCH_REMOTE, "a/{b}.c", "branch.a/{b}.c.remote"),
    ],
)
def test_a_key_holds_the_name_as_it_is_written(
    setting: NamedConfigurationKey, name: str, key: str
):
    """
    The name stands in the key unchanged, whatever characters it holds.
    """
    assert setting.key(name=name) == key
