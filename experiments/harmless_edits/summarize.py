"""
Computes every number of the first table from the recorded measurements and marks:
``python summarize.py`` writes ``data/summary.json`` and prints it.
"""

from __future__ import annotations

import json
import random
import statistics
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path

from basstler.text_file import TextFile

from changed_lines import LineKind
from draw import SEED
from measure import MeasuredFile, MeasuredPullRequest, MeasuredSide
from reader_folders import VersionSign
from sample import DATA_DIRECTORY, DrawnPullRequest, Sample

MARKS_DIRECTORY = DATA_DIRECTORY / "marks"
"""
Where the readers' marks are kept, one directory for each reader.
"""

BOOTSTRAP_DRAWS = 10_000
"""
How often the pull requests are drawn again for an interval.
"""

# %% lines and marks


@dataclass(frozen=True)
class ChangedLine:
    """
    One changed Python line of a pull request.
    """

    file_position: int
    """
    The place of its file among the changed Python files, counted from one.
    """

    sign: VersionSign
    """
    The version it is in.
    """

    number: int
    """
    Its number in that version.
    """


@dataclass(frozen=True)
class Mark:
    """
    Lines one reader calls harmless.
    """

    lines: tuple[ChangedLine, ...]
    """
    The lines.
    """

    kind: str
    """
    The kind of harmless change.
    """

    reason: str
    """
    Why the reader calls them harmless.
    """

    @classmethod
    def from_row(cls, row: str) -> Mark:
        """
        :param row: One line of a reader's file.
        :return: The mark.
        """
        span, kind, reason = row.split("\t")
        first, _, last = span.partition("..")
        start, end = cls.line(first), cls.line(last or first)
        if (start.file_position, start.sign) != (end.file_position, end.sign):
            raise ValueError(row)
        return cls(
            tuple(
                ChangedLine(start.file_position, start.sign, number)
                for number in range(start.number, end.number + 1)
            ),
            kind,
            reason,
        )

    @staticmethod
    def line(identifier: str) -> ChangedLine:
        """
        :param identifier: A line as the readers name it, such as ``F2+14``.
        :return: The line.
        """
        sign = (
            VersionSign.AFTER if VersionSign.AFTER in identifier else VersionSign.BEFORE
        )
        position, _, number = identifier.strip().removeprefix("F").partition(sign)
        return ChangedLine(int(position), sign, int(number))


@dataclass(frozen=True)
class Reading:
    """
    One reader's marks of one pull request.
    """

    path: Path
    """
    The recorded file.
    """

    @cached_property
    def marks(self) -> tuple[Mark, ...]:
        """
        The marks, in the order written.
        """
        rows = TextFile(self.path).read().split("\n")
        return tuple(Mark.from_row(row) for row in rows if row.strip())

    @cached_property
    def kinds(self) -> dict[ChangedLine, str]:
        """
        The kind of every line marked.
        """
        return {line: mark.kind for mark in self.marks for line in mark.lines}


# %% one pull request


@dataclass(frozen=True)
class SideLines:
    """
    One version of one changed file.
    """

    position: int
    """
    The file's place, counted from one.
    """

    sign: VersionSign
    """
    The version.
    """

    file: MeasuredFile
    """
    The file.
    """

    side: MeasuredSide
    """
    Its changed lines.
    """

    def named(self, numbers: Iterator[int]) -> set[ChangedLine]:
        """
        :param numbers: Lines of this version.
        :return: The same lines, named within the pull request.
        """
        return {ChangedLine(self.position, self.sign, number) for number in numbers}


