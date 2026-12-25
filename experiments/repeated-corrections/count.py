"""
Count how often the shape of a correction was seen in an earlier pull request.

``python count.py <full clone> <main branch> <corrections> <output directory>``
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from functools import cached_property
from operator import attrgetter
from pathlib import Path, PurePosixPath

import numpy
from collect import Correction, History
from pydantic import TypeAdapter

from basstler.text_file import TextFile

SEED = 20261225
"""
What every random draw starts from.
"""

READ_BY_EYE = 30
"""
How many corrections are drawn for a person to read.
"""


@dataclass(frozen=True, kw_only=True)
class RepeatCount:
    """
    The repeats among the corrections of kind S in the last pull requests.
    """

    corrections: list[Correction]
    """
    The corrections counted, those of all pull requests.
    """

    sources: list[Correction]
    """
    The corrections whose shape counts as seen.
    """

    last: list[int]
    """
    The places in the order of merging of the last pull requests.
    """

    holes: str
    """
    Which shape is compared: ``strict``, ``loose`` or ``widest``.
    """

    @cached_property
    def by_pull_request(self) -> numpy.ndarray:
        """
        The repeats and the corrections of kind S, one row for each pull request.
        """
        shape = attrgetter(self.holes)
        first: dict[str, int] = {}
        for source in self.sources:
            first.setdefault(shape(source), source.pull_request.order)
        rows = dict.fromkeys(self.last, (0, 0))
        for correction in self.corrections:
            order = correction.pull_request.order
            if correction.is_own and order in rows:
                repeats, total = rows[order]
                is_repeat = first.get(shape(correction), order) < order
                rows[order] = (repeats + is_repeat, total + 1)
        return numpy.array(list(rows.values()))

    def summary(self) -> dict[str, float | list[float]]:
        """
        :return: The share with its interval, and the ceiling.
        """
        rows = self.by_pull_request
        draws = numpy.random.default_rng(SEED).integers(
            len(rows), size=(10_000, len(rows))
        )
        redrawn = rows[draws].sum(axis=1)
        repeats, total = rows.sum(axis=0).tolist()
        return {
            "repeats": repeats,
            "corrections": total,
            "share": repeats / total,
            "interval": numpy.percentile(
                redrawn[:, 0] / redrawn[:, 1], [2.5, 97.5]
            ).tolist(),
            "median per pull request": float(numpy.median(rows[:, 0])),
            "pull requests with a repeat": int((rows[:, 0] > 0).sum()),
            "most in one pull request": int(rows[:, 0].max()),
        }


@dataclass(frozen=True, kw_only=True)
class Counting:
    """
    The corrections of a repository and what is drawn from them.
    """

    history: History
    """
    The repository's history.
    """

    everything: list[Correction]
    """
    Every correction, in the order of merging.
    """

    most_places: int = 20
    """
    In how many places one commit may make the same shape before it is a mass rewrite.
    """

    @cached_property
    def mass_commits(self) -> dict[str, int]:
        """
        The most places of one shape in each commit that is a mass rewrite.
        """
        places = Counter((it.commit, it.strict) for it in self.everything)
        return {
            commit: count
            for (commit, _), count in reversed(places.most_common())
            if count > self.most_places
        }

    @cached_property
    def counted(self) -> list[Correction]:
        """
        The corrections outside mass rewrites.
        """
        return [it for it in self.everything if it.commit not in self.mass_commits]

    def last_pull_requests(self, *, most: int) -> list[int]:
        """
        :return: The places in the order of merging of the last that change Python.
        """
        merges = self.history.git(
            *("log", "--first-parent", "--merges", "--reverse", "--format=%H"),
            *("--grep=^Merge pull request #", self.history.branch),
        ).split()
        return [
            order
            for order, merge in enumerate(merges)
            if any(
                {"experiments", "dataset"}.isdisjoint(PurePosixPath(path).parts)
                for path in self.history.git(
                    "diff", "--name-only", f"{merge}^1", merge, "--", "*.py"
                ).splitlines()
            )
        ][-most:]

    def most_repeated(self, *, most: int) -> list[dict[str, object]]:
        """
        :return: The strict shapes in the most pull requests, with drawn examples.
        """
        places: dict[str, dict[int, list[Correction]]] = defaultdict(
            lambda: defaultdict(list)
        )
        for it in self.counted:
            places[it.strict][it.pull_request.order].append(it)
        ranked = sorted(
            places,
            key=lambda shape: (
                -len(places[shape]),
                -sum(map(len, places[shape].values())),
                shape,
            ),
        )
        random = numpy.random.default_rng(SEED)
        return [
            {
                "shape": shape,
                "pull requests": len(places[shape]),
                "corrections": sum(map(len, places[shape].values())),
                "kind S": sum(
                    it.is_own for found in places[shape].values() for it in found
                ),
                "examples": [
                    asdict(random.choice(places[shape][order]))
                    for order in random.permutation(list(places[shape]))[:5].tolist()
                ],
            }
            for shape in ranked[:most]
        ]

    def results(self) -> dict[str, object]:
        """
        :return: Everything counted, by the name of the file it is written to.
        """
        last = self.last_pull_requests(most=100)
        samples = {
            "without mass rewrites": (self.counted, self.counted),
            "mass rewrites only as earlier": (self.counted, self.everything),
            "with mass rewrites": (self.everything, self.everything),
        }
        drawn = numpy.random.default_rng(SEED).choice(
            len(self.counted), size=min(READ_BY_EYE, len(self.counted)), replace=False
        )
        return {
            "counts": {
                "corrections": len(self.everything),
                "counted": len(self.counted),
                "kind S": sum(it.is_own for it in self.counted),
                "last pull requests": [last[0], last[-1]],
                "mass rewrites": self.mass_commits,
                "repeats": {
                    name: {
                        holes: RepeatCount(
                            corrections=corrections,
                            sources=sources,
                            last=last,
                            holes=holes,
                        ).summary()
                        for holes in ("strict", "loose", "widest")
                    }
                    for name, (corrections, sources) in samples.items()
                },
            },
            "most_repeated": self.most_repeated(most=30),
            "read_by_eye": [asdict(self.counted[place]) for place in drawn],
        }


if __name__ == "__main__":
    root, branch, corrections, output = sys.argv[1:]
    counting = Counting(
        history=History(root=Path(root), branch=branch),
        everything=[
            TypeAdapter(Correction).validate_json(line)
            for line in TextFile(path=Path(corrections)).read().splitlines()
        ],
    )
    for name, result in counting.results().items():
        TextFile(path=Path(output) / f"{name}.json").write(
            text=json.dumps(result, indent=1) + "\n"
        )
