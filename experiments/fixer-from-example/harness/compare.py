"""
Compare the places of the learned rules with those of the hand-written fixers.

``python compare.py <directory of the place files>`` prints one row per rule as JSON.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass
from functools import cached_property
from pathlib import Path

from examples import CHECKER_NAMES
from basstler.text_file import TextFile

TREE_NAMES = ("de82ea252", "583a2f44")
"""
The two trees, both counted together.
"""

NORMAL_QUANTILE = 1.959963984540054
"""
The quantile of the normal distribution a 95% interval is made with.
"""

Key = tuple[str | int, ...]
"""
What two agreeing places have in common.
"""


@dataclass(frozen=True, kw_only=True)
class Share:
    """
    A part of a total with its 95% Wilson interval.
    """

    part: int
    """
    How many of the total count.
    """

    total: int
    """
    How many there are.
    """

    @property
    def value(self) -> float | None:
        """
        The share, nothing when there is no total.
        """
        return self.part / self.total if self.total else None

    @property
    def interval(self) -> tuple[float, float] | None:
        """
        The interval, nothing when there is no total.
        """
        if not self.total:
            return None
        square = NORMAL_QUANTILE**2
        share = self.part / self.total
        middle = share + square / (2 * self.total)
        half = (
            NORMAL_QUANTILE
            * (
                share * (1 - share) / self.total
                + square / (4 * self.total * self.total)
            )
            ** 0.5
        )
        divisor = 1 + square / self.total
        return (
            round(max(0.0, (middle - half) / divisor), 4),
            round(min(1.0, (middle + half) / divisor), 4),
        )


@dataclass(frozen=True, kw_only=True)
class PlaceFiles:
    """
    The places of one rule in both trees.
    """

    directory: Path
    """
    The directory that holds one file per tree.
    """

    @cached_property
    def by_key(self) -> dict[Key, dict[str, object]]:
        """
        Each place, one of those that are the same in both trees.
        """
        places: dict[Key, dict[str, object]] = {}
        for tree_name in TREE_NAMES:
            payload = json.loads(
                TextFile(path=self.directory / f"{tree_name}.json").read()
            )
            for place in payload["changed"]:
                places.setdefault(tuple(place["key"]), {"tree": tree_name, **place})
        return places

    @property
    def is_complete(self) -> bool:
        """
        Whether both trees were run.
        """
        return all((self.directory / f"{name}.json").exists() for name in TREE_NAMES)


@dataclass(frozen=True, kw_only=True)
class Agreement:
    """
    How far a learned rule and a hand-written fixer change the same places.
    """

    learned: PlaceFiles
    """
    The places of the learned rule.
    """

    hand: PlaceFiles
    """
    The places of the hand-written fixer.
    """

    @cached_property
    def common(self) -> set[Key]:
        """
        The places both change in the same way.
        """
        return self.learned.by_key.keys() & self.hand.by_key.keys()

    @property
    def precision(self) -> Share:
        """
        The share of the learned rule's places that agree.
        """
        return Share(part=len(self.common), total=len(self.learned.by_key))

    @property
    def recall(self) -> Share:
        """
        The share of the hand-written fixer's places that agree.
        """
        return Share(part=len(self.common), total=len(self.hand.by_key))

    @property
    def balance(self) -> float:
        """
        F1, the harmonic mean of the two.
        """
        return 2 * len(self.common) / (len(self.learned.by_key) + len(self.hand.by_key))

    @property
    def reaches_the_number(self) -> bool:
        """
        Whether precision is at least 95% and recall at least 80%.
        """
        return bool(self.common) and (
            self.precision.part >= 0.95 * self.precision.total
            and self.recall.part >= 0.8 * self.recall.total
        )


if __name__ == "__main__":
    root = Path(sys.argv[1])
    for checker_name in CHECKER_NAMES:
        hand = PlaceFiles(directory=root / "hand" / checker_name)
        for directory in sorted(
            path.parent
            for path in root.glob(f"[AB]/{checker_name}/**/{TREE_NAMES[1]}.json")
        ):
            learned = PlaceFiles(directory=directory)
            if not learned.is_complete:
                continue
            agreement = Agreement(learned=learned, hand=hand)
            print(
                json.dumps(
                    {
                        "rule": directory.relative_to(root).as_posix(),
                        "precision": asdict(agreement.precision)
                        | {
                            "share": agreement.precision.value,
                            "interval": agreement.precision.interval,
                        },
                        "recall": asdict(agreement.recall)
                        | {
                            "share": agreement.recall.value,
                            "interval": agreement.recall.interval,
                        },
                        "f1": round(agreement.balance, 4),
                        "reaches": agreement.reaches_the_number,
                    }
                )
            )
