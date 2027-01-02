"""
Tests for basstler.plan_site.answer_folder: where a person's answers may not be kept.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.git_option import GitOption
from basstler.git_subcommand import GitSubcommand, RemoteAction
from basstler.github.repository import Repository
from basstler.plan_site.answer_folder import AnswerFolderCheck
from basstler.plan_site.exceptions import AnswerFolderRefused

from basstler.recommender.answer_store import AnswerStore

from basstler_testing.github.visibility_client import visibility_client

# %% a checkout and what GitHub says of it


def public_repository() -> Repository:
    """
    :return: A repository everybody can read.
    """
    return Repository(owner="acme", name="widgets")


def private_repository() -> Repository:
    """
    :return: A repository only its members can read.
    """
    return Repository(owner="acme", name="ledger")


def checkout_of(*addresses: str, directory: Path) -> Path:
    """
    :param addresses: Where each remote points.
    :param directory: Where to make the checkout.
    :return: The checkout.
    """
    directory.mkdir()
    git = GitCommandRunner(working_directory=directory)
    git.run(GitSubcommand.INITIALIZE)
    for position, address in enumerate(addresses):
        git.run(GitSubcommand.REMOTE, RemoteAction.ADD, f"remote-{position}", address)
    return directory


def check_of(folder: Path) -> AnswerFolderCheck:
    """
    :param folder: A folder.
    :return: The check of the log in it, asking a stand-in for GitHub.
    """
    return AnswerFolderCheck(
        log_path=AnswerStore(folder=folder).log_path,
        github=visibility_client(
            public=(public_repository(),), private=(private_repository(),)
        ),
    )


# %% the check


@pytest.mark.parametrize(
    ("addresses", "public"),
    [
        (("https://github.com/acme/widgets.git",), public_repository()),
        (("git@github.com:acme/widgets.git",), public_repository()),
        (
            ("https://github.com/acme/ledger", "https://github.com/acme/widgets"),
            public_repository(),
        ),
        (("https://github.com/acme/nobody-can-read",), None),
        (("https://git.example/acme/ledger",), None),
        ((), None),
    ],
    ids=[
        "public",
        "public, over SSH",
        "private with a public remote",
        "not readable",
        "not on GitHub",
        "no remote",
    ],
)
def test_a_folder_in_a_checkout_others_may_read_is_refused(
    addresses: tuple[str, ...], public: Repository | None, tmp_path: Path
):
    """
    So is one whose repository nobody can say is private.
    """
    checkout = checkout_of(*addresses, directory=tmp_path / "checkout")
    folder = checkout / "deep" / "answers"

    with pytest.raises(AnswerFolderRefused) as refused:
        check_of(folder).refuse_folder_others_may_read()

    assert (refused.value.checkout, refused.value.public_repository) == (
        checkout.resolve(),
        public,
    )


@pytest.mark.parametrize(
    "address",
    ["https://github.com/acme/ledger.git", "ssh://git@github.com/acme/ledger"],
)
def test_a_folder_in_a_checkout_of_a_private_repository_is_taken(
    address: str, tmp_path: Path
):
    """
    Only its members can read what it holds.
    """
    checkout = checkout_of(address, directory=tmp_path / "checkout")

    check_of(checkout / "answers").refuse_folder_others_may_read()


def test_a_folder_outside_any_checkout_is_taken(tmp_path: Path):
    """
    Without asking GitHub anything.
    """
    check = check_of(tmp_path / "answers")

    check.refuse_folder_others_may_read()

    assert check.checkout is None


def test_a_link_into_a_public_checkout_is_refused(tmp_path: Path):
    """
    The answers would lie where the link leads.
    """
    checkout = checkout_of(
        "https://github.com/acme/widgets", directory=tmp_path / "checkout"
    )
    link = tmp_path / "answers"
    link.symlink_to(checkout, target_is_directory=True)

    with pytest.raises(AnswerFolderRefused):
        check_of(link).refuse_folder_others_may_read()


def test_a_log_that_leads_out_of_a_public_checkout_is_taken(tmp_path: Path):
    """
    Its answers never lie in the checkout.
    """
    checkout = checkout_of(
        "https://github.com/acme/widgets", directory=tmp_path / "checkout"
    )
    check = check_of(checkout)
    check.log_path.symlink_to(tmp_path / "answers.json")

    check.refuse_folder_others_may_read()

    assert check.checkout is None


def test_a_bare_repository_is_refused_as_a_checkout_is(tmp_path: Path):
    """
    Whoever may fetch from it may often read its folder too.
    """
    bare = tmp_path / "widgets.git"
    bare.mkdir()
    GitCommandRunner(working_directory=bare).run(
        GitSubcommand.INITIALIZE, GitOption.BARE
    )

    with pytest.raises(AnswerFolderRefused) as refused:
        check_of(bare / "answers").refuse_folder_others_may_read()

    assert refused.value.checkout == bare.resolve()