@dataclass(frozen=True)
class JudgedPullRequest:
    """
    A pull request with everything recorded about its lines.
    """

    drawn: DrawnPullRequest
    """
    The pull request.
    """

    @cached_property
    def measured(self) -> MeasuredPullRequest:
        """
        What was measured.
        """
        return MeasuredPullRequest.recorded(self.drawn.identifier)

    @cached_property
    def readings(self) -> tuple[Reading, ...]:
        """
        Its readers' marks, the first reading first.
        """
        return tuple(
            Reading(path)
            for path in sorted(MARKS_DIRECTORY.glob(f"*/{self.drawn.identifier}.tsv"))
        )

    @cached_property
    def sides(self) -> tuple[SideLines, ...]:
        """
        Every version of every changed Python file.
        """
        return tuple(
            SideLines(position, sign, file, side)
            for position, file in enumerate(self.measured.files, start=1)
            for sign, side in (
                (VersionSign.BEFORE, file.removed),
                (VersionSign.AFTER, file.added),
            )
        )

    @cached_property
    def kinds(self) -> dict[ChangedLine, LineKind]:
        """
        What each changed line holds.
        """
        return {
            ChangedLine(side.position, side.sign, number): kind
            for side in self.sides
            for number, kind in side.side.kinds.items()
        }

    def of_kind(self, *kinds: LineKind) -> frozenset[ChangedLine]:
        """
        :param kinds: What lines may hold.
        :return: The changed lines holding one of them.
        """
        return frozenset(line for line, kind in self.kinds.items() if kind in kinds)

    @cached_property
    def code(self) -> frozenset[ChangedLine]:
        """
        The changed code lines.
        """
        return self.of_kind(LineKind.CODE)

    @cached_property
    def text(self) -> frozenset[ChangedLine]:
        """
        The changed comment and docstring lines.
        """
        return self.of_kind(LineKind.COMMENT, LineKind.DOCSTRING)

    @cached_property
    def test_lines(self) -> frozenset[ChangedLine]:
        """
        The changed lines of tests.
        """
        return frozenset(
            line
            for side in self.sides
            if side.file.is_test
            for line in side.named(iter(side.side.kinds))
        )

    @cached_property
    def free(self) -> frozenset[ChangedLine]:
        """
        The lines hidden today.
        """
        return frozenset(
            line
            for side in self.sides
            for line in side.named(iter(side.side.kinds))
            - (
                set()
                if side.file.has_same_tree
                else side.named(iter(side.side.visible_without_whitespace))
            )
        )

    @cached_property
    def proven_in_files(self) -> frozenset[ChangedLine]:
        """
        The lines of files the prover calls mechanical.
        """
        return frozenset(
            line
            for side in self.sides
            if side.file.mechanical_kinds is not None
            for line in side.named(iter(side.side.kinds))
        )

    @cached_property
    def proven(self) -> frozenset[ChangedLine]:
        """
        The lines the prover proves, line by line.
        """
        return frozenset(
            line
            for side in self.sides
            for line in side.named(iter(side.side.kinds))
            - side.named(iter(side.side.unproven))
        )

    @cached_property
    def marked(self) -> tuple[frozenset[ChangedLine], ...]:
        """
        The code lines each reader marks.
        """
        return tuple(self.code.intersection(reading.kinds) for reading in self.readings)

    def share(
        self, removed: frozenset[ChangedLine], among: frozenset[ChangedLine]
    ) -> float | None:
        """
        :param removed: Lines a reviewer could skip.
        :param among: The lines counted.
        :return: The skipped percentage, ``None`` when nothing is counted.
        """
        return 100 * len(removed & among) / len(among) if among else None

    def ceiling(
        self, among: frozenset[ChangedLine], also: frozenset[ChangedLine]
    ) -> float | None:
        """
        :param among: The lines counted.
        :param also: The lines removed besides those the readers mark.
        :return: The percentage a perfect prover removes, the mean of the readers.
        """
        if not among:
            return None
        return statistics.fmean(
            self.share(marked | also, among) for marked in self.marked
        )


# %% statistics


