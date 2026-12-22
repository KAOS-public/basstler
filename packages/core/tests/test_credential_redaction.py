"""
Tests for :mod:`basstler.credential_redaction`: text shown to a user holds no
credential.
"""

from __future__ import annotations

import pytest

from basstler.credential_redaction import CredentialRedaction, GitHubTokenPrefix
from basstler.environment import GitHubCredentialVariable

SECRET = "a-secret-of-no-known-shape"
"""
A credential only the environment, or its place in a URL, tells apart from other text.
"""


@pytest.mark.parametrize(
    "url",
    [
        f"https://{SECRET}@github.com/owner/project",
        f"https://user:{SECRET}@github.com/owner/project",
        f"https://user:{SECRET}@with-an-at-sign@github.com/owner/project",
    ],
)
def test_the_credential_of_a_url_is_left_out_and_its_address_stays(url: str):
    """
    Whatever stands between a URL's scheme and its host is replaced.
    """
    redaction = CredentialRedaction(known_credentials=())
    assert redaction.redacted(text=f"cannot read {url}") == (
        f"cannot read https://{redaction.replacement}@github.com/owner/project"
    )


@pytest.mark.parametrize("prefix", GitHubTokenPrefix)
def test_a_github_token_is_left_out_wherever_it_stands(prefix: GitHubTokenPrefix):
    """
    A token GitHub issued is told by its prefix, whoever holds it.
    """
    redaction = CredentialRedaction(known_credentials=())
    assert redaction.redacted(text=f"Bearer {prefix}0aZ_9.b-C refused") == (
        f"Bearer {redaction.replacement} refused"
    )


@pytest.mark.parametrize("variable", GitHubCredentialVariable)
def test_the_value_of_every_credential_variable_is_left_out(
    monkeypatch: pytest.MonkeyPatch, variable: GitHubCredentialVariable
):
    """
    A token of no known shape is told by the variable holding it.
    """
    for other in GitHubCredentialVariable:
        monkeypatch.delenv(other, raising=False)
    monkeypatch.setenv(variable, SECRET)
    redaction = CredentialRedaction.from_environment()
    assert redaction.redacted(text=f"sent {SECRET}") == f"sent {redaction.replacement}"


def test_an_ssh_address_stays_as_it_is():
    """
    Its user name is the same for everybody, and a command naming it stays runnable.
    """
    text = "run `git fetch ssh://git@github.com/owner/project`"
    assert CredentialRedaction(known_credentials=()).redacted(text=text) == text


def test_a_value_too_short_to_be_a_token_leaves_text_as_it_is(
    monkeypatch: pytest.MonkeyPatch,
):
    """
    A placeholder in a credential variable is part of ordinary words.
    """
    for variable in GitHubCredentialVariable:
        monkeypatch.setenv(variable, "test")
    text = "the latest tests failed"
    assert CredentialRedaction.from_environment().redacted(text=text) == text


def test_a_credential_starting_with_another_is_left_out_whole(
    monkeypatch: pytest.MonkeyPatch,
):
    """
    Replacing the shorter one first would leave the end of the longer one.
    """
    longer = f"{SECRET}-and-its-end"
    monkeypatch.setenv(GitHubCredentialVariable.GH_TOKEN, SECRET)
    monkeypatch.setenv(GitHubCredentialVariable.GITHUB_TOKEN, longer)
    redaction = CredentialRedaction.from_environment()
    assert redaction.redacted(text=f"sent {longer}") == f"sent {redaction.replacement}"


def test_a_credential_read_with_a_line_break_is_left_out(
    monkeypatch: pytest.MonkeyPatch,
):
    """
    A variable set from a file often ends in a line break the text does not hold.
    """
    monkeypatch.setenv(GitHubCredentialVariable.GH_TOKEN, f"{SECRET}\n")
    redaction = CredentialRedaction.from_environment()
    assert redaction.redacted(text=f"sent {SECRET}") == f"sent {redaction.replacement}"


def test_text_without_a_credential_stays_as_it_is(monkeypatch: pytest.MonkeyPatch):
    """
    An address without a credential, and an empty variable, change nothing.
    """
    for variable in GitHubCredentialVariable:
        monkeypatch.setenv(variable, "")
    text = "GET https://github.com/owner/project failed: git@github.com refused"
    assert CredentialRedaction.from_environment().redacted(text=text) == text


@pytest.mark.parametrize(
    "address",
    [
        "ssh://git@github.com/owner/project",
        "ssh://git@github.com/owner/project@v1",
        "ssh://git@github.com, not user@example.com",
    ],
)
def test_the_ssh_user_alone_before_the_host_stays(address: str):
    """
    A later ``@``, past a slash or a space, is no part of who the address names.
    """
    assert CredentialRedaction(known_credentials=()).redacted(text=address) == address


def test_the_ssh_user_followed_by_more_before_the_host_is_replaced():
    """
    Only the user name on its own is the same for everybody.
    """
    redaction = CredentialRedaction(known_credentials=())
    assert redaction.redacted(
        text=f"https://git@{SECRET}@github.com/owner/project"
    ) == (f"https://{redaction.replacement}@github.com/owner/project")
