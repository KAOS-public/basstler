"""
Functions taking plain values.
"""

from __future__ import annotations

from branch import Branch


def delete(
    branch: str | None,  # violation
) -> None:
    """
    Delete it.
    """
    print(branch)


def parse(branch: str) -> Branch:
    """
    Hand the text to the class.
    """
    return Branch(branch)


def announce(
    account: str,  # violation
    commit: str,
    branch_name: str,
    checkout: str,
) -> None:
    """
    Only a branch and an account have a class here, and a checkout is none of the
    concepts looked for.
    """
    print(account, commit, branch_name, checkout)