class Group(StrEnum):
    """
    The groups the sample was drawn in.
    """

    BASSTLER = "KAOS-public/basstler"
    """
    The first project.
    """

    CRAM2 = "cram2/cognitive_robot_abstract_machine"
    """
    The second project.
    """

    INDEPENDENT = "15 independent projects"
    """
    All others.
    """

    @classmethod
    def holding(cls, project: str) -> Group:
        """
        :param project: A repository.
        :return: Its group.
        """
        return cls(project) if project in tuple(cls) else cls.INDEPENDENT


def rounded(value: float) -> float:
    """
    :param value: A percentage.
    :return: It with one decimal.
    """
    return round(value, 1)


def distribution(values: dict[JudgedPullRequest, float | None]) -> dict[str, object]:
    """
    :param values: One percentage for each pull request, ``None`` where it has none.
    :return: Median, its 95% interval, quartiles, range and how many reach a fifth.
    """
    groups: dict[Group, list[float]] = {group: [] for group in Group}
    for judged, value in values.items():
        if value is not None:
            groups[Group.holding(judged.drawn.project)].append(value)
    known = sorted(value for group in groups.values() for value in group)
    randomness = random.Random(SEED)
    medians = sorted(
        statistics.median(
            value
            for group in groups.values()
            if group
            for value in randomness.choices(group, k=len(group))
        )
        for _ in range(BOOTSTRAP_DRAWS)
    )
    quartiles = statistics.quantiles(known, n=4, method="inclusive")
    return {
        "pull_requests": len(known),
        "median": rounded(statistics.median(known)),
        "interval_95": [
            rounded(medians[int(BOOTSTRAP_DRAWS * 0.025)]),
            rounded(medians[int(BOOTSTRAP_DRAWS * 0.975) - 1]),
        ],
        "quartiles": [rounded(quartiles[0]), rounded(quartiles[2])],
        "range": [rounded(known[0]), rounded(known[-1])],
        "at_least_20": sum(value >= 20 for value in known),
        "none_at_all": sum(value == 0 for value in known),
        "median_by_group": {
            group: rounded(statistics.median(members))
            for group, members in groups.items()
            if members
        },
    }


# %% the summary


