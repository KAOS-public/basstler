"""
Tests for email_address.py: reading an email address out of the text a user types.
"""

from __future__ import annotations

import pytest

from basstler.email_address import EmailAddress
from basstler.exceptions import MalformedEmailAddressError

ADDRESS = EmailAddress(local_part="ada", domain="example.com")
"""
The address every well-formed text in these tests names.
"""

# %% parsing


def test_email_address_splits_text_into_local_part_and_domain():
    """
    Email address splits text into local part and domain.
    """
    assert EmailAddress.parse(text=f"{ADDRESS.local_part}@{ADDRESS.domain}") == ADDRESS


def test_email_address_round_trips_through_its_text():
    """
    Email address round trips through its text.
    """
    assert EmailAddress.parse(text=str(ADDRESS)) == ADDRESS


def test_email_address_keeps_an_at_sign_quoted_in_the_local_part():
    """
    Email address keeps an at sign quoted in the local part.
    """
    quoted = EmailAddress(local_part='"ada@home"', domain=ADDRESS.domain)
    assert EmailAddress.parse(text=str(quoted)) == quoted


@pytest.mark.parametrize("malformed", ["no-separator", "@no-local-part", "no-domain@"])
def test_email_address_rejects_text_that_is_not_local_part_at_domain(malformed: str):
    """
    Email address rejects text that is not local part at domain.
    """
    with pytest.raises(MalformedEmailAddressError):
        EmailAddress.parse(text=malformed)


@pytest.mark.parametrize(
    ("text", "well_formed"),
    [(str(ADDRESS), True), ("no-separator", False), ("no-domain@", False)],
)
def test_email_address_tells_well_formed_text_apart(text: str, well_formed: bool):
    """
    Email address tells well formed text apart.
    """
    assert EmailAddress.is_well_formed(text=text) is well_formed
