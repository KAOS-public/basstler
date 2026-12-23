"""
Functions taking plain values.
"""

from __future__ import annotations

from pathlib import Path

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


def read(
    notes_path: str,  # violation
) -> str:
    """
    Open the file it names.
    """
    return Path(notes_path).read_text(encoding="utf-8")


def join(url_path: str, branch_name: str) -> str:
    """
    A path of an address, and a name that says it is one.
    """
    return url_path + branch_name