@dataclass(frozen=True)
class Summary:
    """
    Every number computed over the sample.
    """

    judged: tuple[JudgedPullRequest, ...]
    """
    The pull requests.
    """

    def over(
        self, value: Callable[[JudgedPullRequest], float | None]
    ) -> dict[str, object]:
        """
        :param value: One percentage of a pull request.
        :return: Its distribution over the sample.
        """
        return distribution({judged: value(judged) for judged in self.judged})

    def totals(self) -> dict[str, object]:
        """
        :return: How many lines of each kind the sample holds.
        """
        kinds = Counter(
            kind for judged in self.judged for kind in judged.kinds.values()
        )
        return {
            "python_lines": sum(kinds.values()),
            "by_kind": dict(kinds),
            "test_lines": sum(len(judged.test_lines) for judged in self.judged),
            "other_changed_lines": sum(
                judged.measured.other_changed_lines for judged in self.judged
            ),
        }

    def shares(self) -> dict[str, object]:
        """
        :return: The three numbers and their variants, for the whole change and apart
            for source and tests.
        """
        blank = {judged: judged.of_kind(LineKind.BLANK) for judged in self.judged}
        return {
            "a_free_today": self.over(
                lambda judged: judged.share(
                    judged.free - judged.text, frozenset(judged.kinds)
                )
            ),
            "a_free_today_with_text": self.over(
                lambda judged: judged.share(judged.free, frozenset(judged.kinds))
            ),
            "b_prover_whole_files": self.over(
                lambda judged: judged.share(
                    judged.proven_in_files - judged.text, frozenset(judged.kinds)
                )
            ),
            "b_prover_lines": self.over(
                lambda judged: judged.share(
                    judged.proven - judged.text, frozenset(judged.kinds)
                )
            ),
            "b_prover_lines_with_text": self.over(
                lambda judged: judged.share(judged.proven, frozenset(judged.kinds))
            ),
            "c_ceiling": self.over(
                lambda judged: judged.ceiling(frozenset(judged.kinds), blank[judged])
            ),
            "c_ceiling_without_blank_lines": self.over(
                lambda judged: judged.ceiling(
                    frozenset(judged.kinds) - blank[judged], frozenset()
                )
            ),
            "c_ceiling_with_comments_and_docstrings": self.over(
                lambda judged: judged.ceiling(
                    frozenset(judged.kinds), blank[judged] | judged.text
                )
            ),
            "c_ceiling_code_lines_only": self.over(
                lambda judged: judged.ceiling(judged.code, frozenset())
            ),
            "c_ceiling_with_what_the_prover_proves": self.over(
                lambda judged: judged.ceiling(
                    frozenset(judged.kinds),
                    blank[judged] | (judged.proven - judged.text),
                )
            ),
            "c_ceiling_either_reader": self.over(
                lambda judged: judged.share(
                    frozenset().union(blank[judged], *judged.marked),
                    frozenset(judged.kinds),
                )
            ),
            "c_ceiling_every_reader": self.over(
                lambda judged: judged.share(
                    blank[judged] | frozenset.intersection(*judged.marked),
                    frozenset(judged.kinds),
                )
            ),
            "c_ceiling_source": self.over(
                lambda judged: judged.ceiling(
                    frozenset(judged.kinds) - judged.test_lines, blank[judged]
                )
            ),
            "c_ceiling_tests": self.over(
                lambda judged: judged.ceiling(judged.test_lines, blank[judged])
            ),
        }

    def ceiling_without(self, kind: str) -> dict[str, object]:
        """
        :param kind: A kind of harmless change.
        :return: The ceiling when lines of that kind are not removed.
        """

        def value(judged: JudgedPullRequest) -> float:
            blank = judged.of_kind(LineKind.BLANK)
            every = frozenset(judged.kinds)
            return statistics.fmean(
                judged.share(
                    blank | {line for line in marked if reading.kinds[line] != kind},
                    every,
                )
                for reading, marked in zip(judged.readings, judged.marked, strict=True)
            )

        return self.over(value)

    def sensitivity(self) -> dict[str, object]:
        """
        :return: How the deciding number moves with what is counted.
        """
        large = Summary(
            tuple(judged for judged in self.judged if len(judged.kinds) >= 50)
        ).shares()
        return {
            "blank_lines_alone": self.over(
                lambda judged: judged.share(
                    judged.of_kind(LineKind.BLANK), frozenset(judged.kinds)
                )
            ),
            **{
                f"ceiling_without_{kind}": self.ceiling_without(kind)
                for kind in ("imports", "moves", "renames", "rewrites")
            },
            "at_least_50_lines": large["c_ceiling"],
            "at_least_50_lines_without_blank_lines": large[
                "c_ceiling_without_blank_lines"
            ],
        }

    def gap(self) -> dict[str, object]:
        """
        :return: The harmless code lines by kind, those the prover proves and those it
            misses, a line read twice counting half for each reader.
        """
        marked: Counter[str] = Counter()
        proven: Counter[str] = Counter()
        pull_requests: dict[str, set[str]] = {}
        proven_unmarked = 0.0
        for judged in self.judged:
            weight = 1 / len(judged.readings)
            for reading, lines in zip(judged.readings, judged.marked, strict=True):
                for line in lines:
                    kind = reading.kinds[line]
                    marked[kind] += weight
                    proven[kind] += weight * (line in judged.proven)
                    pull_requests.setdefault(kind, set()).add(judged.drawn.identifier)
                proven_unmarked += weight * len((judged.proven & judged.code) - lines)
        return {
            "code_lines": sum(len(judged.code) for judged in self.judged),
            "marked": sum(marked.values()),
            "proven_and_marked": sum(proven.values()),
            "proven_but_not_marked": proven_unmarked,
            "by_kind": {
                kind: {
                    "marked": count,
                    "proven": proven[kind],
                    "missed": count - proven[kind],
                    "pull_requests": len(pull_requests[kind]),
                }
                for kind, count in marked.most_common()
            },
        }

    def pooled(self) -> dict[str, float]:
        """
        :return: The numbers with every line, not every pull request, counting once.
        """
        lines = sum(len(judged.kinds) for judged in self.judged)
        return {
            "a_free_today": 100
            * sum(len(judged.free - judged.text) for judged in self.judged)
            / lines,
            "b_prover_lines": 100
            * sum(len(judged.proven - judged.text) for judged in self.judged)
            / lines,
            "c_ceiling": sum(
                len(judged.kinds)
                * judged.ceiling(
                    frozenset(judged.kinds), judged.of_kind(LineKind.BLANK)
                )
                for judged in self.judged
            )
            / lines,
        }

    def agreement(self) -> dict[str, object]:
        """
        :return: How far the two readers of a pull request agree.
        """
        both = only_first = only_second = neither = 0
        differences: dict[str, list[float]] = {}
        for judged in self.judged:
            if len(judged.marked) < 2:
                continue
            first, second = judged.marked
            both += len(first & second)
            only_first += len(first - second)
            only_second += len(second - first)
            neither += len(judged.code - first - second)
            blank = judged.of_kind(LineKind.BLANK)
            every = frozenset(judged.kinds)
            differences[judged.drawn.identifier] = [
                rounded(judged.share(marked | blank, every)) for marked in judged.marked
            ]
        count = both + only_first + only_second + neither
        observed = (both + neither) / count
        first_share = (both + only_first) / count
        second_share = (both + only_second) / count
        expected = first_share * second_share + (1 - first_share) * (1 - second_share)
        return {
            "pull_requests": len(differences),
            "code_lines": count,
            "both": both,
            "only_first": only_first,
            "only_second": only_second,
            "neither": neither,
            "agreement": rounded(100 * observed),
            "kappa": round((observed - expected) / (1 - expected), 2),
            "median_difference_of_shares": rounded(
                statistics.median(abs(a - b) for a, b in differences.values())
            ),
            "shares": differences,
        }

    def pull_requests(self) -> list[dict[str, object]]:
        """
        :return: One row for each pull request.
        """
        return [
            {
                "identifier": judged.drawn.identifier,
                "python_lines": len(judged.kinds),
                "code_lines": len(judged.code),
                "comment_and_docstring_lines": len(judged.text),
                "blank_lines": len(judged.of_kind(LineKind.BLANK)),
                "a": rounded(
                    judged.share(judged.free - judged.text, frozenset(judged.kinds))
                ),
                "b": rounded(
                    judged.share(judged.proven - judged.text, frozenset(judged.kinds))
                ),
                "c": rounded(
                    judged.ceiling(
                        frozenset(judged.kinds), judged.of_kind(LineKind.BLANK)
                    )
                ),
                "marked_code_lines": [len(marked) for marked in judged.marked],
            }
            for judged in self.judged
        ]

    def unknown_marks(self) -> dict[str, int]:
        """
        :return: How many lines each reading marks that did not change.
        """
        return {
            reading.path.relative_to(MARKS_DIRECTORY).as_posix(): count
            for judged in self.judged
            for reading in judged.readings
            if (count := len(reading.kinds.keys() - judged.kinds.keys()))
        }


def main() -> None:
    """
    Compute the summary and write it.
    """
    summary = Summary(
        tuple(JudgedPullRequest(drawn) for drawn in Sample.drawn().pull_requests)
    )
    result = {
        "totals": summary.totals(),
        "shares": summary.shares(),
        "sensitivity": summary.sensitivity(),
        "pooled": summary.pooled(),
        "gap": summary.gap(),
        "agreement": summary.agreement(),
        "marks_on_unchanged_lines": summary.unknown_marks(),
        "pull_requests": summary.pull_requests(),
    }
    text = json.dumps(result, indent=1)
    TextFile(DATA_DIRECTORY / "summary.json").write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
