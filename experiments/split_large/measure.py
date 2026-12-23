"""
Measures a cut and a row, and recomputes every number of the report from what was measured.

Run from the repository's root::

    .venv/bin/python experiments/split_large/measure.py heads CUT BASE HEADS_FILE COMMIT...
    .venv/bin/python experiments/split_large/measure.py parts CUT BASE HEAD PARTS_FILE --below BELOW
    .venv/bin/python experiments/split_large/measure.py report
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import asdict
from functools import cached_property
from pathlib import Path

from cyclopts import App

from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile
from cut_description import Judgement, PlacementKind
from row import CommitSize, FileKind
from split import row_of

app = App(help="Measure a cut and a row of parts.")
"""
The commands.
"""

DATA = Path(__file__).parent / "data"
"""
Where the measurements are kept.
"""


# %% what is kept of a measurement


class HeadFit(ValidatedJSONModel):
    """
    How the description fits one head of the pull request.
    """

    head: str
    """
    The head's commit.
    """

    title: str
    """
    The first line of its message.
    """

    by_hand: int
    """
    The changed lines a rule for a definition or for lines names.
    """

    by_file: int
    """
    The changed lines a rule for a file names.
    """

    by_use: int
    """
    The import lines, which follow the code using them.
    """

    nowhere: int
    """
    The changed lines nothing names.
    """

    @property
    def total(self) -> int:
        """
        Every changed line.
        """
        return self.by_hand + self.by_file + self.by_use + self.nowhere

    @property
    def placed_share(self) -> float:
        """
        The share a rule names, imports counted as not named.
        """
        return (self.by_hand + self.by_file) / self.total

    @property
    def by_hand_share(self) -> float:
        """
        The share named by hand among the lines no rule for a file names, imports
        left out.
        """
        return self.by_hand / (self.by_hand + self.nowhere)

    @property
    def by_hand_share_with_imports(self) -> float:
        """
        The same share with every import counted as not named.
        """
        return self.by_hand / (self.total - self.by_file)


class MeasuredPart(ValidatedJSONModel):
    """
    What one part of the row holds.
    """

    name: str
    """
    The part's short name.
    """

    title: str
    """
    Its title.
    """

    judgement: Judgement
    """
    What it asks of its reader.
    """

    code: int
    """
    The changed lines of source, templates and configuration.
    """

    tests: int
    """
    The changed lines of tests.
    """

    data: int
    """
    The changed lines of test data.
    """

    added: int
    """
    The lines it adds, without test data.
    """

    @property
    def read_lines(self) -> int:
        """
        The changed lines without test data.
        """
        return self.code + self.tests

    @property
    def minutes(self) -> int:
        """
        The estimated minutes to read it: ten lines a minute for deciding code, twenty
        for all else, one minute when it needs no judgement.
        """
        if self.judgement is Judgement.NONE:
            return 1
        code_speed = 10 if self.judgement is Judgement.DECIDE else 20
        return max(1, round(self.code / code_speed + self.tests / 20))


class MeasuredRow(ValidatedJSONModel):
    """
    A whole row beside the change it is cut from.
    """

    head: str
    """
    The tree the row has to end at.
    """

    last_tree: str
    """
    The tree it ends at.
    """

    whole: int
    """
    The changed lines of the whole change, without test data.
    """

    whole_with_data: int
    """
    The same with test data.
    """

    whole_added: int
    """
    The lines the whole change adds, without test data.
    """

    parts: tuple[MeasuredPart, ...]
    """
    The parts, in order.
    """

    @property
    def temporary_lines(self) -> int:
        """
        The lines a part adds and a later one takes away again.
        """
        return sum(part.added for part in self.parts) - self.whole_added

    @property
    def twice_read_lines(self) -> int:
        """
        The changed lines a reader of the row meets more than a reader of the whole.
        """
        return sum(part.read_lines for part in self.parts) - self.whole

    @property
    def deciding_lines(self) -> int:
        """
        The changed lines of the parts that carry a decision.
        """
        return sum(
            part.read_lines for part in self.parts if part.judgement is Judgement.DECIDE
        )


class KeptCheck(ValidatedJSONModel):
    """
    One check of one part, as ``check_row.py`` records it.
    """

    commit: str
    """
    The part's commit.
    """

    title: str
    """
    The part's title.
    """

    check: str
    """
    The check.
    """

    subject: str
    """
    The package whose tests ran.
    """

    passed: bool
    """
    Whether it passed.
    """

    seconds: float
    """
    How long it took.
    """

    last_line: str
    """
    The last line it printed.
    """


class CheckedRow(ValidatedJSONModel):
    """
    Every check of a row.
    """

    checks: tuple[KeptCheck, ...]
    """
    The checks, in the order they ran.
    """

    @classmethod
    def from_file(cls, *, path: Path) -> CheckedRow:
        """
        :param path: The file ``check_row.py`` wrote.
        :return: Its checks, a repeated one as it last ended.
        """
        lines = TextFile(path=path).read().splitlines()
        checks = [json.loads(line) for line in lines]
        latest = {
            (check["commit"], check["check"], check["subject"]): check
            for check in checks
        }
        return cls.from_json(data={"checks": list(latest.values())})

    @cached_property
    def titles(self) -> tuple[str, ...]:
        """
        The parts checked.
        """
        return tuple(dict.fromkeys(check.title for check in self.checks))

    @cached_property
    def failures(self) -> tuple[KeptCheck, ...]:
        """
        The checks that failed.
        """
        return tuple(check for check in self.checks if not check.passed)

    @property
    def green_count(self) -> int:
        """
        How many parts passed every check.
        """
        return len(self.titles) - len({check.title for check in self.failures})

    @property
    def test_seconds(self) -> float:
        """
        How long the tests of all parts took.
        """
        return sum(check.seconds for check in self.checks if check.subject)

    @property
    def once_seconds(self) -> float:
        """
        How long the tests of every package take once, by each one's last run.
        """
        last = {check.subject: check.seconds for check in self.checks if check.subject}
        return sum(last.values())


# %% measuring


@app.command
def heads(cut: Path, base: str, output: Path, *commits: str) -> None:
    """
    Record how a description fits each of several heads.

    :param cut: The description's file.
    :param base: The commit the pull request is merged into.
    :param output: The file one JSON object a head is written to.
    :param commits: The heads.
    """
    lines: list[str] = []
    for commit in commits:
        row = row_of(cut=cut, base=base, head=commit, below=())
        counts = row.lines_by_kind()
        fit = HeadFit(
            head=commit,
            title=row.checkout.line("log", "-1", "--format=%s", commit),
            by_hand=counts[PlacementKind.BY_HAND],
            by_file=counts[PlacementKind.BY_FILE],
            by_use=counts[PlacementKind.BY_USE],
            nowhere=counts[PlacementKind.NOWHERE],
        )
        lines.append(json.dumps(asdict(fit)))
    TextFile(path=output).write(text="\n".join(lines) + "\n")


@app.command
def parts(
    cut: Path, base: str, head: str, output: Path, *, below: tuple[str, ...] = ()
) -> None:
    """
    Record the size of every part of a row.

    :param cut: The description's file.
    :param base: The commit the pull request is merged into.
    :param head: The tree of its merge.
    :param output: The JSON file written.
    :param below: The head of each open pull request it stands on, lowest first.
    """
    row = row_of(cut=cut, base=base, head=head, below=below)
    measured: list[MeasuredPart] = []
    before = base
    for part, commit in zip(row.parts, row.written(parent=base), strict=True):
        size = CommitSize.between(checkout=row.checkout, base=before, head=commit)
        measured.append(
            MeasuredPart(
                name=part.name,
                title=part.title,
                judgement=part.judgement,
                code=size.changed(kind=FileKind.CODE),
                tests=size.changed(kind=FileKind.TEST),
                data=size.changed(kind=FileKind.DATA),
                added=size.added[FileKind.CODE] + size.added[FileKind.TEST],
            )
        )
        before = commit
    whole = CommitSize.between(checkout=row.checkout, base=base, head=head)
    result = MeasuredRow(
        head=row.checkout.line("rev-parse", f"{head}^{{tree}}"),
        last_tree=row.checkout.line("rev-parse", f"{before}^{{tree}}"),
        whole=whole.read_lines,
        whole_with_data=whole.read_lines + whole.changed(kind=FileKind.DATA),
        whole_added=whole.added[FileKind.CODE] + whole.added[FileKind.TEST],
        parts=tuple(measured),
    )
    TextFile(path=output).write(text=json.dumps(asdict(result), indent=1) + "\n")


# %% the report's numbers


def percent(*, share: float) -> str:
    """
    :param share: A share of one.
    :return: It as the report writes it.
    """
    return f"{100 * share:.1f} %"


def size_lines(*, row: MeasuredRow) -> Iterator[str]:
    """
    :param row: A measured row.
    :return: What the report says of its sizes.
    """
    sizes = [part.read_lines for part in row.parts]
    small = sum(size <= 400 for size in sizes)
    yield f"H1 parts: {len(sizes)}, at most 400 lines: {small} ({percent(share=small / len(sizes))}), largest {max(sizes)}"
    yield f"H3 same tree: {row.head == row.last_tree}"
    yield f"H7 temporary lines: {row.temporary_lines} of {row.whole_with_data} ({percent(share=row.temporary_lines / row.whole_with_data)})"
    yield f"H8 lines in deciding parts: {row.deciding_lines} of {row.whole} ({percent(share=row.deciding_lines / row.whole)})"
    yield f"cost: {row.twice_read_lines} changed lines read beside the {row.whole}"
    yield f"minutes: {sum(part.minutes for part in row.parts)}"
    first = [part.judgement for part in row.parts].index(Judgement.DECIDE)
    yield f"lines before the first deciding part: {sum(sizes[:first])}"


@app.command
def report() -> None:
    """
    Print every number of the report.
    """
    for name in ("capability", "layer"):
        print(f"# the cut by {name}")
        content = json.loads(TextFile(path=DATA / f"{name}-parts.json").read())
        print("\n".join(size_lines(row=MeasuredRow.from_json(data=content))))
    for name in ("heads", "heads-after-622-landed"):
        print(f"# the description, untouched: {name}")
        for line in TextFile(path=DATA / f"{name}.jsonl").read().splitlines():
            fit = HeadFit.from_json(data=json.loads(line))
            print(
                f"{fit.head[:9]} H4 {percent(share=fit.placed_share)}, "
                f"H4b {percent(share=fit.by_hand_share)}, with imports "
                f"{percent(share=fit.by_hand_share_with_imports)}, "
                f"{fit.nowhere} lines nowhere: {fit.title}"
            )
    for name, claim in (
        ("row", "H2"),
        ("row-before-622-landed", "H2 before"),
        ("ten-commits-later", "H4c"),
        ("untouched-after-622-landed", "H4c again"),
    ):
        checked = CheckedRow.from_file(path=DATA / f"checks-{name}.jsonl")
        print(f"# checks: {name}")
        print(f"{claim} green parts: {checked.green_count} of {len(checked.titles)}")
        for failure in checked.failures:
            print(f"  red: {failure.title}: {failure.check} {failure.subject}")
        print(
            f"tests: {checked.test_seconds / 60:.1f} minutes over the row, "
            f"{checked.once_seconds / 60:.1f} once"
        )


if __name__ == "__main__":
    app()
