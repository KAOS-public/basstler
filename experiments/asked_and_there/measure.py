"""
The measured numbers of the experiment, computed from the recorded tries.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import yaml
from draw_sample import RecordedData

from basstler.git.commands import GitCommandRunner
from basstler.json_model import ValidatedJSONModel
from basstler.regular_expression import Anchor, DoubleQuoted, RegularExpression
from basstler.text_file import TextFile

TRIED_COMMIT = "1fe7a39d649894b20e902cb76012130c923245a3"
"""
The commit of ``main`` the items were tried on.
"""

RECENT_SINCE = "2026-11-23"
"""
The day before which the rival "older than a month" suspects an item.
"""

# %% one tried item


class Verdict(StrEnum):
    """
    What a try showed.
    """

    WORKS = "works"
    """
    The promise holds.
    """

    IN_PART = "in part"
    """
    A named part of it does not.
    """

    NOT_THERE = "not there"
    """
    The main thing does not happen.
    """

    TAKEN_BACK = "taken back"
    """
    A later decision removed it.
    """

    CANNOT_BE_TRIED = "cannot be tried here"
    """
    Trying it needs what the experiment may not use.
    """

    BEING_LOOKED_AT = "being looked at again"
    """
    What was seen first is in doubt.
    """


class Cause(StrEnum):
    """
    Why a promise does not hold.
    """

    LEFT_OVER = "left over"
    """
    Cut while the item was built, and never taken up again.
    """

    UNGUARDED = "nothing keeps it"
    """
    No check fails when later code breaks it.
    """

    OUTDATED_WORDS = "outdated words"
    """
    A text still describes what was before.
    """

    NO_WAY_IN = "no way in"
    """
    The place a user looks does not lead there.
    """

    NARROWER = "narrower than its words"
    """
    What was built covers less than the promise says; met only in the count half.
    """


class DrawnItem(ValidatedJSONModel, config={"extra": "ignore"}):
    """
    A drawn item, without its title.
    """

    case: int
    """
    Its number in the sample.
    """

    half: str
    """
    The half it belongs to.
    """

    pull_request_number: int | None
    """
    The pull request that merged it.
    """

    merged_at: str | None
    """
    When that merged.
    """


@dataclass(frozen=True, kw_only=True)
class TriedItem:
    """
    A drawn item with what its try showed.
    """

    item: DrawnItem
    """
    The drawn item.
    """

    verdict: Verdict
    """
    What the try showed.
    """

    cause: Cause | None
    """
    Why the promise does not hold, ``None`` where it does.
    """

    @property
    def is_counted(self) -> bool:
        """
        Whether the try decides if the promise holds.
        """
        return self.failed or self.verdict is Verdict.WORKS

    @property
    def failed(self) -> bool:
        """
        Whether some of the promise does not hold.
        """
        return self.verdict in (Verdict.IN_PART, Verdict.NOT_THERE)

    @property
    def is_old(self) -> bool:
        """
        Whether it merged before :data:`RECENT_SINCE`, or no pull request says when.
        """
        return (self.item.merged_at or "") < RECENT_SINCE

    @property
    def lacks_command_line_test(self) -> bool:
        """
        Whether its pull request added no line to a test that runs a command.
        """
        if self.item.pull_request_number is None:
            return True
        runner = GitCommandRunner(working_directory=Path(__file__).parent)
        merges = runner.run(
            "log", "--merges", "--format=%H",
            f"--grep=^Merge pull request #{self.item.pull_request_number} from",
            TRIED_COMMIT,
        ).split()  # fmt: skip
        change = runner.run(
            "diff", "-U0", f"{merges[-1]}^1", merges[-1], "--", ":/*test*.py"
        )
        runs_command = RegularExpression.either(
            RegularExpression.sequence(Anchor.WORD_BOUNDARY, "main("),
            "sys.executable",
            RegularExpression.sequence(DoubleQuoted("sh"), ", ", DoubleQuoted("-c")),
            RegularExpression.sequence(DoubleQuoted("-m"), ","),
        ).compiled()
        return not any(
            runs_command.search(line)
            for line in change.splitlines()
            if line.startswith("+") and not line.startswith("+++")
        )


# %% the numbers


@dataclass(frozen=True, kw_only=True)
class Share:
    """
    How many of a group something holds for.
    """

    count: int
    """
    How many it holds for.
    """

    total: int
    """
    The size of the group.
    """

    def interval(self, *, deviations: float = 1.96) -> tuple[float, float]:
        """
        :param deviations: The width in standard deviations; the default gives 95%.
        :return: The Wilson interval of the share.
        """
        share = self.count / self.total
        spread = deviations**2 / self.total
        middle = share + spread / 2
        reach = deviations * math.sqrt(
            share * (1 - share) / self.total + spread / (4 * self.total)
        )
        return (middle - reach) / (1 + spread), (middle + reach) / (1 + spread)

    @property
    def description(self) -> str:
        """
        The share as a count, a percentage and its interval.
        """
        low, high = self.interval()
        return (
            f"{self.count} of {self.total} = {self.count / self.total:.0%} "
            f"(95%: {low:.0%} to {high:.0%})"
        )


@dataclass(frozen=True, kw_only=True)
class TriedHalf:
    """
    The tried items of one or both halves.
    """

    items: tuple[TriedItem, ...]
    """
    Each tried item.
    """

    @property
    def counted(self) -> tuple[TriedItem, ...]:
        """
        The items whose try decides.
        """
        return tuple(item for item in self.items if item.is_counted)

    @property
    def failures(self) -> tuple[TriedItem, ...]:
        """
        The items that do not hold.
        """
        return tuple(item for item in self.items if item.failed)

    def rival_line(self, *, suspects: Iterable[TriedItem]) -> str:
        """
        :param suspects: The items a rival names.
        :return: How many failures it finds, and how many sound items it names.
        """
        named = tuple(suspects)
        found = sum(item.failed for item in named)
        return (
            f"finds {found} of {len(self.failures)} failures, names "
            f"{len(named) - found} of {len(self.counted) - len(self.failures)} "
            "sound items wrongly"
        )

    def print_numbers(self) -> None:
        """
        Print the failure share, the causes and the two rivals a script can compute.
        """
        print(dict(Counter(item.verdict.value for item in self.items)))
        failure_share = Share(count=len(self.failures), total=len(self.counted))
        print("does not hold:", failure_share.description)
        print("  cases", [item.item.case for item in self.failures])
        causes = Counter(item.cause for item in self.failures)
        named_before = len(self.failures) - causes[Cause.NARROWER]
        print("causes:", {str(cause): count for cause, count in causes.items()})
        print(f"  of the four named before: {named_before} of {len(self.failures)}")
        untested = [item for item in self.counted if item.lacks_command_line_test]
        print("rival 2, no command line test:", self.rival_line(suspects=untested))
        old = [item for item in self.counted if item.is_old]
        print("rival 3, older than a month:", self.rival_line(suspects=old))


def main() -> None:
    """
    Print the numbers of each half and of both together.
    """
    tries = yaml.safe_load(
        TextFile(path=Path(__file__).parent / "data" / "tries.yaml").read()
    )
    items = tuple(
        TriedItem(
            item=item,
            verdict=Verdict(tries[item.case]["verdict"]),
            cause=Cause(tries[item.case]["cause"])
            if "cause" in tries[item.case]
            else None,
        )
        for item in (
            DrawnItem.from_json(data=row) for row in RecordedData.SAMPLE.read()
        )
    )
    for half in ("method", "count"):
        print(f"\n{half} half")
        TriedHalf(
            items=tuple(item for item in items if item.item.half == half)
        ).print_numbers()
    print("\nboth halves")
    TriedHalf(items=items).print_numbers()


if __name__ == "__main__":
    main()
