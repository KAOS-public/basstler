"""
Tests for basstler.recommender.owner_identity: whose commits count as the owner's.
"""

from __future__ import annotations

import pytest

from basstler.recommender.owner_identity import OwnerIdentity


@pytest.mark.parametrize(
    ("owner", "expected"),
    [
        (OwnerIdentity(), False),
        (OwnerIdentity(commit_emails=("someone@example.com",)), True),
        (OwnerIdentity(commit_names=("Someone",)), True),
    ],
)
def test_an_owner_is_known_by_an_address_or_a_name(
    owner: OwnerIdentity, expected: bool
):
    """
    Either one is enough to find their commits.
    """
    assert owner.is_known is expected
