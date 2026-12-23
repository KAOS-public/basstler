"""
Cuts a large pull request into a row of parts, from any head on any base.

Run from the repository's root::

    .venv/bin/python experiments/split_large/split.py fit CUT BASE HEAD
    .venv/bin/python experiments/split_large/split.py build CUT BASE HEAD PARENT
"""

from __future__ import annotations

from pathlib import Path

from cyclopts import App

from cut_description import CutDescription
from row import Checkout, CommitSize, Row

app = App(help="Cut a large pull request into a row of parts.")
"""
The commands.
"""


def row_of(*, cut: Path, base: str, head: str, below: tuple[str, ...]) -> Row:
    """
    :param cut: The description's file.
    :param base: The commit the pull request is merged into.
    :param head: The pull request's head, or the tree of its merge.
    :param below: The head of each open pull request it stands on, lowest first.
    :return: The row.
    """
    return Row(
        checkout=Checkout(directory=Path.cwd()),
        description=CutDescription.from_file(path=cut),
        base=base,
        head=head,
        below=below,
    )


@app.command
def units(
    cut: Path, base: str, head: str, path: str = "", *, below: tuple[str, ...] = ()
) -> None:
    """
    List every changed unit with its size and the part it goes into.

    :param cut: The description's file.
    :param base: The commit the pull request is merged into.
    :param head: The pull request's head, or the tree of its merge.
    :param path: Only files whose path holds this.
    :param below: The head of each open pull request it stands on, lowest first.
    """
    row = row_of(cut=cut, base=base, head=head, below=below)
    for file in row.files:
        if path not in file.cut.path:
            continue
        for unit in file.cut.unit_changes:
            if unit.base != unit.head:
                print(
                    f"{unit.changed_line_count:5} "
                    f"{row.description.parts[unit.placement.part_index].name:20} "
                    f"{unit.kind:9} {file.cut.path}::{unit.name}"
                )


@app.command
def fit(cut: Path, base: str, head: str, *, below: tuple[str, ...] = ()) -> None:
    """
    Say how many changed lines the description names, and what no longer fits.

    :param cut: The description's file.
    :param base: The commit the pull request is merged into.
    :param head: The pull request's head, or the tree of its merge.
    :param below: The head of each open pull request it stands on, lowest first.
    """
    row = row_of(cut=cut, base=base, head=head, below=below)
    for misfit in row.misfits():
        print(misfit)
    counts = row.lines_by_kind()
    for kind, count in counts.most_common():
        print(f"{count:6} lines ({100 * count / counts.total():.1f} %) placed {kind}")


@app.command
def build(
    cut: Path, base: str, head: str, parent: str, *, below: tuple[str, ...] = ()
) -> None:
    """
    Write one commit a part, and print each one's name and size.

    :param cut: The description's file.
    :param base: The commit the pull request is merged into.
    :param head: The pull request's head, or the tree of its merge.
    :param parent: The commit the row stands on.
    :param below: The head of each open pull request it stands on, lowest first.
    """
    row = row_of(cut=cut, base=base, head=head, below=below)
    before = parent
    for part, commit in zip(row.parts, row.written(parent=parent), strict=True):
        size = CommitSize.between(checkout=row.checkout, base=before, head=commit)
        print(f"{commit[:12]} {size.read_lines:5} {part.name}: {part.title}")
        before = commit


if __name__ == "__main__":
    app()
