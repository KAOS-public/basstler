"""
Writing a row of parts, and saying what of its description no longer fits.
"""

from __future__ import annotations

import subprocess
from pathlib import Path, PurePosixPath

import pytest
from cut_description import CutDescription, PlacementKind
from file_cut import FileCut
from row import Checkout, Row
from samples import GreetingSample

from basstler.text_file import TextFile

MODULE = PurePosixPath("words/greeting.py")
"""
Where the sample's module is in the checkout.
"""


# %% the sample, committed


@pytest.fixture
def row(tmp_path: Path) -> Row:
    """
    :return: The sample's change between two commits of a new checkout.
    """
    checkout = Checkout(directory=tmp_path)
    checkout.git("init", "--quiet")
    checkout.git("config", "user.name", "Somebody")
    checkout.git("config", "user.email", "somebody@example.com")
    (tmp_path / MODULE.parent).mkdir()
    commits: list[str] = []
    for version in (GreetingSample.BASE, GreetingSample.HEAD):
        TextFile(path=tmp_path / MODULE).write(text=version.text)
        checkout.git("add", ".")
        checkout.git("commit", "--quiet", "--message", version._name_)
        commits.append(checkout.line("rev-parse", "HEAD"))
    base, head = commits
    return Row(
        checkout=checkout,
        description=CutDescription.from_file(path=GreetingSample.CUT),
        base=base,
        head=head,
    )


# %% the parts


@pytest.mark.parametrize(
    ("part", "version"),
    [
        (0, GreetingSample.AFTER_FIRST_PART),
        (1, GreetingSample.AFTER_SECOND_PART),
        (2, GreetingSample.HEAD),
    ],
)
def test_each_part_leaves_the_module_with_only_what_it_brings(
    row: Row, part: int, version: GreetingSample
) -> None:
    """
    A module after a part holds that part's definitions, the imports they use and the
    stand-ins for lines still to come.
    """
    commit = list(row.written(parent=row.base))[part]
    assert row.text(commit=commit, path=MODULE.as_posix()) == version.text


def test_the_last_part_leaves_the_head_s_tree(row: Row) -> None:
    """
    The whole row holds exactly the change.
    """
    last = list(row.written(parent=row.base))[-1]
    assert row.checkout.line("rev-parse", f"{last}^{{tree}}") == (
        row.checkout.line("rev-parse", f"{row.head}^{{tree}}")
    )


def test_a_file_changing_only_its_imports_goes_into_its_file_s_part(row: Row) -> None:
    """
    No definition says which part such a file belongs to, so its path does.
    """
    cut = FileCut(
        path=MODULE.as_posix(),
        base_text=GreetingSample.BASE.text,
        head_text=GreetingSample.BASE.text.replace("import os", "import os\nimport re"),
        description=row.description,
    )
    assert cut.last_part == row.description.part_index(name="loud")


# %% what no longer fits


def test_a_description_s_entries_naming_nothing_are_listed(row: Row) -> None:
    """
    An entry whose text is gone and a place holding nothing changed are both told.
    """
    module = MODULE.as_posix()
    assert list(row.misfits()) == [
        f"text gone: {module}::greeting 'Ending.QUIET' None",
        f"nothing there: {module}::shouting of loud",
    ]


def test_a_file_no_part_names_goes_into_the_last_one(row: Row) -> None:
    """
    A changed file the description does not know is placed nowhere, and told.
    """
    placement = row.description.placement(path="elsewhere.txt", definition="")
    assert placement.kind == PlacementKind.NOWHERE
    assert placement.part_index == len(row.description.parts) - 1


def test_a_failing_git_command_is_an_error(row: Row) -> None:
    """
    A commit the checkout lacks stops the split.
    """
    with pytest.raises(subprocess.CalledProcessError):
        row.text(commit="missing", path=MODULE.as_posix())
