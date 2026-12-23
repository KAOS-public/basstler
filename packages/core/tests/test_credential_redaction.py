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


@pytest.mark.parametrize(
    ("address", "shown"),
    [
        (
            f"https://host.example/project?ref=main&access_token={SECRET}&page=2",
            "https://host.example/project?ref=main&access_token=***&page=2",
        ),
        (
            f"`https://host.example/project?Private-Token={SECRET}`",
            "`https://host.example/project?Private-Token=***`",
        ),
        (
            f"https://user:{SECRET}/end@host.example/project",
            "https://***@host.example/project",
        ),
        (
            f"https://user:{SECRET}@middle/end@host.example/project",
            "https://***@host.example/project",
        ),
        (f"user:{SECRET}@host.example:project", "***@host.example:project"),
        (f"'user:{SECRET}/end@host.example:project'", "'***@host.example:project'"),
    ],
)
def test_every_form_of_an_address_is_shown_redacted(address: str, shown: str):
    """
    What gives access is replaced and the rest of the address stays.
    """
    redaction = CredentialRedaction(known_credentials=(), replacement="***")
    assert redaction.redacted(text=f"cannot read {address} now") == (
        f"cannot read {shown} now"
    )


@pytest.mark.parametrize(
    "address",
    [
        "https://host.example:8443/owner/project",
        "https://host.example/owner/project@v1",
        "https://api.host.example/pulls?state=open&page=2",
        "git@host.example:owner/project",
        "git@host.example:owner/project@v1",
        "ssh://git@host.example:22/owner/project",
        "main:refs/heads/user@topic",
    ],
)
def test_an_address_without_a_credential_stays(address: str):
    """
    A port, a revision or an ordinary parameter is no credential.
    """
    assert CredentialRedaction(known_credentials=()).redacted(text=address) == address


@pytest.mark.parametrize(
    ("address", "runnable"),
    [
        (
            f"https://user:{SECRET}/end@host.example/project",
            "https://host.example/project",
        ),
        (f"user:{SECRET}@host.example:project", "host.example:project"),
    ],
)
def test_a_command_names_no_user_in_place_of_a_credential(address: str, runnable: str):
    """
    Whoever runs the command is asked for their own login.
    """
    assert CredentialRedaction(known_credentials=()).redacted_command(
        command=f"git fetch {address} main"
    ) == (f"git fetch {runnable} main")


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
